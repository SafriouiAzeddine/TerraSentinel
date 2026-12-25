"""Central configuration for TerraSentinel Community Reputation, XP & Badges.

All XP reward amounts, level thresholds, and specialized badge definitions live
here so they can be tuned in one place without touching views or templates.
"""

from __future__ import annotations

from typing import Any

# ---------------------------------------------------------------------------
# XP Reward Rules
# ---------------------------------------------------------------------------

XP_REWARDS: dict[str, int] = {
    "report_submitted_pending": 5,
    "report_validated_bonus": 15,  # +5 converted from pending = 20 total confirmed XP
    "evidence_accepted_bonus": 5,  # awarded when moderation marks media useful
}

# Community confirmation thresholds (never treated as official verification)
COMMUNITY_CONFIRM_MIN_VOTES = 2
COMMUNITY_REVIEW_MIN_FLAGS = 2
COMMUNITY_RESOLVE_MIN_VOTES = 3

# ---------------------------------------------------------------------------
# Reputation Levels (confirmed XP only determines level & stars)
# Ordered from lowest to highest min_xp.
# ---------------------------------------------------------------------------

REPUTATION_LEVELS: list[dict[str, Any]] = [
    {
        "key": "newcomer",
        "name": "Newcomer",
        "stars": 0,
        "min_xp": 0,
        "xp_range_label": "0–49 XP",
        "color": "#64748B",
        "accent": "#E2E8F0",
        "description": "New member of the community.",
    },
    {
        "key": "explorer",
        "name": "Explorer",
        "stars": 1,
        "min_xp": 50,
        "xp_range_label": "50–149 XP",
        "color": "#0D9488",
        "accent": "#CCFBF1",
        "description": "First meaningful contributions.",
    },
    {
        "key": "bronze",
        "name": "Bronze",
        "stars": 2,
        "min_xp": 150,
        "xp_range_label": "150–299 XP",
        "color": "#B45309",
        "accent": "#FEF3C7",
        "description": "Regular contributor.",
    },
    {
        "key": "silver",
        "name": "Silver",
        "stars": 3,
        "min_xp": 300,
        "xp_range_label": "300–599 XP",
        "color": "#64748B",
        "accent": "#E2E8F0",
        "description": "Recognized contributor.",
    },
    {
        "key": "gold",
        "name": "Gold",
        "stars": 4,
        "min_xp": 600,
        "xp_range_label": "600–999 XP",
        "color": "#D97706",
        "accent": "#FEF3C7",
        "description": "Experienced contributor.",
    },
    {
        "key": "diamond",
        "name": "Diamond",
        "stars": 5,
        "min_xp": 1000,
        "xp_range_label": "1,000+ XP",
        "color": "#0284C7",
        "accent": "#E0F2FE",
        "description": "Outstanding community member.",
    },
]

# ---------------------------------------------------------------------------
# Specialized Hazard Badges (separate from general XP reputation level)
# Threshold = minimum number of validated reports in that hazard category.
# ---------------------------------------------------------------------------

SPECIALIZED_BADGES: list[dict[str, Any]] = [
    {
        "code": "flood_guardian",
        "hazard_type": "flood",
        "name": "Flood Guardian",
        "threshold": 3,
        "color": "#1D4ED8",
        "accent": "#DBEAFE",
        "description": "Validated flood hazard reports protecting local communities.",
    },
    {
        "code": "storm_watcher",
        "hazard_type": "storm",
        "name": "Storm Watcher",
        "threshold": 3,
        "color": "#6D28D9",
        "accent": "#EDE9FE",
        "description": "Validated severe storm reports supporting situational awareness.",
    },
    {
        "code": "drought_defender",
        "hazard_type": "drought",
        "name": "Drought Defender",
        "threshold": 3,
        "color": "#B45309",
        "accent": "#FEF3C7",
        "description": "Validated drought observations aiding environmental tracking.",
    },
    {
        "code": "heat_guardian",
        "hazard_type": "heatwave",
        "name": "Heat Guardian",
        "threshold": 3,
        "color": "#DC2626",
        "accent": "#FEE2E2",
        "description": "Validated extreme heat reports raising public safety awareness.",
    },
    {
        "code": "snow_sentinel",
        "hazard_type": "heavy_snowfall",
        "name": "Snow Sentinel",
        "threshold": 3,
        "color": "#0E7490",
        "accent": "#CFFAFE",
        "description": "Validated heavy snowfall reports tracking winter hazards.",
    },
    {
        "code": "rainfall_observer",
        "hazard_type": "heavy_rainfall",
        "name": "Rainfall Observer",
        "threshold": 3,
        "color": "#047857",
        "accent": "#D1FAE5",
        "description": "Validated heavy rainfall reports documenting local impacts.",
    },
    {
        "code": "seismic_sentinel",
        "hazard_type": "earthquake",
        "name": "Seismic Sentinel",
        "threshold": 3,
        "color": "#7C2D12",
        "accent": "#FFEDD5",
        "description": "Validated earthquake observations supporting rapid awareness.",
    },
]

SPECIALIZED_BADGES_BY_HAZARD: dict[str, dict[str, Any]] = {
    b["hazard_type"]: b for b in SPECIALIZED_BADGES
}

REPUTATION_LEVELS_BY_KEY: dict[str, dict[str, Any]] = {
    lvl["key"]: lvl for lvl in REPUTATION_LEVELS
}


def get_level_for_xp(confirmed_xp: int) -> dict[str, Any]:
    """Return the reputation level dict for a given confirmed XP total."""
    xp = max(0, int(confirmed_xp or 0))
    current = REPUTATION_LEVELS[0]
    for lvl in REPUTATION_LEVELS:
        if xp >= lvl["min_xp"]:
            current = lvl
        else:
            break
    return current


def get_progression(confirmed_xp: int) -> dict[str, Any]:
    """Return current level, next level, percentage, and remaining XP."""
    xp = max(0, int(confirmed_xp or 0))
    current_idx = 0
    for idx, lvl in enumerate(REPUTATION_LEVELS):
        if xp >= lvl["min_xp"]:
            current_idx = idx
        else:
            break

    current = REPUTATION_LEVELS[current_idx]
    if current_idx + 1 < len(REPUTATION_LEVELS):
        nxt = REPUTATION_LEVELS[current_idx + 1]
        span = max(1, nxt["min_xp"] - current["min_xp"])
        earned_in_tier = max(0, xp - current["min_xp"])
        pct = round(min(100.0, (earned_in_tier / span) * 100.0), 2)
        remaining = max(0, nxt["min_xp"] - xp)
        next_level_info: dict[str, Any] | None = {
            "key": nxt["key"],
            "name": nxt["name"],
            "stars": nxt["stars"],
            "required_xp": nxt["min_xp"],
            "color": nxt["color"],
            "accent": nxt["accent"],
        }
    else:
        pct = 100.0
        remaining = 0
        next_level_info = None

    return {
        "level": {
            "key": current["key"],
            "name": current["name"],
            "stars": current["stars"],
            "min_xp": current["min_xp"],
            "color": current["color"],
            "accent": current["accent"],
            "description": current["description"],
        },
        "next_level": next_level_info,
        "progress": {
            "percentage": pct,
            "remaining_xp": remaining,
        },
    }
