"""
cities_db.py
============
High-Performance Local Geodetic Database for 3D Map Route Engine.
Contains accurate Lat/Lon coordinates and country metadata for major global hubs.
"""

from typing import Tuple, Optional, Dict

CITIES_COORDINATES: Dict[str, Tuple[float, float, str, str]] = {
    # (lat, lon, country_code, flag_emoji)
    # Europe
    "amsterdam": (52.3676, 4.9041, "NL", "🇳🇱"),
    "rotterdam": (51.9244, 4.4777, "NL", "🇳🇱"),
    "haarlem": (52.3874, 4.6462, "NL", "🇳🇱"),
    "utrecht": (52.0907, 5.1214, "NL", "🇳🇱"),
    "brugge": (51.2093, 3.2247, "BE", "🇧🇪"),
    "bruges": (51.2093, 3.2247, "BE", "🇧🇪"),
    "brussels": (50.8503, 4.3517, "BE", "🇧🇪"),
    "gent": (51.0543, 3.7174, "BE", "🇧🇪"),
    "paris": (48.8566, 2.3522, "FR", "🇫🇷"),
    "lyon": (45.7640, 4.8357, "FR", "🇫🇷"),
    "marseille": (43.2965, 5.3698, "FR", "🇫🇷"),
    "nice": (43.7102, 7.2620, "FR", "🇫🇷"),
    "barcelona": (41.3879, 2.1699, "ES", "🇪🇸"),
    "barselona": (41.3879, 2.1699, "ES", "🇪🇸"),
    "madrid": (40.4168, -3.7038, "ES", "🇪🇸"),
    "valencia": (39.4699, -0.3763, "ES", "🇪🇸"),
    "sevilla": (37.3891, -5.9845, "ES", "🇪🇸"),
    "rome": (41.9028, 12.4964, "IT", "🇮🇹"),
    "roma": (41.9028, 12.4964, "IT", "🇮🇹"),
    "milan": (45.4642, 9.1900, "IT", "🇮🇹"),
    "milano": (45.4642, 9.1900, "IT", "🇮🇹"),
    "venice": (45.4408, 12.3155, "IT", "🇮🇹"),
    "florence": (43.7696, 11.2558, "IT", "🇮🇹"),
    "vienna": (48.2082, 16.3738, "AT", "🇦🇹"),
    "viyana": (48.2082, 16.3738, "AT", "🇦🇹"),
    "salzburg": (47.8095, 13.0550, "AT", "🇦🇹"),
    "ljubljana": (46.0569, 14.5058, "SI", "🇸🇮"),
    "zagreb": (45.8150, 15.9819, "HR", "🇭🇷"),
    "london": (51.5074, -0.1278, "GB", "🇬🇧"),
    "londra": (51.5074, -0.1278, "GB", "🇬🇧"),
    "berlin": (52.5200, 13.4050, "DE", "🇩🇪"),
    "munich": (48.1351, 11.5820, "DE", "🇩🇪"),
    "frankfurt": (50.1109, 8.6821, "DE", "🇩🇪"),
    "zurich": (47.3769, 8.5417, "CH", "🇨🇭"),
    "geneva": (46.2044, 6.1432, "CH", "🇨🇭"),
    "istanbul": (41.0082, 28.9784, "TR", "🇹🇷"),
    "ankara": (39.9334, 32.8597, "TR", "🇹🇷"),
    "izmir": (38.4237, 27.1428, "TR", "🇹🇷"),
    "antalya": (36.8969, 30.7133, "TR", "🇹🇷"),
    "athens": (37.9838, 23.7275, "GR", "🇬🇷"),
    "atina": (37.9838, 23.7275, "GR", "🇬🇷"),

    # Americas
    "new york": (40.7128, -74.0060, "US", "🇺🇸"),
    "washington": (38.9072, -77.0369, "US", "🇺🇸"),
    "los angeles": (34.0522, -118.2437, "US", "🇺🇸"),
    "chicago": (41.8781, -87.6298, "US", "🇺🇸"),
    "miami": (25.7617, -80.1918, "US", "🇺🇸"),
    "san francisco": (37.7749, -122.4194, "US", "🇺🇸"),
    "toronto": (43.6532, -79.3832, "CA", "🇨🇦"),

    # Middle East & Asia
    "dubai": (25.2048, 55.2708, "AE", "🇦🇪"),
    "doha": (25.2854, 51.5310, "QA", "🇶🇦"),
    "riyadh": (24.7136, 46.6753, "SA", "🇸🇦"),
    "tokyo": (35.6762, 139.6503, "JP", "🇯🇵"),
    "seoul": (37.5665, 126.9780, "KR", "🇰🇷"),
    "singapore": (1.3521, 103.8198, "SG", "🇸🇬"),
    "bangkok": (13.7563, 100.5018, "TH", "🇹🇭"),
    "sydney": (-33.8688, 151.2093, "AU", "🇦🇺"),
}


def lookup_city(city_name: str) -> Optional[Tuple[float, float, str, str]]:
    """Looks up city coordinates (lat, lon, country_code, flag_emoji)."""
    clean_name = city_name.strip().lower()
    if clean_name in CITIES_COORDINATES:
        return CITIES_COORDINATES[clean_name]
    # Fuzzy substring check
    for k, v in CITIES_COORDINATES.items():
        if k in clean_name or clean_name in k:
            return v
    return None
