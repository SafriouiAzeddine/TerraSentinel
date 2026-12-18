"""Canonical US State metadata: FIPS codes, abbreviations, names, centroids, and major cities."""

US_STATES = [
    {"fips": "01", "abbr": "AL", "name": "Alabama", "lat": 32.806671, "lon": -86.791130, "city": "Birmingham"},
    {"fips": "02", "abbr": "AK", "name": "Alaska", "lat": 61.370716, "lon": -152.404419, "city": "Anchorage"},
    {"fips": "04", "abbr": "AZ", "name": "Arizona", "lat": 33.729759, "lon": -111.431221, "city": "Phoenix"},
    {"fips": "05", "abbr": "AR", "name": "Arkansas", "lat": 34.969704, "lon": -92.373123, "city": "Little Rock"},
    {"fips": "06", "abbr": "CA", "name": "California", "lat": 36.116203, "lon": -119.681564, "city": "Los Angeles"},
    {"fips": "08", "abbr": "CO", "name": "Colorado", "lat": 39.059811, "lon": -105.311104, "city": "Denver"},
    {"fips": "09", "abbr": "CT", "name": "Connecticut", "lat": 41.597782, "lon": -72.755371, "city": "Hartford"},
    {"fips": "10", "abbr": "DE", "name": "Delaware", "lat": 39.318523, "lon": -75.507141, "city": "Wilmington"},
    {"fips": "11", "abbr": "DC", "name": "District of Columbia", "lat": 38.897438, "lon": -77.026817, "city": "Washington"},
    {"fips": "12", "abbr": "FL", "name": "Florida", "lat": 27.766279, "lon": -81.686783, "city": "Miami"},
    {"fips": "13", "abbr": "GA", "name": "Georgia", "lat": 33.040619, "lon": -83.643074, "city": "Atlanta"},
    {"fips": "15", "abbr": "HI", "name": "Hawaii", "lat": 21.094318, "lon": -157.498337, "city": "Honolulu"},
    {"fips": "16", "abbr": "ID", "name": "Idaho", "lat": 44.240459, "lon": -114.478828, "city": "Boise"},
    {"fips": "17", "abbr": "IL", "name": "Illinois", "lat": 40.349457, "lon": -88.986137, "city": "Chicago"},
    {"fips": "18", "abbr": "IN", "name": "Indiana", "lat": 39.849426, "lon": -86.258278, "city": "Indianapolis"},
    {"fips": "19", "abbr": "IA", "name": "Iowa", "lat": 42.011539, "lon": -93.210526, "city": "Des Moines"},
    {"fips": "20", "abbr": "KS", "name": "Kansas", "lat": 38.526600, "lon": -96.726486, "city": "Wichita"},
    {"fips": "21", "abbr": "KY", "name": "Kentucky", "lat": 37.668140, "lon": -84.670067, "city": "Louisville"},
    {"fips": "22", "abbr": "LA", "name": "Louisiana", "lat": 31.169546, "lon": -91.867805, "city": "New Orleans"},
    {"fips": "23", "abbr": "ME", "name": "Maine", "lat": 44.693947, "lon": -69.381927, "city": "Portland"},
    {"fips": "24", "abbr": "MD", "name": "Maryland", "lat": 39.063946, "lon": -76.802101, "city": "Baltimore"},
    {"fips": "25", "abbr": "MA", "name": "Massachusetts", "lat": 42.230171, "lon": -71.530106, "city": "Boston"},
    {"fips": "26", "abbr": "MI", "name": "Michigan", "lat": 43.326618, "lon": -84.536095, "city": "Detroit"},
    {"fips": "27", "abbr": "MN", "name": "Minnesota", "lat": 45.694454, "lon": -93.900192, "city": "Minneapolis"},
    {"fips": "28", "abbr": "MS", "name": "Mississippi", "lat": 32.741646, "lon": -89.678696, "city": "Jackson"},
    {"fips": "29", "abbr": "MO", "name": "Missouri", "lat": 38.456085, "lon": -92.288368, "city": "Kansas City"},
    {"fips": "30", "abbr": "MT", "name": "Montana", "lat": 46.921925, "lon": -110.454353, "city": "Billings"},
    {"fips": "31", "abbr": "NE", "name": "Nebraska", "lat": 41.125370, "lon": -98.268082, "city": "Omaha"},
    {"fips": "32", "abbr": "NV", "name": "Nevada", "lat": 38.313515, "lon": -117.055374, "city": "Las Vegas"},
    {"fips": "33", "abbr": "NH", "name": "New Hampshire", "lat": 43.452492, "lon": -71.563896, "city": "Manchester"},
    {"fips": "34", "abbr": "NJ", "name": "New Jersey", "lat": 40.298904, "lon": -74.521011, "city": "Newark"},
    {"fips": "35", "abbr": "NM", "name": "New Mexico", "lat": 34.840515, "lon": -106.248482, "city": "Albuquerque"},
    {"fips": "36", "abbr": "NY", "name": "New York", "lat": 42.165726, "lon": -74.948051, "city": "New York"},
    {"fips": "37", "abbr": "NC", "name": "North Carolina", "lat": 35.630066, "lon": -79.806419, "city": "Charlotte"},
    {"fips": "38", "abbr": "ND", "name": "North Dakota", "lat": 47.528912, "lon": -99.784012, "city": "Fargo"},
    {"fips": "39", "abbr": "OH", "name": "Ohio", "lat": 40.388783, "lon": -82.764915, "city": "Columbus"},
    {"fips": "40", "abbr": "OK", "name": "Oklahoma", "lat": 35.565342, "lon": -96.928917, "city": "Oklahoma City"},
    {"fips": "41", "abbr": "OR", "name": "Oregon", "lat": 44.572021, "lon": -122.070938, "city": "Portland"},
    {"fips": "42", "abbr": "PA", "name": "Pennsylvania", "lat": 40.590752, "lon": -77.209755, "city": "Philadelphia"},
    {"fips": "44", "abbr": "RI", "name": "Rhode Island", "lat": 41.680893, "lon": -71.511780, "city": "Providence"},
    {"fips": "45", "abbr": "SC", "name": "South Carolina", "lat": 33.856892, "lon": -80.945007, "city": "Charleston"},
    {"fips": "46", "abbr": "SD", "name": "South Dakota", "lat": 44.299782, "lon": -99.438828, "city": "Sioux Falls"},
    {"fips": "47", "abbr": "TN", "name": "Tennessee", "lat": 35.747845, "lon": -86.692345, "city": "Nashville"},
    {"fips": "48", "abbr": "TX", "name": "Texas", "lat": 31.054487, "lon": -97.563461, "city": "Houston"},
    {"fips": "49", "abbr": "UT", "name": "Utah", "lat": 40.150032, "lon": -111.862434, "city": "Salt Lake City"},
    {"fips": "50", "abbr": "VT", "name": "Vermont", "lat": 44.045876, "lon": -72.710686, "city": "Burlington"},
    {"fips": "51", "abbr": "VA", "name": "Virginia", "lat": 37.769337, "lon": -78.169968, "city": "Richmond"},
    {"fips": "53", "abbr": "WA", "name": "Washington", "lat": 47.400902, "lon": -121.490494, "city": "Seattle"},
    {"fips": "54", "abbr": "WV", "name": "West Virginia", "lat": 38.491226, "lon": -80.954453, "city": "Charleston"},
    {"fips": "55", "abbr": "WI", "name": "Wisconsin", "lat": 44.268543, "lon": -89.616508, "city": "Milwaukee"},
    {"fips": "56", "abbr": "WY", "name": "Wyoming", "lat": 42.755966, "lon": -107.302490, "city": "Cheyenne"},
]

STATE_BY_NAME = {s["name"].upper(): s for s in US_STATES}
STATE_BY_ABBR = {s["abbr"].upper(): s for s in US_STATES}
STATE_BY_FIPS = {s["fips"]: s for s in US_STATES}


def normalize_state_name(raw_state: str | None) -> dict | None:
    """Resolve a raw state name, abbreviation, or FIPS code to canonical state dict."""
    if not raw_state:
        return None
    cleaned = str(raw_state).strip().upper()
    if cleaned in STATE_BY_NAME:
        return STATE_BY_NAME[cleaned]
    if cleaned in STATE_BY_ABBR:
        return STATE_BY_ABBR[cleaned]
    if cleaned.zfill(2) in STATE_BY_FIPS:
        return STATE_BY_FIPS[cleaned.zfill(2)]
    return None
