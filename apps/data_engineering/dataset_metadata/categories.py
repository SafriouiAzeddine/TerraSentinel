"""Metadata and configuration for the six mandatory ClimaGuard USA environmental categories."""

# Hackstead Winterfest is a winter-emergency theme, so the winter categories
# come first everywhere this dict is iterated (default category, pills,
# filter dropdown). The other four stay available behind an "Other hazards"
# toggle in the UI.
WINTER_CATEGORY_SLUGS = ["snowfall", "storms"]
OTHER_CATEGORY_SLUGS = ["drought", "floods", "heatwaves", "precipitation"]

CATEGORIES = {
    "snowfall": {
        "slug": "snowfall",
        "name": "Heavy Snowfall",
        "color": "#0284c7",
        "accent": "#e0f2fe",
        "icon": "snowflake",
        "unit": "cm snowfall",
        "primary_metric_label": "Daily Snowfall (cm)",
        "description": "Intense winter snowfall accumulation, blizzards, and sub-freezing snowstorm conditions.",
        "data_sources": [
            "NOAA NCEI GHCN-Daily (51 US First-Order Weather Stations)",
            "NOAA NCEI Storm Events Database (Heavy Snow, Blizzard, Lake-Effect Snow)",
        ],
        "news_keywords": ["heavy snow", "blizzard", "winter storm", "snowfall"],
        "nws_events": ["Winter Storm Warning", "Blizzard Warning", "Winter Weather Advisory", "Lake Effect Snow Warning"],
    },
    "storms": {
        "slug": "storms",
        "name": "Storms",
        "color": "#7c3aed",
        "accent": "#ede9fe",
        "icon": "bolt",
        "unit": "knots / severity",
        "primary_metric_label": "Wind Gust / Storm Magnitude",
        "description": "Severe thunderstorms, tornadoes, damaging winds, hail, and tropical/winter storm systems.",
        "data_sources": [
            "NOAA NCEI Storm Events Database (Thunderstorm Wind, Tornado, Hail, High Wind, Hurricane)",
        ],
        "news_keywords": ["severe storm", "tornado", "thunderstorm", "hurricane", "high wind"],
        "nws_events": ["Tornado Warning", "Severe Thunderstorm Warning", "High Wind Warning", "Hurricane Warning"],
    },
    "drought": {
        "slug": "drought",
        "name": "Drought",
        "color": "#d97706",
        "accent": "#fef3c7",
        "icon": "sun-dust",
        "unit": "mm water deficit / ET0",
        "primary_metric_label": "Water Balance Deficit (mm)",
        "description": "Prolonged precipitation deficits, elevated evapotranspiration, and soil moisture depletion.",
        "data_sources": [
            "NOAA NCEI GHCN-Daily (51 US First-Order Weather Stations)",
            "NOAA NCEI Storm Events Database (Drought & Wildfire Events)",
        ],
        "news_keywords": ["drought", "water shortage", "dry conditions", "reservoir"],
        "nws_events": ["Drought", "Red Flag Warning", "Fire Weather Watch"],
    },
    "floods": {
        "slug": "floods",
        "name": "Floods",
        "color": "#2563eb",
        "accent": "#dbeafe",
        "icon": "water",
        "icon_name": "waves",
        "unit": "severity / damage index",
        "primary_metric_label": "Flood Severity Score",
        "description": "Flash floods, riverine flooding, coastal inundation, and hydrological overflow events.",
        "data_sources": [
            "NOAA NCEI Storm Events Database (Flash Flood, Flood, Coastal Flood, Lakeshore Flood)",
            "Open-Meteo Historical Weather API (Hydro-meteorological context)",
        ],
        "news_keywords": ["flood", "flash flood", "flooding", "river crest"],
        "nws_events": ["Flash Flood Warning", "Flood Warning", "Flood Watch", "Coastal Flood Warning"],
    },
    "heatwaves": {
        "slug": "heatwaves",
        "name": "Heatwaves",
        "color": "#dc2626",
        "accent": "#fee2e2",
        "icon": "thermometer",
        "unit": "°C max",
        "primary_metric_label": "Daily Max Temperature (°C)",
        "description": "Prolonged extreme heat, dangerous apparent temperatures, and urban heat stress.",
        "data_sources": [
            "NOAA NCEI GHCN-Daily (51 US First-Order Weather Stations)",
            "NOAA NCEI Storm Events Database (Excessive Heat & Heat Events)",
        ],
        "news_keywords": ["heatwave", "excessive heat", "extreme heat", "heat advisory"],
        "nws_events": ["Excessive Heat Warning", "Heat Advisory", "Excessive Heat Watch"],
    },
    "precipitation": {
        "slug": "precipitation",
        "name": "Extreme Precipitation",
        "color": "#0d9488",
        "accent": "#ccfbf1",
        "icon": "cloud-rain",
        "unit": "mm/day",
        "primary_metric_label": "Daily Precipitation (mm)",
        "description": "Extreme rainfall totals, atmospheric rivers, and high-intensity precipitation events.",
        "data_sources": [
            "NOAA NCEI GHCN-Daily (51 US First-Order Weather Stations)",
            "NOAA NCEI Storm Events Database (Heavy Rain Events)",
        ],
        "news_keywords": ["heavy rain", "extreme rainfall", "atmospheric river", "downpour"],
        "nws_events": ["Flash Flood Watch", "Flood Advisory", "Special Weather Statement"],
    },
}

CATEGORY_CHOICES = [(k, v["name"]) for k, v in CATEGORIES.items()]
CATEGORY_SLUGS = list(CATEGORIES.keys())
