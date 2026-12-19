"""Django admin moderation interface for Community Alerts."""

from django.contrib import admin

from apps.community_alerts.models import HazardConfirmation, HazardMedia, HazardReport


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
        "id", "hazard_type", "severity", "city", "state",
        "status", "verification_status", "created_at", "expires_at",
    )
    list_filter = ("hazard_type", "severity", "status", "verification_status", "state")
    search_fields = ("description", "address", "city", "county", "state", "zip_code")
    readonly_fields = ("created_at", "updated_at", "reporter_key")
    inlines = [HazardMediaInline, HazardConfirmationInline]
    actions = ["mark_officially_verified", "mark_under_review", "mark_resolved", "mark_rejected"]

    @admin.action(description="Mark selected reports as Officially Verified")
    def mark_officially_verified(self, request, queryset):
        queryset.update(verification_status="officially_verified", status="confirmed")

    @admin.action(description="Mark selected reports as Under Review")
    def mark_under_review(self, request, queryset):
        queryset.update(verification_status="under_review", status="under_review")

    @admin.action(description="Mark selected reports as Resolved")
    def mark_resolved(self, request, queryset):
        queryset.update(status="resolved")

    @admin.action(description="Reject selected reports")
    def mark_rejected(self, request, queryset):
        queryset.update(status="rejected")
