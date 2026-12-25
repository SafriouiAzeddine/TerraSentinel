"""DRF serializers for ClimaGuard Community Alerts."""

from __future__ import annotations

from rest_framework import serializers

from apps.community_alerts.models import HazardMedia, HazardReport
from apps.community_alerts.reputation import build_compact_author_badge


class HazardMediaSerializer(serializers.ModelSerializer):
    url = serializers.SerializerMethodField()

    class Meta:
        model = HazardMedia
        fields = ("id", "media_type", "url", "uploaded_at")

    def get_url(self, obj: HazardMedia) -> str:
        try:
            url = obj.file.url
        except Exception:
            return ""
        request = self.context.get("request")
        if request and url.startswith("/"):
            return request.build_absolute_uri(url)
        return url


class HazardReportSerializer(serializers.ModelSerializer):
    hazard_type_label = serializers.CharField(source="get_hazard_type_display", read_only=True)
    severity_label = serializers.CharField(source="get_severity_display", read_only=True)
    status_label = serializers.CharField(source="get_status_display", read_only=True)
    verification_label = serializers.CharField(source="get_verification_status_display", read_only=True)
    media = HazardMediaSerializer(many=True, read_only=True)
    confirmations = serializers.SerializerMethodField()
    credibility = serializers.SerializerMethodField()
    source_label = serializers.SerializerMethodField()
    reporter_username = serializers.SerializerMethodField()
    reporter_badge = serializers.SerializerMethodField()
    is_expired = serializers.BooleanField(read_only=True)
    last_community_update = serializers.SerializerMethodField()

    class Meta:
        model = HazardReport
        fields = (
            "id",
            "hazard_type",
            "hazard_type_label",
            "severity",
            "severity_label",
            "description",
            "latitude",
            "longitude",
            "address",
            "city",
            "county",
            "state",
            "zip_code",
            "road_geojson",
            "evidence_accepted",
            "status",
            "status_label",
            "verification_status",
            "verification_label",
            "source_label",
            "reporter_username",
            "reporter_badge",
            "confirmations",
            "credibility",
            "media",
            "is_expired",
            "created_at",
            "updated_at",
            "expires_at",
            "last_community_update",
        )
        read_only_fields = (
            "id", "status", "verification_status", "road_geojson", "evidence_accepted",
            "created_at", "updated_at", "expires_at",
        )

    def get_confirmations(self, obj: HazardReport) -> dict[str, int]:
        return obj.confirmation_counts()

    def get_credibility(self, obj: HazardReport) -> dict:
        counts = obj.confirmation_counts()
        return obj.credibility_score(counts=counts, has_media=obj.media.exists())

    def get_source_label(self, obj: HazardReport) -> str:
        if obj.verification_status == "officially_verified":
            return "Officially Verified"
        if obj.verification_status == "community_confirmed":
            return "Community Confirmed"
        if obj.verification_status == "under_review":
            return "Under Review"
        return "Community Report"

    def get_reporter_username(self, obj: HazardReport) -> str:
        if obj.user_id and obj.user:
            return obj.user.username
        return "Community Member"

    def get_reporter_badge(self, obj: HazardReport) -> dict:
        user = obj.user if (obj.user_id and obj.user) else None
        return build_compact_author_badge(user)

    def get_last_community_update(self, obj: HazardReport):
        latest = obj.confirmations.order_by("-created_at").first()
        return latest.created_at if latest else obj.updated_at

    def validate_latitude(self, value: float) -> float:
        if not (-90.0 <= float(value) <= 90.0):
            raise serializers.ValidationError("Latitude must be between -90 and 90.")
        return float(value)

    def validate_longitude(self, value: float) -> float:
        if not (-180.0 <= float(value) <= 180.0):
            raise serializers.ValidationError("Longitude must be between -180 and 180.")
        return float(value)
