"""My Storm Plan rules: plain, readable Python, not a black box.

Everything in this module is a pure function of a small context dict, so it
can be unit-tested without any network or ML model:

    context = {
        "household": {"elderly": True, "pets": True, ...},   # 8 checkboxes
        "heavy_snow": bool,        # >= 5 cm snow forecast on the worst day
        "extreme_cold": bool,      # wind chill <= -18 C (0 F)
        "high_wind": bool,         # gusts >= 70 km/h
        "ice_risk": bool,          # rain then sub-zero temperatures
        "dangerous": bool,         # any dangerous day in the next 7 days
        "hours_until": int | None, # hours until the first dangerous weather
        "has_alerts": bool,        # active NWS winter alert for the state
    }

The plan is grouped into four phases: next_24h, before_storm, during, after.
Advice text follows NWS winter-safety, American Red Cross and CDC guidance
(sources are listed in the API response).
"""

from __future__ import annotations

from typing import Any, Callable

HOUSEHOLD_FLAGS = [
    "elderly",
    "young_children",
    "pets",
    "medical_electric",
    "no_car",
    "electric_heating",
    "lives_alone",
    "rural",
]

HOUSEHOLD_LABELS = {
    "elderly": "Elderly person in the household",
    "young_children": "Young children",
    "pets": "Pets",
    "medical_electric": "Medical equipment that needs electricity",
    "no_car": "No car",
    "electric_heating": "Electric-only heating",
    "lives_alone": "Lives alone",
    "rural": "Rural / remote",
}

PHASES = [
    ("next_24h", "Next 24 hours"),
    ("before_storm", "Before the storm"),
    ("during", "During the storm"),
    ("after", "After the storm"),
]


# ---------------------------------------------------------------------------
# Wind chill (NWS formula) and frostbite bands
# ---------------------------------------------------------------------------

def wind_chill_c(temp_c: float, wind_kmh: float) -> float:
    """NWS wind chill in Celsius.

    The official formula is defined in Fahrenheit/mph:
        WC = 35.74 + 0.6215*T - 35.75*V^0.16 + 0.4275*T*V^0.16
    It is only valid for T <= 50 F (10 C) and wind above 3 mph; outside that
    range the air temperature itself is returned.
    """
    temp_f = temp_c * 9.0 / 5.0 + 32.0
    wind_mph = wind_kmh / 1.609344
    if temp_f > 50.0 or wind_mph <= 3.0:
        return round(temp_c, 1)
    chill_f = (
        35.74
        + 0.6215 * temp_f
        - 35.75 * wind_mph ** 0.16
        + 0.4275 * temp_f * wind_mph ** 0.16
    )
    return round((chill_f - 32.0) * 5.0 / 9.0, 1)


def frostbite_band(wind_chill: float) -> str:
    """Approximate frostbite time on exposed skin, per the NWS chart."""
    if wind_chill <= -48:   # about -55 F
        return "frostbite possible in about 5 minutes on exposed skin"
    if wind_chill <= -40:   # about -40 F
        return "frostbite possible in about 10 minutes on exposed skin"
    if wind_chill <= -28:   # about -18 F; NWS chart: frostbite in ~30 min
        return "frostbite possible in about 30 minutes on exposed skin"
    if wind_chill <= -18:   # 0 F
        return "frostbite possible with prolonged exposure; cover exposed skin"
    return "low frostbite risk, but dress in warm layers"


# ---------------------------------------------------------------------------
# The rules table.
#
# Each rule is (phase, condition, advice). The condition is a small lambda
# over the context dict; the advice is either a string or a function of the
# context. To change the plan, edit this table - there is no other logic.
# ---------------------------------------------------------------------------

def _flag(name: str) -> Callable[[dict], bool]:
    return lambda ctx: bool(ctx["household"].get(name))


def _always(ctx: dict) -> bool:
    return True


def _dangerous(ctx: dict) -> bool:
    return bool(ctx.get("dangerous"))


def _calm(ctx: dict) -> bool:
    return not ctx.get("dangerous")


RULES: list[tuple[str, Callable[[dict], bool], Any]] = [
    # ---- Next 24 hours -------------------------------------------------
    ("next_24h", lambda c: c.get("has_alerts"),
     "An official NWS winter alert is active for your state. Read it above "
     "and follow the instructions in it - it overrides this plan."),
    ("next_24h", _dangerous,
     "Charge phones, power banks and flashlights now, while power is on."),
    ("next_24h", _dangerous,
     "Stock water (about 1 gallon per person per day for 3 days), "
     "non-perishable food, and any medicines you will need this week."),
    ("next_24h", lambda c: c.get("heavy_snow") and not c["household"].get("no_car"),
     "Fill the fuel tank and park off the street so snowplows can pass."),
    ("next_24h", _flag("no_car"),
     "You have no car: do your shopping and pharmacy run today, before "
     "buses and rides stop, and agree with a neighbor who could drive you "
     "if you must leave."),
    ("next_24h", _flag("medical_electric"),
     "Medical equipment needs power: fully charge its batteries today, "
     "check how long the backup lasts, and ask your utility about their "
     "medical-priority registry. If backup power is short, plan to move "
     "to a powered place BEFORE the storm, not during it."),
    ("next_24h", _flag("elderly"),
     "Check heating fuel, warm blankets and at least a week's medication "
     "for the elderly person in your home. Agree who will check on them "
     "each day."),
    ("next_24h", _flag("young_children"),
     "Plan for school or childcare closures: warm layers, hats and mittens "
     "for each child, plus food, formula/diapers if needed, and indoor "
     "activities for a power-outage day."),
    ("next_24h", _flag("pets"),
     "Bring pets indoors before the storm and stock pet food and water. "
     "Wipe paws after walks - road salt and antifreeze are poisonous."),
    ("next_24h", _flag("lives_alone"),
     "You live alone: tell a friend, family member or neighbor your plan "
     "and agree a check-in time each day, morning and evening."),
    ("next_24h", _flag("rural"),
     "Rural/remote: assume power and road clearing take longer. Fill fuel "
     "and water containers (a well pump needs electricity), and tell your "
     "nearest neighbor you may need help."),
    ("next_24h", _calm,
     "No dangerous winter weather is forecast in the next 7 days. Use the "
     "calm to check flashlights, batteries, blankets and your emergency kit."),

    # ---- Before the storm ----------------------------------------------
    ("before_storm", _dangerous,
     "Prepare one heat-free room: pick the smallest room, hang blankets "
     "over doors/windows, and gather blankets, warm clothes and a battery "
     "radio there. A smaller space stays warm much longer without heating."),
    ("before_storm", _flag("electric_heating"),
     "Your heating is electric-only, so a power cut means no heat: prepare "
     "the heat-free room above, dress in layers, and never heat with an "
     "oven or grill - carbon monoxide kills silently. Check your CO alarm."),
    ("before_storm", lambda c: c.get("extreme_cold"),
     "Extreme cold is coming: let faucets drip slightly and open cabinet "
     "doors under sinks so pipes do not freeze and burst."),
    ("before_storm", lambda c: c.get("ice_risk"),
     "Rain followed by freezing temperatures can ice roads, steps and "
     "power lines: spread salt/sand on steps now and expect outages."),
    ("before_storm", lambda c: c.get("high_wind"),
     "Strong wind gusts are forecast: bring in or tie down outdoor items "
     "and park away from trees and power lines."),
    ("before_storm", _dangerous,
     "Call or visit a neighbor who lives alone or is elderly and ask what "
     "they need before the weather arrives."),
    ("before_storm", _flag("elderly"),
     "Arrange snow clearing in advance - shoveling heavy snow is a common "
     "cause of heart attacks in older adults. Do not let them do it alone."),
    ("before_storm", _calm,
     "Keep a 3-day kit ready anyway: water, food, flashlight, batteries, "
     "medicines, warm blankets and a battery radio."),

    # ---- During ---------------------------------------------------------
    ("during", _dangerous,
     "Stay indoors and off the roads if you can. If you must go out, dress "
     "in layers, cover exposed skin, and tell someone where you are going."),
    ("during", lambda c: c.get("extreme_cold"),
     "Watch for frostbite (numb, pale skin) and hypothermia (shivering, "
     "confusion, slurred speech). Warm the person gradually and call 911 "
     "for hypothermia signs."),
    ("during", _dangerous,
     "If power goes out: keep fridge/freezer doors closed, use flashlights "
     "instead of candles, and run generators only outdoors, at least "
     "20 feet from windows - never in a garage."),
    ("during", _flag("medical_electric"),
     "If power fails and backup batteries run low, call your utility's "
     "emergency line and local non-emergency number early - do not wait "
     "until equipment stops. Call 911 if it becomes life-threatening."),
    ("during", _flag("pets"),
     "Keep pets inside during the storm; even cold-hardy animals can get "
     "frostbite, and pets can lose their way in blowing snow."),
    ("during", _flag("young_children"),
     "Keep children away from space heaters and candles, and check them "
     "often for cold hands, feet and faces when playing in snow."),
    ("during", _calm,
     "If conditions suddenly worsen, official NWS warnings override this "
     "calm outlook - check the alerts banner at the top of the page."),

    # ---- After ----------------------------------------------------------
    ("after", _dangerous,
     "Check on neighbors, especially anyone elderly or living alone, "
     "before you start clearing your own snow."),
    ("after", lambda c: c.get("heavy_snow"),
     "Shovel in short shifts, push snow instead of lifting, and stop if "
     "you feel chest pain or dizziness. Keep the furnace vent and fire "
     "hydrant clear of snow."),
    ("after", _dangerous,
     "Treat every downed power line as live: stay at least 35 feet away "
     "and report it to your utility. Throw out food that sat above 40 F "
     "(4 C) for more than 4 hours."),
    ("after", _flag("rural"),
     "Expect rural roads to be cleared last: do not drive until your road "
     "is plowed, and keep extra fuel and food until it is."),
    ("after", _calm,
     "Re-check this plan when the forecast changes - winter storms can "
     "form inside a week."),
]


def build_plan_groups(context: dict[str, Any]) -> list[dict[str, Any]]:
    """Apply the rules table and return the four phase groups in order."""
    context = {**context, "household": context.get("household") or {}}
    groups = []
    for phase_key, phase_title in PHASES:
        items = []
        for rule_phase, condition, advice in RULES:
            if rule_phase != phase_key:
                continue
            try:
                if condition(context):
                    items.append(advice(context) if callable(advice) else advice)
            except Exception:
                continue  # one bad rule must never break the whole plan
        groups.append({"key": phase_key, "title": phase_title, "items": items})
    return groups


def plan_level(context: dict[str, Any]) -> str:
    """One-word urgency for the plan header."""
    if context.get("has_alerts") and context.get("dangerous"):
        return "Act now"
    if context.get("dangerous"):
        hours = context.get("hours_until")
        if hours is not None and hours <= 24:
            return "Act now"
        return "Get ready"
    return "Prepare"
