"""REST API views for ClimaGuard Community Alerts."""

from __future__ import annotations

from datetime import timedelta

from django.conf import settings
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.utils import timezone
from django.utils.dateparse import parse_date
from rest_framework import status
from rest_framework.decorators import api_view, parser_classes
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.response import Response

from apps.community_alerts.models import HazardConfirmation, HazardMedia, HazardReport
from apps.community_alerts.serializers import HazardReportSerializer
from apps.community_alerts.services import (
    MAX_ATTACHMENTS_PER_REPORT,
    check_report_rate_limit,
    client_fingerprint,
    reverse_geocode_location,
    validate_uploaded_media,
)

COMMUNITY_DISCLAIMER = (
    "Community reports are user-submitted observations and may not be independently verified. "
    "They do not replace official emergency warnings or instructions from local authorities. "
    "In an emergency, contact the appropriate emergency services."
)


def _apply_filters(qs, params):
    hazard_type = (params.get("hazard_type") or "").strip().lower()
    if hazard_type and hazard_type != "all":
        qs = qs.filter(hazard_type=hazard_type)

    severity = (params.get("severity") or "").strip().lower()
    if severity and severity != "all":
        qs = qs.filter(severity=severity)

    st_filter = (params.get("status") or "").strip().lower()
    if st_filter == "active_only":
        qs = qs.filter(status__in=["active", "confirmed", "under_review"])
    elif st_filter and st_filter != "all":
        qs = qs.filter(status=st_filter)

    state = (params.get("state") or "").strip()
    if state and state.lower() != "all":
        qs = qs.filter(Q(state__iexact=state) | Q(state__icontains=state))

    city = (params.get("city") or "").strip()
    if city:
        qs = qs.filter(city__icontains=city)

    date_from = parse_date(params.get("date_from") or "")
    if date_from:
        qs = qs.filter(created_at__date__gte=date_from)

    date_to = parse_date(params.get("date_to") or "")
    if date_to:
        qs = qs.filter(created_at__date__lte=date_to)

    search = (params.get("search") or "").strip()
    if search:
        qs = qs.filter(
            Q(description__icontains=search)
            | Q(address__icontains=search)
            | Q(city__icontains=search)
            | Q(state__icontains=search)
        )
    return qs


def _summary_stats() -> dict[str, int]:
    now = timezone.now()
    today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    active_qs = HazardReport.objects.exclude(status__in=["rejected", "resolved", "expired"])
    return {
        "total_active": active_qs.count(),
        "high_severity": active_qs.filter(severity="high").count(),
        "reports_today": HazardReport.objects.filter(created_at__gte=today_start).exclude(status="rejected").count(),
        "confirmed_count": active_qs.filter(
            verification_status__in=["community_confirmed", "officially_verified"]
        ).count(),
    }


@api_view(["GET", "POST"])
@parser_classes([JSONParser, MultiPartParser, FormParser])
def community_reports_collection_view(request):
    """GET: filtered paginated list + stats. POST: create a new hazard report."""
    if request.method == "GET":
        qs = HazardReport.objects.exclude(status="rejected").prefetch_related("media", "confirmations")
        qs = _apply_filters(qs, request.query_params)
        try:
            page = max(1, int(request.query_params.get("page", 1)))
        except ValueError:
            page = 1
        try:
            page_size = min(100, max(1, int(request.query_params.get("page_size", 24))))
        except ValueError:
            page_size = 24

        total = qs.count()
        start = (page - 1) * page_size
        items = qs[start: start + page_size]
        ser = HazardReportSerializer(items, many=True, context={"request": request})
        return Response({
            "results": ser.data,
            "count": total,
            "page": page,
            "page_size": page_size,
            "stats": _summary_stats(),
            "disclaimer": COMMUNITY_DISCLAIMER,
        })

    # POST — create a new community report (authentication required)
    if not request.user.is_authenticated:
        return Response(
            {"error": "Please log in or create an account to submit a hazard report."},
            status=status.HTTP_401_UNAUTHORIZED,
        )

    fp = client_fingerprint(request)
    if not check_report_rate_limit(fp):
        return Response(
            {"error": "Too many reports submitted recently. Please wait a few minutes."},
            status=status.HTTP_429_TOO_MANY_REQUESTS,
        )

    ser = HazardReportSerializer(data=request.data, context={"request": request})
    if not ser.is_valid():
        return Response({"error": "Invalid report data.", "details": ser.errors}, status=400)

    lat = ser.validated_data["latitude"]
    lon = ser.validated_data["longitude"]
    hazard_type = ser.validated_data["hazard_type"]

    # Duplicate submission guard (same reporter, same hazard, near-identical spot within 10 min)
    recent_dup = HazardReport.objects.filter(
        reporter_key=fp,
        hazard_type=hazard_type,
        created_at__gte=timezone.now() - timedelta(minutes=10),
        latitude__gte=lat - 0.005,
        latitude__lte=lat + 0.005,
        longitude__gte=lon - 0.005,
        longitude__lte=lon + 0.005,
    ).exists()
    if recent_dup:
        return Response(
            {"error": "A similar report from you at this location was just submitted."},
            status=status.HTTP_409_CONFLICT,
        )

    # Validate media attachments before saving the report
    files = request.FILES.getlist("media") or request.FILES.getlist("files")
    if len(files) > MAX_ATTACHMENTS_PER_REPORT:
        return Response(
            {"error": f"Maximum {MAX_ATTACHMENTS_PER_REPORT} attachments per report."},
            status=400,
        )
    if settings.VERCEL and sum(f.size for f in files) > settings.MAX_IMAGE_MB * 1024 * 1024:
        return Response(
            {
                "error": (
                    f"Combined media uploads must not exceed {settings.MAX_IMAGE_MB} MB on Vercel."
                )
            },
            status=400,
        )
    validated_files: list[tuple[object, str]] = []
    for f in files:
        mtype, err = validate_uploaded_media(f)
        if err:
            return Response({"error": err}, status=400)
        validated_files.append((f, mtype))

    # Best-effort reverse geocoding if no city/state was supplied
    extra_geo: dict[str, str] = {}
    if not (ser.validated_data.get("address") or ser.validated_data.get("city")):
        extra_geo = reverse_geocode_location(lat, lon)

    report = ser.save(
        user=request.user if request.user.is_authenticated else None,
        reporter_key=fp,
        address=ser.validated_data.get("address") or extra_geo.get("address", ""),
        city=ser.validated_data.get("city") or extra_geo.get("city", ""),
        county=ser.validated_data.get("county") or extra_geo.get("county", ""),
        state=ser.validated_data.get("state") or extra_geo.get("state", ""),
        zip_code=ser.validated_data.get("zip_code") or extra_geo.get("zip_code", ""),
    )

    for f, mtype in validated_files:
        HazardMedia.objects.create(report=report, file=f, media_type=mtype)

    out = HazardReportSerializer(report, context={"request": request})
    return Response(out.data, status=status.HTTP_201_CREATED)


@api_view(["GET"])
def community_reports_map_view(request):
    """GET /api/community-reports/map/ — compact list for live map rendering."""
    qs = HazardReport.objects.exclude(status="rejected").prefetch_related("media", "confirmations")
    if not request.query_params.get("status"):
        qs = qs.exclude(status__in=["resolved", "expired"])
    qs = _apply_filters(qs, request.query_params)[:250]
    ser = HazardReportSerializer(qs, many=True, context={"request": request})
    return Response({
        "reports": ser.data,
        "stats": _summary_stats(),
        "disclaimer": COMMUNITY_DISCLAIMER,
    })


@api_view(["GET", "PATCH", "DELETE"])
def community_report_detail_view(request, report_id: int):
    """GET: public report detail. PATCH/DELETE: owner or staff only."""
    report = (
        HazardReport.objects.exclude(status="rejected")
        .prefetch_related("media", "confirmations")
        .filter(pk=report_id)
        .first()
    )
    if not report:
        return Response({"error": "Report not found."}, status=404)

    if request.method == "GET":
        return Response(HazardReportSerializer(report, context={"request": request}).data)

    if not request.user.is_authenticated:
        return Response({"error": "Authentication required."}, status=status.HTTP_401_UNAUTHORIZED)
    if not (request.user.is_staff or report.user_id == request.user.pk):
        return Response({"error": "You can only modify your own reports."}, status=status.HTTP_403_FORBIDDEN)

    if request.method == "DELETE":
        report.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)

    ser = HazardReportSerializer(report, data=request.data, partial=True, context={"request": request})
    if not ser.is_valid():
        return Response({"error": "Invalid update data.", "details": ser.errors}, status=400)
    ser.save()
    return Response(ser.data)


@api_view(["GET"])
def community_reports_mine_view(request):
    """GET /api/community-reports/mine/ — authenticated user's own reports."""
    if not request.user.is_authenticated:
        return Response({"error": "Authentication required."}, status=status.HTTP_401_UNAUTHORIZED)
    qs = (
        HazardReport.objects.filter(user=request.user)
        .prefetch_related("media", "confirmations")
        .order_by("-created_at")
    )
    ser = HazardReportSerializer(qs, many=True, context={"request": request})
    return Response({"results": ser.data, "count": qs.count()})


def _submit_vote(request, report_id: int, confirmation_type: str):
    if not request.user.is_authenticated:
        return Response(
            {"error": "Please log in to confirm or flag community reports."},
            status=status.HTTP_401_UNAUTHORIZED,
        )

    report = HazardReport.objects.exclude(status="rejected").filter(pk=report_id).first()
    if not report:
        return Response({"error": "Report not found."}, status=404)

    user = request.user
    voter_key = ""

    try:
        with transaction.atomic():
            HazardConfirmation.objects.create(
                report=report,
                user=user,
                voter_key=voter_key,
                confirmation_type=confirmation_type,
            )
    except IntegrityError:
        return Response(
            {"error": "You have already submitted feedback for this report."},
            status=status.HTTP_409_CONFLICT,
        )

    report.refresh_status()
    return Response(HazardReportSerializer(report, context={"request": request}).data)


@api_view(["POST"])
def community_report_confirm_view(request, report_id: int):
    return _submit_vote(request, report_id, "still_happening")


@api_view(["POST"])
def community_report_resolve_view(request, report_id: int):
    return _submit_vote(request, report_id, "no_longer_happening")


@api_view(["POST"])
def community_report_flag_view(request, report_id: int):
    return _submit_vote(request, report_id, "not_accurate")
