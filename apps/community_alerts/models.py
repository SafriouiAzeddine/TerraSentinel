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
    ("drought", "Drought"),
    ("heatwave", "Heatwave"),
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
    "drought": 72,
    "heatwave": 72,
    "earthquake": 72,
    "other": 24,
}

# Central mapping between map category slugs and community hazard_type values.
MAP_CATEGORY_TO_HAZARD_TYPE: dict[str, str | None] = {
    "all": None,
    "snowfall": "heavy_snowfall",
    "storms": "storm",
    "drought": "drought",
    "floods": "flood",
    "heatwaves": "heatwave",
    "precipitation": "heavy_rainfall",
    "earthquake": "earthquake",
    "other": "other",
}

HAZARD_TYPE_TO_MAP_CATEGORY: dict[str, str] = {
    v: k for k, v in MAP_CATEGORY_TO_HAZARD_TYPE.items() if v is not None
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

    # Set by moderation when attached photo/video evidence is accepted as useful.
    evidence_accepted = models.BooleanField(default=False)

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
        """Update community status based on other users' votes (never auto-assigns official verification)."""
        if self.verification_status == "officially_verified" or self.status == "rejected":
            return

        from apps.community_alerts.reputation_config import (
            COMMUNITY_CONFIRM_MIN_VOTES,
            COMMUNITY_RESOLVE_MIN_VOTES,
            COMMUNITY_REVIEW_MIN_FLAGS,
        )

        # Exclude self-votes from community corroboration counts
        qs = self.confirmations.all()
        if self.user_id:
            qs = qs.exclude(user_id=self.user_id)

        pos = 0
        ended = 0
        neg = 0
        for c in qs:
            if c.confirmation_type == "still_happening":
                pos += 1
            elif c.confirmation_type == "no_longer_happening":
                ended += 1
            elif c.confirmation_type == "not_accurate":
                neg += 1

        if neg >= COMMUNITY_REVIEW_MIN_FLAGS and neg >= pos:
            self.status = "under_review"
            self.verification_status = "under_review"
        elif ended >= COMMUNITY_RESOLVE_MIN_VOTES and ended > pos:
            self.status = "resolved"
        elif pos >= COMMUNITY_CONFIRM_MIN_VOTES and pos > neg and pos >= ended:
            self.status = "confirmed"
            self.verification_status = "community_confirmed"
        elif self.is_expired and self.status in ("active", "confirmed"):
            self.status = "expired"
        elif self.status == "under_review" and pos >= neg + COMMUNITY_CONFIRM_MIN_VOTES:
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


TRANSACTION_TYPE_CHOICES = [
    ("REPORT_SUBMITTED", "Report Submitted"),
    ("REPORT_VALIDATED", "Report Validated"),
    ("EVIDENCE_BONUS", "Evidence Bonus"),
    ("REPORT_REJECTED", "Report Rejected"),
    ("XP_REVERSAL", "XP Reversal"),
    ("ADMIN_ADJUSTMENT", "Admin Adjustment"),
]

TRANSACTION_STATUS_CHOICES = [
    ("pending", "Pending"),
    ("confirmed", "Confirmed"),
    ("cancelled", "Cancelled"),
]


class ReputationProfile(models.Model):
    """Per-user community reputation summary derived from the XP ledger."""

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="reputation_profile",
    )
    confirmed_xp = models.IntegerField(default=0, db_index=True)
    pending_xp = models.IntegerField(default=0)
    current_level = models.CharField(max_length=24, default="newcomer", db_index=True)
    last_seen_level = models.CharField(max_length=24, default="newcomer")
    show_on_leaderboard = models.BooleanField(default=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-confirmed_xp", "user__username"]
        verbose_name = "Reputation Profile"
        verbose_name_plural = "Reputation Profiles"

    def __str__(self) -> str:
        return f"{self.user.username} — {self.current_level} ({self.confirmed_xp} XP)"


class ReputationTransaction(models.Model):
    """Append-only, idempotent XP ledger entry backing all reputation totals."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="reputation_transactions",
    )
    hazard_report = models.ForeignKey(
        HazardReport,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="reputation_transactions",
    )
    report_ref_id = models.PositiveBigIntegerField(null=True, blank=True, db_index=True)
    hazard_type = models.CharField(max_length=32, blank=True, default="", db_index=True)
    transaction_type = models.CharField(
        max_length=24, choices=TRANSACTION_TYPE_CHOICES, db_index=True
    )
    xp_amount = models.IntegerField()
    status = models.CharField(
        max_length=16, choices=TRANSACTION_STATUS_CHOICES, default="pending", db_index=True
    )
    description = models.CharField(max_length=255, blank=True, default="")
    idempotency_key = models.CharField(max_length=120, unique=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="created_reputation_transactions",
    )
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        indexes = [
            models.Index(fields=["user", "status", "created_at"]),
            models.Index(fields=["status", "created_at"]),
            models.Index(fields=["user", "transaction_type", "status"]),
        ]
        verbose_name = "Reputation Transaction"
        verbose_name_plural = "Reputation Transactions"

    def __str__(self) -> str:
        return f"{self.user.username} {self.transaction_type} {self.xp_amount:+d} XP ({self.status})"


class SpecializedBadge(models.Model):
    """Configurable hazard-category achievement badge definition."""

    code = models.CharField(max_length=48, unique=True)
    hazard_type = models.CharField(max_length=32, db_index=True)
    name = models.CharField(max_length=64)
    description = models.CharField(max_length=255, blank=True, default="")
    threshold = models.PositiveIntegerField(default=3)
    color = models.CharField(max_length=16, default="#174D36")
    accent = models.CharField(max_length=16, default="#DCFCE7")

    class Meta:
        ordering = ["name"]
        verbose_name = "Specialized Badge"
        verbose_name_plural = "Specialized Badges"

    def __str__(self) -> str:
        return f"{self.name} ({self.threshold} validated {self.hazard_type})"


class UserBadge(models.Model):
    """Awarded specialized badge record for a user (unique per user & badge)."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="earned_badges",
    )
    badge = models.ForeignKey(
        SpecializedBadge,
        on_delete=models.CASCADE,
        related_name="holders",
    )
    unlocked_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-unlocked_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["user", "badge"],
                name="uniq_user_specialized_badge",
            ),
        ]
        verbose_name = "User Badge"
        verbose_name_plural = "User Badges"

    def __str__(self) -> str:
        return f"{self.user.username} earned {self.badge.name}"
