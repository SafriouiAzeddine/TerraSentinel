"""Hazard-aware preparedness rules, kept as a small testable rules table."""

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

HAZARD_LABELS = {
    "winter": "Winter storm / heavy snow",
    "storm": "Severe storm and wind",
    "flood": "Flood and heavy rain",
    "heat": "Heatwave",
    "drought": "Drought and water shortage",
    "earthquake": "Earthquake",
}

PHASES = {
    "winter": [
        ("next_24h", "Next 24 hours", "Prepare now"),
        ("before", "Before the storm", "Before conditions worsen"),
        ("during", "During the storm", "While hazards are active"),
        ("after", "After the storm", "When it is safe"),
    ],
    "storm": [
        ("next_24h", "Next 24 hours", "Prepare now"),
        ("before", "Before the storm", "Before winds arrive"),
        ("during", "During the storm", "While warnings are active"),
        ("after", "After the storm", "When it is safe"),
    ],
    "flood": [
        ("next_24h", "Next 24 hours", "Prepare now"),
        ("before", "Before flooding", "Before water rises"),
        ("during", "During flooding", "While flooding is active"),
        ("after", "After flooding", "When authorities say it is safe"),
    ],
    "heat": [
        ("next_24h", "Next 24 hours", "Prepare now"),
        ("before", "Before extreme heat", "Before temperatures peak"),
        ("during", "During extreme heat", "During the hottest hours"),
        ("after", "After extreme heat", "As temperatures ease"),
    ],
    "drought": [
        ("next_24h", "Next 24 hours", "Review your water needs"),
        ("before", "Before water restrictions", "Prepare for a slow-moving risk"),
        ("during", "During water shortage", "While supplies are limited"),
        ("after", "After conditions improve", "When restrictions change"),
    ],
    "earthquake": [
        ("before", "Before an earthquake", "Prepare your space"),
        ("during", "During an earthquake", "Drop, cover, and hold on"),
        ("after", "After an earthquake", "Check safety before moving"),
    ],
}

Rule = tuple[str, Callable[[dict[str, Any]], bool], str, str, bool]


def _flag(name: str) -> Callable[[dict[str, Any]], bool]:
    return lambda ctx: bool(ctx.get("household", {}).get(name))


def _ctx(name: str) -> Callable[[dict[str, Any]], bool]:
    return lambda ctx: bool(ctx.get(name))


def _not_ctx(name: str) -> Callable[[dict[str, Any]], bool]:
    return lambda ctx: not ctx.get(name)


def _always(_ctx: dict[str, Any]) -> bool:
    return True


# Each entry is (phase, condition, action, why, priority). Keep the advice
# hazard-specific and the item shape uniform for every frontend phase.
RULES: dict[str, list[Rule]] = {
    "winter": [
        ("next_24h", _ctx("has_alerts"), "Read the active NWS alert",
         "Official instructions take precedence over this general plan.", True),
        ("next_24h", _ctx("dangerous"), "Charge phones, power banks, and lights",
         "A storm can interrupt power and communications.", True),
        ("next_24h", _ctx("dangerous"), "Store drinking water and essential medicines",
         "Keep several days of supplies available if roads close.", True),
        ("next_24h", _flag("no_car"), "Arrange rides and errands before snow arrives",
         "Transit and ride options may be disrupted.", False),
        ("next_24h", _flag("medical_electric"), "Charge medical-device batteries and confirm backup",
         "Contact your utility about its medical-priority registry.", True),
        ("next_24h", _flag("elderly"), "Set a daily check-in for the older household member",
         "Cold and power outages can create added health risks.", True),
        ("next_24h", _flag("young_children"), "Prepare warm layers and child-care supplies",
         "Closures may keep children at home for a full day.", False),
        ("next_24h", _flag("pets"), "Bring pets inside and stock food and water",
         "Cold, road salt, and antifreeze can harm animals.", False),
        ("next_24h", _flag("lives_alone"), "Agree on a morning and evening check-in",
         "A trusted contact can notice quickly if you need help.", True),
        ("next_24h", _flag("rural"), "Store extra fuel, water, and food",
         "Remote roads and well pumps may be affected longer.", True),
        ("next_24h", _not_ctx("dangerous"), "Check your winter kit while weather is calm",
         "A working flashlight, batteries, and blankets are useful year-round.", False),
        ("before", _ctx("dangerous"), "Prepare a warm room and battery radio",
         "A smaller room is easier to keep comfortable during an outage.", False),
        ("before", _flag("electric_heating"), "Plan for heat loss if electricity fails",
         "Never heat a home with an oven, grill, or indoor generator.", True),
        ("before", _ctx("high_wind"), "Secure outdoor objects and park away from trees",
         "Strong gusts can turn loose objects into hazards.", True),
        ("before", _ctx("extreme_cold"), "Protect exposed pipes from freezing",
         "Cold temperatures can freeze and burst water pipes.", False),
        ("before", _ctx("ice_risk"), "Treat steps and walkways before they freeze",
         "Rain followed by freezing temperatures can create black ice.", False),
        ("before", _always, "Check on a neighbor who may need extra help",
         "Early check-ins are safer than traveling during the storm.", False),
        ("during", _ctx("dangerous"), "Stay off roads unless travel is essential",
         "Snow, ice, and wind reduce visibility and traction.", True),
        ("during", _ctx("extreme_cold"), "Watch for frostbite and hypothermia symptoms",
         "Call 911 for confusion, slurred speech, or severe cold exposure.", True),
        ("during", _ctx("dangerous"), "Use flashlights and keep generators outdoors",
         "Generators must remain at least 20 feet from windows to prevent CO poisoning.", True),
        ("during", _flag("medical_electric"), "Move to backup power before batteries run low",
         "Call your utility early; call 911 if the situation becomes life-threatening.", True),
        ("during", _flag("pets"), "Keep pets indoors and away from treated roads",
         "Cold and de-icing products can injure animals.", False),
        ("during", _not_ctx("dangerous"), "Follow official alerts if conditions change",
         "Forecasts can change; official warnings override a calm outlook.", False),
        ("after", _ctx("dangerous"), "Check on neighbors before clearing snow",
         "Older adults and people living alone may need help first.", False),
        ("after", _ctx("heavy_snow"), "Clear snow in short, easy shifts",
         "Stop for chest pain or dizziness; keep vents and hydrants clear.", True),
        ("after", _ctx("dangerous"), "Stay at least 35 feet from downed power lines",
         "Assume every line is live and report it to the utility.", True),
        ("after", _flag("rural"), "Wait for local road clearance before driving",
         "Remote roads may take longer to reopen.", False),
        ("after", _always, "Review the plan when the next forecast arrives",
         "Conditions and official guidance can change.", False),
    ],
    "storm": [
        ("next_24h", _always, "Review your local forecast and save emergency contacts",
         "Warnings can be issued quickly as storms develop.", False),
        ("next_24h", _ctx("has_alerts"), "Read the active NWS storm alert",
         "Follow local warning instructions and evacuation orders.", True),
        ("next_24h", _ctx("dangerous"), "Charge phones and backup batteries",
         "Wind damage can cause sudden power and network outages.", True),
        ("next_24h", _flag("medical_electric"), "Charge medical equipment and plan a powered backup location",
         "Do not wait for batteries to run low before asking for help.", True),
        ("next_24h", _flag("no_car"), "Arrange transportation before warnings are issued",
         "Rides may be unavailable once dangerous winds begin.", True),
        ("next_24h", _flag("lives_alone"), "Set up a check-in with someone you trust",
         "Agree how they will reach you if communications fail.", False),
        ("before", _always, "Keep a flashlight, shoes, and a charged phone nearby",
         "These help if power fails or you need to shelter quickly.", False),
        ("before", _ctx("dangerous"), "Choose a small interior shelter room",
         "Stay away from windows; use a basement or lowest interior room for tornado warnings.", True),
        ("before", _ctx("high_wind"), "Secure outdoor furniture, bins, and loose objects",
         "Objects can become dangerous projectiles in high winds.", True),
        ("before", _flag("pets"), "Bring pets indoors and prepare a carrier",
         "A carrier makes quick sheltering or evacuation safer.", False),
        ("before", _flag("rural"), "Check road access and keep extra supplies",
         "Trees and power lines can block remote routes.", False),
        ("during", _ctx("dangerous"), "Shelter in the lowest interior room",
         "Stay away from windows until local officials say the threat has passed.", True),
        ("during", _ctx("has_alerts"), "Follow NWS warnings and evacuation instructions",
         "Warnings are location-specific and may change quickly.", True),
        ("during", _not_ctx("dangerous"), "Stay alert for sudden changes and follow official warnings",
         "Storm conditions can intensify between forecast updates.", False),
        ("during", _flag("medical_electric"), "Use backup power only as instructed",
         "Keep generators outdoors, at least 20 feet from windows.", True),
        ("after", _ctx("dangerous"), "Avoid downed lines, debris, and damaged buildings",
         "Report hazards to local authorities or your utility.", True),
        ("after", _flag("young_children"), "Keep children away from storm debris",
         "Hidden nails, broken glass, and unstable trees can injure.", False),
        ("after", _always, "Check on neighbors and follow local recovery updates",
         "Road closures and utility repairs may continue after the storm.", False),
    ],
    "flood": [
        ("next_24h", _always, "Know your area's flood risk and keep alerts enabled",
         "Flooding can occur away from rivers and outside mapped flood zones.", False),
        ("next_24h", _ctx("has_alerts"), "Read the active flood alert",
         "Note the affected roads, timing, and any evacuation instructions.", True),
        ("next_24h", _ctx("dangerous"), "Move essential medicines and documents higher",
         "Floodwater can rise quickly and damage ground-floor belongings.", True),
        ("next_24h", _flag("no_car"), "Identify a nearby safe place and ride option",
         "Leave early if local officials advise evacuation.", True),
        ("next_24h", _flag("pets"), "Prepare carriers and pet supplies for evacuation",
         "Do not leave pets behind if you evacuate.", False),
        ("before", _always, "Identify a safe route that avoids low-water crossings",
         "Roads can flood before the surrounding area looks dangerous.", True),
        ("before", _ctx("dangerous"), "Plan an evacuation route on high ground",
         "Never plan to cross a flooded road or bridge.", True),
        ("before", _flag("rural"), "Check whether low roads or bridges may be cut off",
         "Rural routes can become impassable before help arrives.", True),
        ("before", _flag("medical_electric"), "Pack medical equipment and backup power",
         "Keep essential devices ready to leave with you.", True),
        ("before", _always, "Place important items and chargers above expected water levels",
         "A few inches of moving water can create serious damage.", False),
        ("during", _ctx("dangerous"), "Move to higher ground when directed",
         "Turn around; do not walk, swim, or drive through floodwater.", True),
        ("during", _ctx("has_alerts"), "Follow evacuation orders immediately",
         "Do not wait for water to reach your home.", True),
        ("during", _not_ctx("dangerous"), "Do not enter floodwater if conditions change",
         "Moving water can sweep away people and vehicles.", True),
        ("during", _flag("young_children"), "Keep children away from floodwater",
         "Floodwater may contain sewage, chemicals, and hidden hazards.", True),
        ("after", _ctx("dangerous"), "Return only when authorities say it is safe",
         "Flooded buildings can have structural, electrical, and contamination hazards.", True),
        ("after", _flag("pets"), "Keep pets away from standing water and debris",
         "Contaminated water and displaced wildlife can cause illness or injury.", False),
        ("after", _always, "Photograph damage and contact local recovery services",
         "Document damage only after the area is safe to enter.", False),
    ],
    "heat": [
        ("next_24h", _always, "Check the heat forecast and locate a cool place",
         "Planning ahead helps you avoid the hottest hours.", False),
        ("next_24h", _ctx("has_alerts"), "Read the active NWS heat alert",
         "Check the hottest hours and local cooling-center information.", True),
        ("next_24h", _flag("elderly"), "Schedule check-ins and a cool place for older adults",
         "Older people are at increased risk of heat-related illness.", True),
        ("next_24h", _flag("lives_alone"), "Ask someone to check on you during peak heat",
         "Heat illness can impair judgment before help is requested.", True),
        ("next_24h", _flag("no_car"), "Plan transit or a ride to a cooling center",
         "Arrange transport before the hottest part of the day.", False),
        ("before", _always, "Prepare drinking water and a way to cool your home",
         "Heat can persist overnight and increase indoor temperatures.", False),
        ("before", _ctx("dangerous"), "Prepare fans, a cool room, and drinking water",
         "Air conditioning or a public cooling center is safer in extreme heat.", True),
        ("before", _flag("medical_electric"), "Check backup power and temperature-sensitive medicines",
         "Ask your care provider how to store medicines during an outage.", True),
        ("before", _flag("pets"), "Provide shade and fresh water for pets",
         "Never leave an animal in a parked vehicle.", False),
        ("during", _ctx("dangerous"), "Use a cool place and avoid strenuous outdoor activity",
         "Heat index can feel hotter than air temperature; rest and hydrate.", True),
        ("during", _not_ctx("dangerous"), "Take breaks and drink water during outdoor activity",
         "Conditions can feel hotter in sun and high humidity.", False),
        ("during", _flag("elderly"), "Check in often and seek cooling if the home is hot",
         "Confusion, fainting, or very high body temperature needs urgent care.", True),
        ("during", _flag("young_children"), "Never leave children in a parked vehicle",
         "Vehicle temperatures can become deadly in minutes.", True),
        ("after", _ctx("dangerous"), "Continue check-ins until indoor temperatures are safe",
         "Heat illness can persist after the hottest hours pass.", False),
        ("after", _always, "Review local heat guidance and refill water supplies",
         "Heat events can last several days.", False),
    ],
    "drought": [
        ("next_24h", _always, "Estimate household water needs for the next week",
         "Drought is a slow-moving risk; use official local restrictions as they change.", False),
        ("next_24h", _flag("medical_electric"), "Keep essential medical water and power supplies accessible",
         "Some health equipment and treatment needs dependable water and electricity.", True),
        ("before", _ctx("dangerous"), "Store at least 1 gallon of drinking water per person per day, when feasible",
         "Use safe, approved containers and follow local emergency guidance.", True),
        ("before", _flag("pets"), "Set aside drinking water for pets",
         "Animals need reliable clean water during restrictions.", False),
        ("before", _flag("rural"), "Check well levels and identify an alternate water source",
         "Private wells can be affected by falling groundwater levels.", True),
        ("before", _flag("no_car"), "Find out how to access community water distribution",
         "Plan transportation before supplies become limited.", False),
        ("during", _ctx("dangerous"), "Follow local water-use restrictions",
         "Prioritize drinking, hygiene, and other uses specified by officials.", True),
        ("during", _flag("elderly"), "Check that older adults have safe drinking water",
         "Dehydration can develop quickly, especially during hot weather.", True),
        ("during", _flag("young_children"), "Keep drinking water available for children",
         "Use safe water for drinking and food preparation.", False),
        ("after", _always, "Keep conserving until local officials lift restrictions",
         "Water supplies may recover slowly after rainfall returns.", False),
        ("after", _flag("rural"), "Have private well water tested if advised",
         "Changes in groundwater can affect water quality.", False),
    ],
    "earthquake": [
        ("before", _always, "Secure heavy furniture and water heaters",
         "Anchoring reduces the chance of objects falling during shaking.", True),
        ("before", _always, "Keep a go-bag, shoes, flashlight, and water accessible",
         "You may need supplies if power, roads, or services are disrupted.", False),
        ("before", _flag("medical_electric"), "Prepare device backup power and a paper care plan",
         "Keep essential equipment and medication needs ready to carry.", True),
        ("before", _flag("pets"), "Add pet food, water, and a carrier to your go-bag",
         "Pets may need to leave with you after damage.", False),
        ("during", _always, "Drop, cover, and hold on",
         "Get low, protect your head and neck, and stay away from windows.", True),
        ("during", _flag("young_children"), "Help children cover their head and neck",
         "Stay under sturdy furniture until shaking stops.", True),
        ("during", _flag("lives_alone"), "Keep your phone and shoes within reach",
         "They help you contact support and avoid broken glass afterward.", False),
        ("after", _always, "Check for injuries and leave damaged buildings carefully",
         "Expect aftershocks; call 911 for life-threatening emergencies.", True),
        ("after", _flag("medical_electric"), "Check medical equipment and backup power",
         "Move to a safe powered location if essential equipment is affected.", True),
        ("after", _flag("rural"), "Check local road and utility status before traveling",
         "Remote routes and services may be disrupted.", False),
    ],
}


def wind_chill_c(temp_c: float, wind_kmh: float) -> float:
    """NWS wind chill in Celsius, using the official Fahrenheit/mph formula."""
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
    if wind_chill <= -48:
        return "frostbite possible in about 5 minutes on exposed skin"
    if wind_chill <= -40:
        return "frostbite possible in about 10 minutes on exposed skin"
    if wind_chill <= -28:
        return "frostbite possible in about 30 minutes on exposed skin"
    if wind_chill <= -18:
        return "frostbite possible with prolonged exposure; cover exposed skin"
    return "low frostbite risk, but dress in warm layers"


def build_plan_groups(
    context: dict[str, Any], hazard: str = "winter"
) -> list[dict[str, Any]]:
    """Apply one hazard's rule set and return uniform, ordered phase groups."""
    if hazard not in RULES:
        raise ValueError(f"Unknown hazard: {hazard}")
    context = {**context, "household": context.get("household") or {}}
    groups = []
    for phase_key, phase_title, time_hint in PHASES[hazard]:
        items = []
        for index, (rule_phase, condition, action, why, priority) in enumerate(RULES[hazard]):
            if rule_phase == phase_key and condition(context):
                items.append({
                    "id": f"{hazard}-{phase_key}-{index}",
                    "action": action,
                    "why": why,
                    "priority": priority,
                })
        items.sort(key=lambda item: not item["priority"])
        groups.append({
            "key": phase_key,
            "title": phase_title,
            "time_hint": time_hint,
            "items": items,
        })
    return groups


def plan_level(context: dict[str, Any]) -> str:
    """Return one of the shared risk-level labels."""
    if context.get("critical"):
        return "Critical"
    if context.get("dangerous"):
        return "High"
    if context.get("watch") or context.get("has_alerts"):
        return "Moderate"
    return "Low"
