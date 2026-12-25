"""Transaction-safe, idempotent XP, Reputation & Specialized Badge engine.

All official XP calculations, level transitions, and achievement unlocks live
here on the server. Frontend values are never trusted.
"""

from __future__ import annotations

from datetime import datetime, timezone as dt_timezone
from typing import Any

from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.db.models import Count, Q, Sum
from django.utils import timezone

from apps.community_alerts.models import (
    HazardReport,
    ReputationProfile,
    ReputationTransaction,
    SpecializedBadge,
    UserBadge,
)
from apps.community_alerts.reputation_config import (
    REPUTATION_LEVELS_BY_KEY,
    SPECIALIZED_BADGES,
    XP_REWARDS,
    get_level_for_xp,
    get_progression,
)

User = get_user_model()


def ensure_specialized_badges_seeded() -> None:
    """Ensure all configured SpecializedBadge rows exist (idempotent)."""
    for cfg in SPECIALIZED_BADGES:
        SpecializedBadge.objects.get_or_create(
            code=cfg["code"],
            defaults={
                "hazard_type": cfg["hazard_type"],
                "name": cfg["name"],
                "description": cfg["description"],
                "threshold": cfg["threshold"],
                "color": cfg["color"],
                "accent": cfg["accent"],
            },
        )


def get_or_create_profile(user) -> ReputationProfile:
    profile, _ = ReputationProfile.objects.get_or_create(user=user)
    return profile


def _recalculate_profile_locked(user) -> tuple[ReputationProfile, bool, dict[str, Any] | None]:
    """Recompute confirmed/pending XP & level from the ledger inside a transaction.

    Returns (profile, leveled_up, previous_level_info).
    """
    profile, _ = ReputationProfile.objects.select_for_update().get_or_create(user=user)
    prev_level_key = profile.current_level

    agg = ReputationTransaction.objects.filter(user=user).aggregate(
        confirmed=Sum("xp_amount", filter=Q(status="confirmed")),
        pending=Sum("xp_amount", filter=Q(status="pending")),
    )
    confirmed_xp = max(0, int(agg["confirmed"] or 0))
    pending_xp = max(0, int(agg["pending"] or 0))
    new_level = get_level_for_xp(confirmed_xp)
    prev_level = REPUTATION_LEVELS_BY_KEY.get(prev_level_key, get_level_for_xp(0))

    profile.confirmed_xp = confirmed_xp
    profile.pending_xp = pending_xp
    profile.current_level = new_level["key"]
    profile.save(update_fields=["confirmed_xp", "pending_xp", "current_level", "updated_at"])

    leveled_up = new_level["stars"] > prev_level["stars"]
    return profile, leveled_up, prev_level if leveled_up else None


def recalculate_user_reputation(user) -> ReputationProfile:
    """Public helper to recompute a user's reputation profile safely."""
    with transaction.atomic():
        profile, _, _ = _recalculate_profile_locked(user)
    return profile


def _evaluate_specialized_badges(user) -> list[dict[str, Any]]:
    """Unlock any newly earned specialized hazard badges. Returns newly unlocked list."""
    ensure_specialized_badges_seeded()

    validated_by_type = dict(
        ReputationTransaction.objects.filter(
            user=user,
            transaction_type="REPORT_VALIDATED",
            status="confirmed",
        )
        .exclude(hazard_type="")
        .values_list("hazard_type")
        .annotate(cnt=Count("id"))
    )

    newly_unlocked: list[dict[str, Any]] = []
    for badge in SpecializedBadge.objects.all():
        count = validated_by_type.get(badge.hazard_type, 0)
        if count >= badge.threshold:
            _, created = UserBadge.objects.get_or_create(user=user, badge=badge)
            if created:
                newly_unlocked.append(serialize_badge(badge))
    return newly_unlocked


def record_report_submission(report: HazardReport) -> dict[str, Any]:
    """Award +5 pending XP when a user submits a hazard report (idempotent)."""
    if not report.user_id:
        return {"pending_xp": 0, "confirmed_xp": 0}

    user = report.user
    pending_amount = XP_REWARDS["report_submitted_pending"]
    idem_key = f"report:{report.pk}:submitted"

    with transaction.atomic():
        try:
            with transaction.atomic():
                ReputationTransaction.objects.create(
                    user=user,
                    hazard_report=report,
                    report_ref_id=report.pk,
                    hazard_type=report.hazard_type,
                    transaction_type="REPORT_SUBMITTED",
                    xp_amount=pending_amount,
                    status="pending",
                    description=f"Submitted {report.get_hazard_type_display()} report #{report.pk}",
                    idempotency_key=idem_key,
                )
            awarded = pending_amount
        except IntegrityError:
            awarded = 0

        _recalculate_profile_locked(user)

    return {"pending_xp": awarded, "confirmed_xp": 0}


def validate_report_reward(
    report: HazardReport,
    *,
    award_evidence_bonus: bool | None = None,
    actor=None,
    reason: str = "",
) -> dict[str, Any]:
    """Convert +5 pending XP to confirmed and award +15 validation bonus (idempotent).

    Optionally awards +5 bonus XP when useful photo/video evidence is accepted
    by moderation. Returns details including any level-up or new badges.
    """
    if not report.user_id:
        return {"confirmed_xp_added": 0, "leveled_up": False, "new_badges": []}

    user = report.user
    sub_amount = XP_REWARDS["report_submitted_pending"]
    val_bonus = XP_REWARDS["report_validated_bonus"]
    ev_bonus = XP_REWARDS["evidence_accepted_bonus"]
    added = 0

    with transaction.atomic():
        # 1. Convert initial pending submission reward to confirmed (create if missing).
        sub_tx, created = ReputationTransaction.objects.get_or_create(
            idempotency_key=f"report:{report.pk}:submitted",
            defaults={
                "user": user,
                "hazard_report": report,
                "report_ref_id": report.pk,
                "hazard_type": report.hazard_type,
                "transaction_type": "REPORT_SUBMITTED",
                "xp_amount": sub_amount,
                "status": "confirmed",
                "description": f"Confirmed submission XP for {report.get_hazard_type_display()} report #{report.pk}",
                "created_by": actor,
            },
        )
        if created:
            added += sub_amount
        elif sub_tx.status != "confirmed":
            sub_tx.status = "confirmed"
            sub_tx.description = f"Confirmed submission XP for {report.get_hazard_type_display()} report #{report.pk}"
            sub_tx.save(update_fields=["status", "description"])
            added += sub_tx.xp_amount

        # 2. Award +15 validation bonus once per report.
        val_key = f"report:{report.pk}:validated"
        try:
            with transaction.atomic():
                ReputationTransaction.objects.create(
                    user=user,
                    hazard_report=report,
                    report_ref_id=report.pk,
                    hazard_type=report.hazard_type,
                    transaction_type="REPORT_VALIDATED",
                    xp_amount=val_bonus,
                    status="confirmed",
                    description=reason or f"Validated {report.get_hazard_type_display()} report #{report.pk}",
                    idempotency_key=val_key,
                    created_by=actor,
                )
            added += val_bonus
        except IntegrityError:
            pass

        # 3. Optional +5 evidence bonus if moderation accepted useful media.
        should_award_evidence = (
            bool(award_evidence_bonus)
            if award_evidence_bonus is not None
            else bool(report.evidence_accepted)
        )
        if should_award_evidence and report.media.exists():
            if not report.evidence_accepted:
                report.evidence_accepted = True
                report.save(update_fields=["evidence_accepted", "updated_at"])
            ev_key = f"report:{report.pk}:evidence_bonus"
            try:
                with transaction.atomic():
                    ReputationTransaction.objects.create(
                        user=user,
                        hazard_report=report,
                        report_ref_id=report.pk,
                        hazard_type=report.hazard_type,
                        transaction_type="EVIDENCE_BONUS",
                        xp_amount=ev_bonus,
                        status="confirmed",
                        description=f"Useful media evidence accepted for report #{report.pk}",
                        idempotency_key=ev_key,
                        created_by=actor,
                    )
                added += ev_bonus
            except IntegrityError:
                pass

        profile, leveled_up, prev_level = _recalculate_profile_locked(user)

    new_badges = _evaluate_specialized_badges(user)
    return {
        "confirmed_xp_added": added,
        "leveled_up": leveled_up,
        "previous_level": prev_level,
        "profile": profile,
        "new_badges": new_badges,
    }


def reject_report_reward(report: HazardReport, *, actor=None, reason: str = "") -> dict[str, Any]:
    """Cancel pending XP when a report is rejected as fraudulent/duplicate/spam.

    If a report was previously confirmed, records an explicit XP_REVERSAL audit entry.
    Never called for natural expiry or resolution.
    """
    if not report.user_id:
        return {"cancelled_xp": 0, "reversed_xp": 0}

    user = report.user
    cancelled = 0
    reversed_xp = 0

    with transaction.atomic():
        txs = list(
            ReputationTransaction.objects.select_for_update().filter(
                user=user,
                report_ref_id=report.pk,
            )
        )
        for tx in txs:
            if tx.status == "pending":
                tx.status = "cancelled"
                tx.description = reason or f"Cancelled pending XP: report #{report.pk} rejected"
                tx.save(update_fields=["status", "description"])
                cancelled += tx.xp_amount
            elif tx.status == "confirmed" and tx.transaction_type in (
                "REPORT_SUBMITTED",
                "REPORT_VALIDATED",
                "EVIDENCE_BONUS",
            ):
                rev_key = f"report:{report.pk}:reversal:{tx.id}"
                try:
                    with transaction.atomic():
                        ReputationTransaction.objects.create(
                            user=user,
                            hazard_report=report,
                            report_ref_id=report.pk,
                            hazard_type=report.hazard_type,
                            transaction_type="XP_REVERSAL",
                            xp_amount=-abs(tx.xp_amount),
                            status="confirmed",
                            description=reason or f"Reversed {tx.transaction_type} XP: report #{report.pk} rejected",
                            idempotency_key=rev_key,
                            created_by=actor,
                        )
                    reversed_xp += abs(tx.xp_amount)
                except IntegrityError:
                    pass

        # Record rejection audit marker once
        try:
            with transaction.atomic():
                ReputationTransaction.objects.create(
                    user=user,
                    hazard_report=report,
                    report_ref_id=report.pk,
                    hazard_type=report.hazard_type,
                    transaction_type="REPORT_REJECTED",
                    xp_amount=0,
                    status="cancelled",
                    description=reason or f"Report #{report.pk} rejected by moderation",
                    idempotency_key=f"report:{report.pk}:rejected",
                    created_by=actor,
                )
        except IntegrityError:
            pass

        _recalculate_profile_locked(user)

    return {"cancelled_xp": cancelled, "reversed_xp": reversed_xp}


def apply_admin_adjustment(user, xp_amount: int, reason: str, actor=None) -> ReputationTransaction:
    """Create a manual admin XP adjustment recorded in the audit ledger."""
    import uuid

    with transaction.atomic():
        tx = ReputationTransaction.objects.create(
            user=user,
            transaction_type="ADMIN_ADJUSTMENT",
            xp_amount=int(xp_amount),
            status="confirmed",
            description=reason or "Manual moderator adjustment",
            idempotency_key=f"admin:{user.pk}:{uuid.uuid4().hex}",
            created_by=actor,
        )
        _recalculate_profile_locked(user)
    return tx


def serialize_badge(badge: SpecializedBadge, unlocked_at=None) -> dict[str, Any]:
    return {
        "code": badge.code,
        "hazard_type": badge.hazard_type,
        "name": badge.name,
        "description": badge.description,
        "threshold": badge.threshold,
        "color": badge.color,
        "accent": badge.accent,
        "unlocked_at": unlocked_at.isoformat() if unlocked_at else None,
    }


def get_user_report_stats(user) -> dict[str, int]:
    """Compute live report counts from HazardReport + historical ledger."""
    qs = HazardReport.objects.filter(user=user)
    submitted_live = qs.count()
    validated_live = qs.filter(
        verification_status__in=["community_confirmed", "officially_verified"]
    ).exclude(status="rejected").count()
    awaiting_review = qs.filter(
        status__in=["active", "under_review"],
        verification_status__in=["community_reported", "under_review"],
    ).count()
    # Ensure validated never drops below confirmed ledger count if reports were deleted
    validated_ledger = ReputationTransaction.objects.filter(
        user=user,
        transaction_type="REPORT_VALIDATED",
        status="confirmed",
    ).count()
    submitted_ledger = ReputationTransaction.objects.filter(
        user=user,
        transaction_type="REPORT_SUBMITTED",
    ).count()
    return {
        "submitted_reports": max(submitted_live, submitted_ledger),
        "validated_reports": max(validated_live, validated_ledger),
        "awaiting_review": awaiting_review,
    }


def build_reputation_snapshot(user, *, include_pending_level_up: bool = False) -> dict[str, Any]:
    """Return a clean, backend-derived reputation snapshot (safe for public use)."""
    profile = get_or_create_profile(user)
    progression = get_progression(profile.confirmed_xp)
    stats = get_user_report_stats(user)
    earned_badges = [
        serialize_badge(ub.badge, ub.unlocked_at)
        for ub in UserBadge.objects.filter(user=user).select_related("badge")
    ]

    snapshot: dict[str, Any] = {
        "confirmed_xp": profile.confirmed_xp,
        "pending_xp": profile.pending_xp,
        "level": progression["level"],
        "next_level": progression["next_level"],
        "progress": progression["progress"],
        "stats": {
            **stats,
            "specialized_badges_count": len(earned_badges),
        },
        "specialized_badges": earned_badges,
        "show_on_leaderboard": profile.show_on_leaderboard,
    }

    if include_pending_level_up:
        last_seen = REPUTATION_LEVELS_BY_KEY.get(profile.last_seen_level, get_level_for_xp(0))
        if progression["level"]["stars"] > last_seen["stars"]:
            snapshot["level_up"] = {
                "previous_level": last_seen["name"],
                "new_level": progression["level"]["name"],
                "stars": progression["level"]["stars"],
                "color": progression["level"]["color"],
                "accent": progression["level"]["accent"],
                "message": f"Congratulations! You've reached {progression['level']['name']}!",
            }
            profile.last_seen_level = progression["level"]["key"]
            profile.save(update_fields=["last_seen_level", "updated_at"])
        else:
            snapshot["level_up"] = None

    return snapshot


def build_compact_author_badge(user) -> dict[str, Any]:
    """Return lightweight public badge info for map popups and report cards."""
    if not user:
        return {
            "username": "Community Member",
            "level_key": "newcomer",
            "level_name": "Newcomer",
            "stars": 0,
            "color": "#64748B",
            "accent": "#E2E8F0",
            "confirmed_xp": 0,
            "profile_url": "",
        }
    profile = get_or_create_profile(user)
    lvl = get_level_for_xp(profile.confirmed_xp)
    return {
        "username": user.username,
        "level_key": lvl["key"],
        "level_name": lvl["name"],
        "stars": lvl["stars"],
        "color": lvl["color"],
        "accent": lvl["accent"],
        "confirmed_xp": profile.confirmed_xp,
        "profile_url": f"/users/{user.username}/",
    }


def get_leaderboard(
    *,
    period: str = "all_time",
    page: int = 1,
    page_size: int = 20,
    current_user=None,
) -> dict[str, Any]:
    """Return paginated all-time or monthly leaderboard using real confirmed XP."""
    page = max(1, int(page))
    page_size = min(100, max(1, int(page_size)))
    offset = (page - 1) * page_size
    auth_uid = current_user.pk if (current_user and getattr(current_user, "is_authenticated", False)) else None

    if period == "monthly":
        now = timezone.now()
        month_start = datetime(now.year, now.month, 1, tzinfo=dt_timezone.utc)
        rows = list(
            ReputationTransaction.objects.filter(
                status="confirmed",
                created_at__gte=month_start,
                user__reputation_profile__show_on_leaderboard=True,
            )
            .values("user_id", "user__username")
            .annotate(period_xp=Sum("xp_amount"))
            .filter(period_xp__gt=0)
        )
        all_row_uids = [r["user_id"] for r in rows]
        if auth_uid and auth_uid not in all_row_uids:
            all_row_uids.append(auth_uid)
        validated_by_uid = dict(
            ReputationTransaction.objects.filter(
                user_id__in=all_row_uids,
                transaction_type="REPORT_VALIDATED",
                status="confirmed",
                created_at__gte=month_start,
            )
            .values_list("user_id")
            .annotate(cnt=Count("id"))
        )
        # Deterministic sort: higher XP, then more valid reports, then username
        rows.sort(
            key=lambda r: (
                -int(r["period_xp"] or 0),
                -validated_by_uid.get(r["user_id"], 0),
                r["user__username"].lower(),
            )
        )
        total = len(rows)
        page_rows = rows[offset: offset + page_size]
        page_uids = [r["user_id"] for r in page_rows]
        if auth_uid and auth_uid not in page_uids:
            page_uids.append(auth_uid)
        profiles_by_uid = {
            p.user_id: p
            for p in ReputationProfile.objects.select_related("user").filter(user_id__in=page_uids)
        }
        entries = []
        for idx, r in enumerate(page_rows, start=offset + 1):
            p = profiles_by_uid.get(r["user_id"])
            if not p:
                continue
            lvl = get_level_for_xp(p.confirmed_xp)
            entries.append({
                "rank": idx,
                "username": p.user.username,
                "avatar_initials": p.user.username[:2].upper(),
                "level": {
                    "key": lvl["key"],
                    "name": lvl["name"],
                    "stars": lvl["stars"],
                    "color": lvl["color"],
                    "accent": lvl["accent"],
                },
                "confirmed_xp": int(r["period_xp"] or 0),
                "lifetime_confirmed_xp": p.confirmed_xp,
                "validated_reports": validated_by_uid.get(p.user_id, 0),
                "profile_url": f"/users/{p.user.username}/",
                "is_current_user": bool(auth_uid and p.user_id == auth_uid),
            })

        current_user_entry = None
        if auth_uid:
            for idx, r in enumerate(rows, start=1):
                if r["user_id"] == auth_uid:
                    p = profiles_by_uid.get(auth_uid)
                    if p:
                        lvl = get_level_for_xp(p.confirmed_xp)
                        current_user_entry = {
                            "rank": idx,
                            "username": p.user.username,
                            "avatar_initials": p.user.username[:2].upper(),
                            "level": {
                                "key": lvl["key"],
                                "name": lvl["name"],
                                "stars": lvl["stars"],
                                "color": lvl["color"],
                                "accent": lvl["accent"],
                            },
                            "confirmed_xp": int(r["period_xp"] or 0),
                            "validated_reports": validated_by_uid.get(auth_uid, 0),
                            "profile_url": f"/users/{p.user.username}/",
                        }
                    break

        return {
            "period": "monthly",
            "month_label": month_start.strftime("%B %Y"),
            "results": entries,
            "current_user_entry": current_user_entry,
            "count": total,
            "page": page,
            "page_size": page_size,
        }

    # All-time leaderboard: sort by confirmed_xp DESC, validated_reports DESC, username ASC
    all_profiles = list(
        ReputationProfile.objects.select_related("user")
        .filter(show_on_leaderboard=True)
    )
    all_uids = [p.user_id for p in all_profiles]
    validated_by_uid = dict(
        ReputationTransaction.objects.filter(
            user_id__in=all_uids,
            transaction_type="REPORT_VALIDATED",
            status="confirmed",
        )
        .values_list("user_id")
        .annotate(cnt=Count("id"))
    )
    all_profiles.sort(
        key=lambda p: (
            -p.confirmed_xp,
            -validated_by_uid.get(p.user_id, 0),
            p.user.username.lower(),
        )
    )
    total = len(all_profiles)
    items = all_profiles[offset: offset + page_size]
    entries = []
    for idx, p in enumerate(items, start=offset + 1):
        lvl = get_level_for_xp(p.confirmed_xp)
        entries.append({
            "rank": idx,
            "username": p.user.username,
            "avatar_initials": p.user.username[:2].upper(),
            "level": {
                "key": lvl["key"],
                "name": lvl["name"],
                "stars": lvl["stars"],
                "color": lvl["color"],
                "accent": lvl["accent"],
            },
            "confirmed_xp": p.confirmed_xp,
            "lifetime_confirmed_xp": p.confirmed_xp,
            "validated_reports": validated_by_uid.get(p.user_id, 0),
            "profile_url": f"/users/{p.user.username}/",
            "is_current_user": bool(auth_uid and p.user_id == auth_uid),
        })

    current_user_entry = None
    if auth_uid:
        for idx, p in enumerate(all_profiles, start=1):
            if p.user_id == auth_uid:
                lvl = get_level_for_xp(p.confirmed_xp)
                current_user_entry = {
                    "rank": idx,
                    "username": p.user.username,
                    "avatar_initials": p.user.username[:2].upper(),
                    "level": {
                        "key": lvl["key"],
                        "name": lvl["name"],
                        "stars": lvl["stars"],
                        "color": lvl["color"],
                        "accent": lvl["accent"],
                    },
                    "confirmed_xp": p.confirmed_xp,
                    "validated_reports": validated_by_uid.get(auth_uid, 0),
                    "profile_url": f"/users/{p.user.username}/",
                }
                break

    return {
        "period": "all_time",
        "results": entries,
        "current_user_entry": current_user_entry,
        "count": total,
        "page": page,
        "page_size": page_size,
    }


def backfill_all_reputation() -> dict[str, int]:
    """Idempotently compute reputation for all existing users and reports."""
    ensure_specialized_badges_seeded()
    reports = HazardReport.objects.select_related("user").filter(user__isnull=False)
    processed_reports = 0
    for report in reports:
        if report.status == "rejected":
            record_report_submission(report)
            reject_report_reward(report, reason="Backfill: report is rejected")
        elif report.verification_status in ("community_confirmed", "officially_verified"):
            validate_report_reward(
                report,
                award_evidence_bonus=report.evidence_accepted,
                reason="Backfill: report is validated",
            )
        else:
            record_report_submission(report)
        processed_reports += 1

    processed_users = 0
    for user in User.objects.all():
        recalculate_user_reputation(user)
        _evaluate_specialized_badges(user)
        processed_users += 1

    return {"reports": processed_reports, "users": processed_users}
