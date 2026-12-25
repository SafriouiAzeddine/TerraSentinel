"""HTML views for user authentication (register, login, logout) and My Reports."""

from __future__ import annotations

from django.contrib import messages
from django.contrib.auth import get_user_model, login, logout
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from apps.community_alerts.forms import LoginForm, RegisterForm
from apps.community_alerts.models import (
    HazardReport,
    ReputationTransaction,
    SpecializedBadge,
    UserBadge,
)
from apps.community_alerts.reputation import (
    build_reputation_snapshot,
    ensure_specialized_badges_seeded,
    get_leaderboard,
    get_or_create_profile,
)

User = get_user_model()


def _safe_next_url(request):
    next_url = request.POST.get("next") or request.GET.get("next") or "/"
    if not url_has_allowed_host_and_scheme(
        next_url,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        return "/"
    return next_url


def register_view(request):
    if request.user.is_authenticated:
        return redirect("/")
    next_url = _safe_next_url(request)
    if request.method == "POST":
        form = RegisterForm(request.POST)
        if form.is_valid():
            user = form.save()
            login(request, user)
            messages.success(request, "Account created! You can now report hazards.")
            return redirect(next_url)
    else:
        form = RegisterForm()
    return render(request, "auth/register.html", {"form": form, "next": next_url})


def login_view(request):
    if request.user.is_authenticated:
        return redirect("/")
    next_url = _safe_next_url(request)
    if request.method == "POST":
        form = LoginForm(request=request, data=request.POST)
        if form.is_valid():
            login(request, form.user_cache)
            return redirect(next_url)
    else:
        form = LoginForm(request=request)
    return render(request, "auth/login.html", {"form": form, "next": next_url})


@require_POST
def logout_view(request):
    logout(request)
    return redirect("/")


@login_required(login_url="/login/")
def my_reports_view(request):
    reports = (
        HazardReport.objects.filter(user=request.user)
        .prefetch_related("media", "confirmations")
        .order_by("-created_at")
    )
    return render(request, "dashboard/my_reports.html", {"reports": reports})


@login_required(login_url="/login/")
@require_POST
def delete_my_report_view(request, report_id: int):
    qs = HazardReport.objects.all() if request.user.is_staff else HazardReport.objects.filter(user=request.user)
    report = get_object_or_404(qs, pk=report_id)
    report.delete()
    messages.success(request, "Report deleted.")
    return redirect("my-reports")


def _build_profile_context(target_user, *, is_owner: bool):
    ensure_specialized_badges_seeded()
    reputation = build_reputation_snapshot(target_user, include_pending_level_up=is_owner)

    earned_map = {
        ub.badge_id: ub.unlocked_at
        for ub in UserBadge.objects.filter(user=target_user)
    }
    validated_counts_by_type = {}
    for row in (
        ReputationTransaction.objects.filter(
            user=target_user,
            transaction_type="REPORT_VALIDATED",
            status="confirmed",
        )
        .exclude(hazard_type="")
        .values_list("hazard_type")
    ):
        ht = row[0]
        validated_counts_by_type[ht] = validated_counts_by_type.get(ht, 0) + 1

    all_badges = []
    for badge in SpecializedBadge.objects.all():
        current_count = validated_counts_by_type.get(badge.hazard_type, 0)
        unlocked_at = earned_map.get(badge.id)
        all_badges.append({
            "badge": badge,
            "unlocked": unlocked_at is not None,
            "unlocked_at": unlocked_at,
            "current_count": current_count,
            "progress_pct": min(100, int((current_count / max(1, badge.threshold)) * 100)),
        })

    # Recent reports (privacy-conscious: city/state only, never street address or email)
    reports = list(
        HazardReport.objects.filter(user=target_user)
        .order_by("-created_at")[:3]
    )
    tx_by_report: dict[int, dict[str, int]] = {}
    for tx in ReputationTransaction.objects.filter(
        user=target_user,
        report_ref_id__in=[r.id for r in reports],
    ):
        bucket = tx_by_report.setdefault(tx.report_ref_id, {"confirmed": 0, "pending": 0})
        if tx.status == "confirmed":
            bucket["confirmed"] += tx.xp_amount
        elif tx.status == "pending":
            bucket["pending"] += tx.xp_amount

    contributions = []
    for r in reports:
        xp_info = tx_by_report.get(r.id, {"confirmed": 0, "pending": 0})
        loc = ", ".join(p for p in (r.city, r.state) if p) or "United States"
        if r.status == "rejected":
            display_status = "Rejected"
        elif r.verification_status in ("community_confirmed", "officially_verified"):
            display_status = "Confirmed"
        elif r.status == "resolved":
            display_status = "Resolved"
        elif r.status == "expired":
            display_status = "Expired"
        else:
            display_status = "Pending Review"
        contributions.append({
            "id": r.id,
            "hazard_label": r.get_hazard_type_display(),
            "created_at": r.created_at,
            "location": loc,
            "display_status": display_status,
            "confirmed_xp": xp_info["confirmed"],
            "pending_xp": xp_info["pending"],
        })

    ctx = {
        "profile_user": target_user,
        "is_owner": is_owner,
        "avatar_initials": target_user.username[:2].upper(),
        "reputation": reputation,
        "all_badges": all_badges,
        "contributions": contributions,
        "transactions": (
            ReputationTransaction.objects.filter(user=target_user).order_by("-created_at", "-id")[:25]
            if is_owner
            else []
        ),
    }
    return ctx


@login_required(login_url="/login/")
def my_profile_view(request):
    ctx = _build_profile_context(request.user, is_owner=True)
    return render(request, "auth/profile.html", ctx)


def public_profile_view(request, username: str):
    target = get_object_or_404(User, username=username)
    is_owner = request.user.is_authenticated and request.user.pk == target.pk
    ctx = _build_profile_context(target, is_owner=is_owner)
    return render(request, "auth/profile.html", ctx)


@login_required(login_url="/login/")
@require_POST
def toggle_leaderboard_visibility_view(request):
    profile = get_or_create_profile(request.user)
    profile.show_on_leaderboard = request.POST.get("show_on_leaderboard") == "on"
    profile.save(update_fields=["show_on_leaderboard", "updated_at"])
    messages.success(
        request,
        "Leaderboard visibility updated: you are now "
        + ("visible on the leaderboard." if profile.show_on_leaderboard else "hidden from the leaderboard."),
    )
    return redirect("my-profile")


def leaderboard_view(request):
    period = (request.GET.get("period") or "all_time").strip().lower()
    if period not in ("all_time", "monthly"):
        period = "all_time"
    try:
        page = max(1, int(request.GET.get("page", 1)))
    except ValueError:
        page = 1
    data = get_leaderboard(period=period, page=page, page_size=20, current_user=request.user)
    entries = data["results"]
    podium = []
    remaining = entries
    if page == 1 and entries:
        top3 = entries[:3]
        # Arrange podium: [2nd, 1st, 3rd] on desktop when 3 exist, else [1st, ...]
        if len(top3) == 3:
            podium = [top3[1], top3[0], top3[2]]
        else:
            podium = top3
        remaining = entries[3:]
    total_pages = max(1, (data["count"] + data["page_size"] - 1) // data["page_size"])
    return render(request, "dashboard/leaderboard.html", {
        "leaderboard": data,
        "podium": podium,
        "remaining": remaining,
        "total_pages": total_pages,
        "has_prev": page > 1,
        "has_next": page < total_pages,
        "prev_page": page - 1,
        "next_page": page + 1,
    })


def reputation_levels_view(request):
    from apps.community_alerts.reputation_config import REPUTATION_LEVELS

    user_rep = (
        build_reputation_snapshot(request.user, include_pending_level_up=False)
        if request.user.is_authenticated
        else None
    )
    return render(request, "dashboard/levels.html", {
        "levels": REPUTATION_LEVELS,
        "user_reputation": user_rep,
    })
