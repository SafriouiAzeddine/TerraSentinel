"""Database models for ClimaGuard Community Alerts (Waze-style hazard reporting)."""

from __future__ import annotations

from datetime import timedelta
from pathlib import PurePosixPath
from uuid import uuid4

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils import timezone


HAZARD_TYPE_CHOICES = [
    ("earthquake", "Earthquake"),
    ("flood", "Flood"),
    ("storm", "Storm"),
    ("heavy_rainfall", "Heavy Rainfall"),
    ("heavy_snowfall", "Heavy Snowfall"),
    ("other", "Other Natural Hazard"),
]

SEVERITY_CHOICES = [
    ("low", "Low"),
    ("moderate", "Moderate"),
    ("high", "High"),
]

STATUS_CHOICES = [
    ("active", "Active"),
    ("confirmed", "Confirmed"),
    ("under_review", "Under Review"),
    ("resolved", "Resolved"),
    ("expired", "Expired"),
    ("rejected", "Rejected"),
]

VERIFICATION_CHOICES = [
    ("community_reported", "Community Report"),
    ("community_confirmed", "Community Confirmed"),
    ("under_review", "Under Review"),
    ("officially_verified", "Officially Verified"),
]

CONFIRMATION_TYPE_CHOICES = [
    ("still_happening", "Still Happening"),
    ("no_longer_happening", "No Longer Happening"),
    ("not_accurate", "Not Accurate"),
]

MEDIA_TYPE_CHOICES = [
    ("image", "Image"),
    ("video", "Video"),
]

# Active display duration per hazard type (hours). Reports stay in history after expiry.
HAZARD_EXPIRY_HOURS: dict[str, int] = {
    "storm": 12,
    "heavy_rainfall": 12,
    "heavy_snowfall": 24,
    "flood": 48,
    "earthquake": 72,
    "other": 24,
}


def default_expiry_for(hazard_type: str, created_at=None):
    base = created_at or timezone.now()
    hours = HAZARD_EXPIRY_HOURS.get(hazard_type, 24)
    return base + timedelta(hours=hours)


def hazard_media_upload_path(instance, filename: str) -> str:
    safe_filename = PurePosixPath(filename.replace("\\", "/")).name
    return f"hazard_media/{uuid4()}/{safe_filename}"


class HazardReport(models.Model):
    """User-submitted natural hazard observation tied to exact coordinates."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="hazard_reports",
    )
    reporter_key = models.CharField(max_length=64, blank=True, default="", db_index=True)

    hazard_type = models.CharField(max_length=32, choices=HAZARD_TYPE_CHOICES, db_index=True)
    severity = models.CharField(max_length=16, choices=SEVERITY_CHOICES, db_index=True)
    description = models.TextField(blank=True, default="", max_length=1000)

    latitude = models.FloatField(
        validators=[MinValueValidator(-90.0), MaxValueValidator(90.0)]
    )
    longitude = models.FloatField(
        validators=[MinValueValidator(-180.0), MaxValueValidator(180.0)]
    )
    address = models.CharField(max_length=255, blank=True, default="")
    city = models.CharField(max_length=120, blank=True, default="", db_index=True)
    county = models.CharField(max_length=120, blank=True, default="")
    state = models.CharField(max_length=64, blank=True, default="", db_index=True)
    zip_code = models.CharField(max_length=20, blank=True, default="")

    # Optional real road segment GeoJSON (never invented; populated only when matched).
    road_geojson = models.JSONField(null=True, blank=True)

    status = models.CharField(
        max_length=24, choices=STATUS_CHOICES, default="active", db_index=True
    )
    verification_status = models.CharField(
        max_length=32,
        choices=VERIFICATION_CHOICES,
        default="community_reported",
        db_index=True,
    )

    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)
    expires_at = models.DateTimeField(null=True, blank=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["status", "hazard_type"]),
            models.Index(fields=["severity", "created_at"]),
            models.Index(fields=["state", "city"]),
            models.Index(fields=["latitude", "longitude"]),
        ]

    def clean(self):
        if self.latitude is not None and not (-90.0 <= self.latitude <= 90.0):
            raise ValidationError({"latitude": "Latitude must be between -90 and 90."})
        if self.longitude is not None and not (-180.0 <= self.longitude <= 180.0):
            raise ValidationError({"longitude": "Longitude must be between -180 and 180."})

    def save(self, *args, **kwargs):
        if not self.expires_at:
            self.expires_at = default_expiry_for(self.hazard_type, self.created_at)
        super().save(*args, **kwargs)

    @property
    def is_expired(self) -> bool:
        return bool(self.expires_at and timezone.now() >= self.expires_at)

    def confirmation_counts(self) -> dict[str, int]:
        qs = self.confirmations.all()
        counts = {
            "still_happening": 0,
            "no_longer_happening": 0,
            "not_accurate": 0,
        }
        for c in qs:
            if c.confirmation_type in counts:
                counts[c.confirmation_type] += 1
        return counts

    def credibility_score(self, counts: dict[str, int] | None = None, has_media: bool | None = None) -> dict:
        """Compute transparent community credibility indicator (never auto-verifies officially)."""
        if counts is None:
            counts = self.confirmation_counts()
        if has_media is None:
            has_media = self.media.exists()

        pos = counts["still_happening"]
        ended = counts["no_longer_happening"]
        neg = counts["not_accurate"]

        score = 35
        score += min(pos * 12, 40)
        if has_media:
            score += 15
        if self.address or self.city or self.state:
            score += 10
        score -= min(neg * 18, 45)
        score -= min(ended * 8, 25)
        if self.verification_status == "officially_verified":
            score = 100
        elif self.status in ("rejected",):
            score = 0
        elif self.is_expired:
            score = max(0, score - 15)

        score = max(0, min(100, int(score)))
        if score >= 75:
            label = "High"
        elif score >= 45:
            label = "Moderate"
        else:
            label = "Low"
        return {"score": score, "label": label}

    def refresh_status(self) -> None:
        """Update community status based on votes while never auto-assigning official verification."""
        if self.verification_status == "officially_verified" or self.status == "rejected":
            return

        counts = self.confirmation_counts()
        pos = counts["still_happening"]
        ended = counts["no_longer_happening"]
        neg = counts["not_accurate"]

        if neg >= 2 and neg >= pos:
            self.status = "under_review"
            self.verification_status = "under_review"
        elif ended >= 3 and ended > pos:
            self.status = "resolved"
        elif pos >= 2 and pos > neg and pos >= ended:
            self.status = "confirmed"
            self.verification_status = "community_confirmed"
        elif self.is_expired and self.status in ("active", "confirmed"):
            self.status = "expired"
        elif self.status == "under_review" and pos >= neg + 2:
            self.status = "confirmed"
            self.verification_status = "community_confirmed"

        self.save(update_fields=["status", "verification_status", "updated_at"])

    def __str__(self) -> str:
        loc = self.city or self.state or f"{self.latitude:.3f}, {self.longitude:.3f}"
        return f"{self.get_hazard_type_display()} ({self.severity}) — {loc}"


class HazardMedia(models.Model):
    """Photo or video attachment for a community hazard report."""

    report = models.ForeignKey(HazardReport, on_delete=models.CASCADE, related_name="media")
    file = models.FileField(upload_to=hazard_media_upload_path)
    media_type = models.CharField(max_length=16, choices=MEDIA_TYPE_CHOICES)
    uploaded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["uploaded_at"]

    def __str__(self) -> str:
        return f"{self.media_type} for report #{self.report_id}"


class HazardConfirmation(models.Model):
    """Single confirmation/vote per user (or voter_key) on a hazard report."""

    report = models.ForeignKey(
        HazardReport, on_delete=models.CASCADE, related_name="confirmations"
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="hazard_confirmations",
    )
    voter_key = models.CharField(max_length=64, blank=True, default="", db_index=True)
    confirmation_type = models.CharField(max_length=24, choices=CONFIRMATION_TYPE_CHOICES)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["report", "user"],
                condition=models.Q(user__isnull=False),
                name="uniq_report_user_confirmation",
            ),
            models.UniqueConstraint(
                fields=["report", "voter_key"],
                condition=models.Q(user__isnull=True) & ~models.Q(voter_key=""),
                name="uniq_report_voterkey_confirmation",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.confirmation_type} on report #{self.report_id}"
