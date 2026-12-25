"""Django admin moderation interface for Community Alerts & Reputation."""

from django.contrib import admin

from apps.community_alerts.models import (
    HazardConfirmation,
    HazardMedia,
    HazardReport,
    ReputationProfile,
    ReputationTransaction,
    SpecializedBadge,
    UserBadge,
)
from apps.community_alerts.reputation import (
    reject_report_reward,
    validate_report_reward,
)


class HazardMediaInline(admin.TabularInline):
    model = HazardMedia
    extra = 0
    readonly_fields = ("media_type", "uploaded_at")


class HazardConfirmationInline(admin.TabularInline):
    model = HazardConfirmation
    extra = 0
    readonly_fields = ("user", "confirmation_type", "created_at")


@admin.register(HazardReport)
class HazardReportAdmin(admin.ModelAdmin):
    list_display = (
        "id", "user", "hazard_type", "severity", "city", "state",
        "status", "verification_status", "evidence_accepted", "created_at", "expires_at",
    )
    list_filter = ("hazard_type", "severity", "status", "verification_status", "evidence_accepted", "state")
    search_fields = ("description", "address", "city", "county", "state", "zip_code", "user__username")
    readonly_fields = ("created_at", "updated_at", "reporter_key")
    inlines = [HazardMediaInline, HazardConfirmationInline]
    actions = [
        "mark_officially_verified",
        "mark_officially_verified_with_evidence",
        "mark_under_review",
        "mark_resolved",
        "mark_rejected",
    ]

    @admin.action(description="Mark selected reports as Officially Verified (+20 XP total)")
    def mark_officially_verified(self, request, queryset):
        for report in queryset.select_related("user"):
            report.verification_status = "officially_verified"
            report.status = "confirmed"
            report.save(update_fields=["verification_status", "status", "updated_at"])
            validate_report_reward(
                report,
                award_evidence_bonus=False,
                actor=request.user,
                reason=f"Officially verified by moderator for report #{report.pk}",
            )

    @admin.action(description="Verify & accept media evidence (+25 XP total)")
    def mark_officially_verified_with_evidence(self, request, queryset):
        for report in queryset.select_related("user"):
            report.verification_status = "officially_verified"
            report.status = "confirmed"
            report.evidence_accepted = True
            report.save(update_fields=["verification_status", "status", "evidence_accepted", "updated_at"])
            validate_report_reward(
                report,
                award_evidence_bonus=True,
                actor=request.user,
                reason=f"Officially verified with useful media evidence for report #{report.pk}",
            )

    @admin.action(description="Mark selected reports as Under Review")
    def mark_under_review(self, request, queryset):
        queryset.update(verification_status="under_review", status="under_review")

    @admin.action(description="Mark selected reports as Resolved (no XP penalty)")
    def mark_resolved(self, request, queryset):
        queryset.update(status="resolved")

    @admin.action(description="Reject selected reports as false/spam/duplicate (cancel XP)")
    def mark_rejected(self, request, queryset):
        for report in queryset.select_related("user"):
            report.status = "rejected"
            report.save(update_fields=["status", "updated_at"])
            reject_report_reward(
                report,
                actor=request.user,
                reason=f"Rejected by moderator for report #{report.pk}",
            )


@admin.register(ReputationProfile)
class ReputationProfileAdmin(admin.ModelAdmin):
    list_display = (
        "user", "current_level", "confirmed_xp", "pending_xp",
        "show_on_leaderboard", "updated_at",
    )
    list_filter = ("current_level", "show_on_leaderboard")
    search_fields = ("user__username",)
    readonly_fields = ("confirmed_xp", "pending_xp", "current_level", "created_at", "updated_at")


@admin.register(ReputationTransaction)
class ReputationTransactionAdmin(admin.ModelAdmin):
    list_display = (
        "id", "user", "transaction_type", "xp_amount", "status",
        "report_ref_id", "hazard_type", "created_by", "created_at",
    )
    list_filter = ("transaction_type", "status", "hazard_type")
    search_fields = ("user__username", "description", "idempotency_key")
    readonly_fields = (
        "user", "hazard_report", "report_ref_id", "hazard_type",
        "transaction_type", "xp_amount", "status", "description",
        "idempotency_key", "created_by", "created_at",
    )


@admin.register(SpecializedBadge)
class SpecializedBadgeAdmin(admin.ModelAdmin):
    list_display = ("name", "code", "hazard_type", "threshold", "color")
    search_fields = ("name", "code", "hazard_type")


@admin.register(UserBadge)
class UserBadgeAdmin(admin.ModelAdmin):
    list_display = ("user", "badge", "unlocked_at")
    list_filter = ("badge",)
    search_fields = ("user__username", "badge__name")
    readonly_fields = ("unlocked_at",)
