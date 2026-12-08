"""All 31 Karnataka districts with coordinates and local KVK guidance."""

from __future__ import annotations

KARNATAKA_DISTRICTS: dict[str, dict[str, float | str]] = {
    "Bagalkot": {"lat": 16.1850, "lon": 75.6961, "kvk": "ICAR-KVK Bagalkot (UHS Bagalkot)"},
    "Ballari": {"lat": 15.1394, "lon": 76.9214, "kvk": "ICAR-KVK Hagari, Ballari (UAS Raichur)"},
    "Belagavi": {"lat": 15.8497, "lon": 74.4977, "kvk": "ICAR-KVK Tukkanatti / Mattikopp, Belagavi"},
    "Bengaluru Rural": {"lat": 13.2846, "lon": 77.6078, "kvk": "ICAR-KVK Hadonahalli, Bengaluru Rural (UASB)"},
    "Bengaluru Urban": {"lat": 12.9716, "lon": 77.5946, "kvk": "ATIC / UAS Bangalore GKVK, Bengaluru"},
    "Bidar": {"lat": 17.9104, "lon": 77.5199, "kvk": "ICAR-KVK Bidar (UAS Raichur)"},
    "Chamarajanagar": {"lat": 11.9261, "lon": 76.9437, "kvk": "ICAR-KVK Haradanahalli, Chamarajanagar (UASB)"},
    "Chikkaballapur": {"lat": 13.4355, "lon": 77.7315, "kvk": "ICAR-KVK Chintamani, Chikkaballapur (UASB)"},
    "Chikkamagaluru": {"lat": 13.3161, "lon": 75.7720, "kvk": "ICAR-KVK Mudigere, Chikkamagaluru (KSNUAHS)"},
    "Chitradurga": {"lat": 14.2251, "lon": 76.3980, "kvk": "ICAR-KVK Babbur Farm, Hiriyur, Chitradurga"},
    "Dakshina Kannada": {"lat": 12.9141, "lon": 74.8560, "kvk": "ICAR-KVK Mangaluru, Dakshina Kannada"},
    "Davanagere": {"lat": 14.4644, "lon": 75.9218, "kvk": "ICAR-KVK Davanagere (Taralabalu)"},
    "Dharwad": {"lat": 15.4589, "lon": 75.0078, "kvk": "ICAR-KVK Saidapur Farm, Dharwad (UASD)"},
    "Gadag": {"lat": 15.4315, "lon": 75.6355, "kvk": "ICAR-KVK Hulkoti, Gadag"},
    "Hassan": {"lat": 13.0072, "lon": 76.0962, "kvk": "ICAR-KVK Kandali, Hassan (UASB)"},
    "Haveri": {"lat": 14.7951, "lon": 75.3991, "kvk": "ICAR-KVK Hanumanamatti, Haveri (UASD)"},
    "Kalaburagi": {"lat": 17.3297, "lon": 76.8343, "kvk": "ICAR-KVK Kalaburagi (UAS Raichur)"},
    "Kodagu": {"lat": 12.4244, "lon": 75.7382, "kvk": "ICAR-KVK Gonikoppal, Kodagu (IIHR)"},
    "Kolar": {"lat": 13.1362, "lon": 78.1291, "kvk": "ICAR-KVK Tamaka, Kolar (UHS Bagalkot)"},
    "Koppal": {"lat": 15.3547, "lon": 76.1548, "kvk": "ICAR-KVK Gangavati, Koppal (UAS Raichur)"},
    "Mandya": {"lat": 12.5218, "lon": 76.8951, "kvk": "ICAR-KVK V.C. Farm, Mandya (UASB)"},
    "Mysuru": {"lat": 12.2958, "lon": 76.6394, "kvk": "ICAR-KVK Suttur, Mysuru (JSS)"},
    "Raichur": {"lat": 16.2120, "lon": 77.3439, "kvk": "ICAR-KVK Raichur (UAS Raichur)"},
    "Ramanagara": {"lat": 12.7209, "lon": 77.2812, "kvk": "ICAR-KVK Chandurayanahalli, Ramanagara (UASB)"},
    "Shivamogga": {"lat": 13.9299, "lon": 75.5681, "kvk": "ICAR-KVK Navile, Shivamogga (KSNUAHS)"},
    "Tumakuru": {"lat": 13.3379, "lon": 77.1173, "kvk": "ICAR-KVK Hirehalli / Konehalli, Tumakuru"},
    "Udupi": {"lat": 13.3409, "lon": 74.7421, "kvk": "ICAR-KVK Brahmavar, Udupi (KSNUAHS)"},
    "Uttara Kannada": {"lat": 14.8000, "lon": 74.1300, "kvk": "ICAR-KVK Sirsi, Uttara Kannada (UASD)"},
    "Vijayanagara": {"lat": 15.2689, "lon": 76.3909, "kvk": "ICAR-KVK / ARS Siruguppa & Hagari (UAS Raichur)"},
    "Vijayapura": {"lat": 16.8302, "lon": 75.7100, "kvk": "ICAR-KVK Hitnalli Farm, Vijayapura (UASD)"},
    "Yadgir": {"lat": 16.7702, "lon": 77.1376, "kvk": "ICAR-KVK Kawadimatti, Yadgir (UAS Raichur)"},
}

DISTRICT_NAMES: list[str] = sorted(KARNATAKA_DISTRICTS.keys())


def get_district_coords(district: str) -> dict[str, float | str] | None:
    """Case-insensitive lookup for a Karnataka district."""
    target = district.strip().lower()
    for name, info in KARNATAKA_DISTRICTS.items():
        if name.lower() == target:
            return {"name": name, **info}
    return None
