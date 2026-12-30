"""Türkiye il ve ilçe bazlı çevrimdışı koordinat çözümleme yardımcıları.

İhbar kayıtlarındaki `location` metnini (ör. "Bartın / Merkez", "İzmir / Bayraklı",
"Bartın / Amasra", "Ankara - Çankaya") Türkiye'nin 81 ili ve bilinen ilçeleriyle
eşleştirerek WGS84 (enlem, boylam) koordinatına dönüştürür.
"""

from __future__ import annotations

from collections.abc import Mapping
import hashlib
import math
import re
from typing import Any

TURKEY_CENTER: tuple[float, float] = (39.0, 35.2433)

_TURKISH_ASCII_MAP = str.maketrans(
    {
        "İ": "i",
        "I": "i",
        "ı": "i",
        "Ş": "s",
        "ş": "s",
        "Ğ": "g",
        "ğ": "g",
        "Ü": "u",
        "ü": "u",
        "Ö": "o",
        "ö": "o",
        "Ç": "c",
        "ç": "c",
        "Â": "a",
        "â": "a",
        "Î": "i",
        "î": "i",
        "Û": "u",
        "û": "u",
    }
)

# Türkiye'nin 81 ili için il merkezi koordinatları (enlem, boylam)
TURKEY_PROVINCE_COORDS: dict[str, tuple[float, float]] = {
    "adana": (37.0000, 35.3213),
    "adiyaman": (37.7648, 38.2786),
    "afyonkarahisar": (38.7507, 30.5567),
    "afyon": (38.7507, 30.5567),
    "agri": (39.7191, 43.0503),
    "aksaray": (38.3687, 34.0370),
    "amasya": (40.6499, 35.8353),
    "ankara": (39.9334, 32.8597),
    "antalya": (36.8969, 30.7133),
    "ardahan": (41.1105, 42.7022),
    "artvin": (41.1828, 41.8183),
    "aydin": (37.8560, 27.8416),
    "balikesir": (39.6484, 27.8826),
    "bartin": (41.6344, 32.3375),
    "batman": (37.8812, 41.1351),
    "bayburt": (40.2552, 40.2249),
    "bilecik": (40.1451, 29.9799),
    "bingol": (38.8855, 40.4966),
    "bitlis": (38.4006, 42.1095),
    "bolu": (40.7350, 31.6061),
    "burdur": (37.7203, 30.2908),
    "bursa": (40.1885, 29.0610),
    "canakkale": (40.1553, 26.4142),
    "cankiri": (40.6013, 33.6134),
    "corum": (40.5506, 34.9556),
    "denizli": (37.7765, 29.0864),
    "diyarbakir": (37.9144, 40.2306),
    "duzce": (40.8438, 31.1565),
    "edirne": (41.6771, 26.5557),
    "elazig": (38.6810, 39.2264),
    "erzincan": (39.7500, 39.5000),
    "erzurum": (39.9043, 41.2679),
    "eskisehir": (39.7767, 30.5206),
    "gaziantep": (37.0662, 37.3833),
    "giresun": (40.9128, 38.3895),
    "gumushane": (40.4603, 39.4814),
    "hakkari": (37.5833, 43.7333),
    "hatay": (36.2023, 36.1613),
    "igdir": (39.9167, 44.0333),
    "isparta": (37.7648, 30.5566),
    "istanbul": (41.0082, 28.9784),
    "izmir": (38.4237, 27.1428),
    "kahramanmaras": (37.5858, 36.9371),
    "karabuk": (41.2061, 32.6204),
    "karaman": (37.1759, 33.2287),
    "kars": (40.6013, 43.0975),
    "kastamonu": (41.3887, 33.7827),
    "kayseri": (38.7312, 35.4787),
    "kilis": (36.7184, 37.1212),
    "kirikkale": (39.8468, 33.5153),
    "kirklareli": (41.7333, 27.2167),
    "kirsehir": (39.1425, 34.1709),
    "kocaeli": (40.8533, 29.8815),
    "konya": (37.8746, 32.4932),
    "kutahya": (39.4167, 29.9833),
    "malatya": (38.3552, 38.3095),
    "manisa": (38.6191, 27.4289),
    "mardin": (37.3212, 40.7245),
    "mersin": (36.8121, 34.6415),
    "mugla": (37.2153, 28.3636),
    "mus": (38.7432, 41.5064),
    "nevsehir": (38.6244, 34.7239),
    "nigde": (37.9667, 34.6833),
    "ordu": (40.9839, 37.8764),
    "osmaniye": (37.0742, 36.2478),
    "rize": (41.0201, 40.5234),
    "sakarya": (40.7569, 30.3781),
    "samsun": (41.2867, 36.3300),
    "sanliurfa": (37.1591, 38.7969),
    "siirt": (37.9333, 41.9500),
    "sinop": (42.0231, 35.1531),
    "sirnak": (37.5164, 42.4611),
    "sivas": (39.7477, 37.0179),
    "tekirdag": (40.9833, 27.5167),
    "tokat": (40.3167, 36.5500),
    "trabzon": (41.0015, 39.7178),
    "tunceli": (39.1079, 39.5401),
    "usak": (38.6823, 29.4082),
    "van": (38.4891, 43.4089),
    "yalova": (40.6500, 29.2667),
    "yozgat": (39.8181, 34.8147),
    "zonguldak": (41.4564, 31.7987),
}

# İl + ilçe bazlı bilinen ilçe koordinatları
KNOWN_PROVINCE_DISTRICT_COORDS: dict[tuple[str, str], tuple[float, float]] = {
    # Bartın
    ("bartin", "merkez"): (41.6344, 32.3375),
    ("bartin", "amasra"): (41.7463, 32.3863),
    ("bartin", "kurucasile"): (41.8431, 32.7128),
    ("bartin", "ulus"): (41.5825, 32.6378),
    ("bartin", "kozcagiz"): (41.4847, 32.3406),
    # İzmir
    ("izmir", "bayrakli"): (38.4622, 27.1667),
    ("izmir", "bornova"): (38.4697, 27.2137),
    ("izmir", "konak"): (38.4189, 27.1287),
    ("izmir", "karsiyaka"): (38.4602, 27.1102),
    ("izmir", "menemen"): (38.6061, 27.0694),
    ("izmir", "menderes"): (38.2544, 27.1319),
    ("izmir", "urla"): (38.3229, 26.7647),
    ("izmir", "buca"): (38.3887, 27.1753),
    ("izmir", "kemalpasa"): (38.4264, 27.4173),
    ("izmir", "cigli"): (38.4961, 27.0589),
    ("izmir", "gaziemir"): (38.3208, 27.1325),
    ("izmir", "balcova"): (38.3911, 27.0499),
    ("izmir", "narlidere"): (38.3976, 27.0017),
    ("izmir", "torbali"): (38.1563, 27.3622),
    ("izmir", "cesme"): (38.3228, 26.3064),
    ("izmir", "seferihisar"): (38.1969, 26.8386),
    ("izmir", "aliaga"): (38.7996, 26.9707),
    ("izmir", "bergama"): (39.1214, 27.1797),
    # İstanbul
    ("istanbul", "kadikoy"): (40.9927, 29.0277),
    ("istanbul", "besiktas"): (41.0422, 29.0067),
    ("istanbul", "uskudar"): (41.0234, 29.0152),
    ("istanbul", "fatih"): (41.0186, 28.9396),
    ("istanbul", "bakirkoy"): (40.9792, 28.8772),
    ("istanbul", "avcilar"): (40.9796, 28.7214),
    ("istanbul", "beylikduzu"): (41.0014, 28.6419),
    ("istanbul", "pendik"): (40.8794, 29.2581),
    ("istanbul", "kartal"): (40.8998, 29.1936),
    ("istanbul", "maltepe"): (40.9339, 29.1306),
    ("istanbul", "sariyer"): (41.1669, 29.0500),
    ("istanbul", "sisli"): (41.0602, 28.9877),
    ("istanbul", "beyoglu"): (41.0369, 28.9775),
    ("istanbul", "basaksehir"): (41.0931, 28.8020),
    ("istanbul", "esenyurt"): (41.0343, 28.6801),
    # Ankara
    ("ankara", "cankaya"): (39.9033, 32.8597),
    ("ankara", "kecioren"): (39.9978, 32.8644),
    ("ankara", "yenimahalle"): (39.9708, 32.8156),
    ("ankara", "mamak"): (39.9272, 32.9169),
    ("ankara", "etimesgut"): (39.9464, 32.6819),
    ("ankara", "sincan"): (39.9733, 32.5836),
    ("ankara", "golbasi"): (39.7917, 32.8056),
    ("ankara", "altindag"): (39.9444, 32.8672),
    # Afet riskli ve sık kullanılan diğer ilçeler
    ("antalya", "manavgat"): (36.7867, 31.4431),
    ("antalya", "alanya"): (36.5438, 31.9998),
    ("antalya", "muratpasa"): (36.8841, 30.7056),
    ("antalya", "kepez"): (36.9236, 30.7133),
    ("antalya", "kemer"): (36.5978, 30.5597),
    ("antalya", "kas"): (36.2018, 29.6377),
    ("mugla", "marmaris"): (36.8550, 28.2742),
    ("mugla", "bodrum"): (37.0344, 27.4305),
    ("mugla", "fethiye"): (36.6213, 29.1164),
    ("mugla", "milas"): (37.3161, 27.7839),
    ("mugla", "datca"): (36.7267, 27.6869),
    ("hatay", "antakya"): (36.2023, 36.1613),
    ("hatay", "iskenderun"): (36.5872, 36.1735),
    ("hatay", "defne"): (36.1833, 36.1436),
    ("hatay", "samandag"): (36.0850, 35.9806),
    ("hatay", "kirikhan"): (36.4983, 36.3556),
    ("kahramanmaras", "pazarcik"): (37.4869, 37.2994),
    ("kahramanmaras", "elbistan"): (38.2059, 37.1983),
    ("kahramanmaras", "onikisubat"): (37.5858, 36.9122),
    ("kahramanmaras", "dulkadiroglu"): (37.5753, 36.9497),
    ("gaziantep", "nurdagi"): (37.1817, 36.7372),
    ("gaziantep", "islahiye"): (37.0247, 36.6361),
    ("gaziantep", "sahinbey"): (37.0594, 37.3825),
    ("gaziantep", "sehitkamil"): (37.0819, 37.3769),
    ("kastamonu", "bozkurt"): (41.9589, 34.0114),
    ("kastamonu", "inebolu"): (41.9747, 33.7608),
    ("sinop", "ayancik"): (41.9447, 34.5861),
    ("zonguldak", "eregli"): (41.2847, 31.4250),
    ("zonguldak", "caycuma"): (41.4264, 32.0758),
    ("zonguldak", "devrek"): (41.2192, 31.9558),
    ("karabuk", "safranbolu"): (41.2508, 32.6942),
    ("rize", "cayeli"): (41.0925, 40.7289),
    ("rize", "ardesen"): (41.1911, 40.9875),
    ("bursa", "nilufer"): (40.2144, 28.9850),
    ("bursa", "osmangazi"): (40.1950, 29.0600),
    ("bursa", "yildirim"): (40.1889, 29.1128),
    ("kocaeli", "izmit"): (40.7654, 29.9408),
    ("kocaeli", "gebze"): (40.8028, 29.4307),
    ("kocaeli", "golcuk"): (40.7167, 29.8167),
    ("sakarya", "adapazari"): (40.7769, 30.4033),
    ("adana", "seyhan"): (37.0017, 35.3289),
    ("adana", "cukurova"): (37.0489, 35.2800),
    ("van", "ercis"): (39.0289, 43.3597),
    ("van", "ipekyolu"): (38.4942, 43.3800),
    ("elazig", "sivrice"): (38.4494, 39.3106),
    ("malatya", "dogansehir"): (38.0956, 37.8806),
    ("malatya", "battalgazi"): (38.4228, 38.3656),
}

# İl adı verilmeden tek başına yazıldığında eşleşebilecek benzersiz ilçe adları
_UNIQUE_DISTRICT_COORDS: dict[str, tuple[float, float]] = {}
for (_prov, _dist), _coords in KNOWN_PROVINCE_DISTRICT_COORDS.items():
    if _dist == "merkez":
        continue
    _UNIQUE_DISTRICT_COORDS[_dist] = _coords


def normalize_location_text(text: str) -> str:
    """Türkçe konum metnini küçük harf ve ASCII uyumlu biçime normalleştirir."""
    cleaned = text.translate(_TURKISH_ASCII_MAP).lower()
    cleaned = re.sub(r"[^a-z0-9/\-,\s]", " ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned


def _deterministic_sub_offset(token: str) -> tuple[float, float]:
    """Bilinmeyen alt bölge/ilçe adı için il merkezine yakın sabit küçük sapma üretir."""
    digest = hashlib.sha256(token.encode("utf-8")).digest()
    angle = (digest[0] / 255.0) * 2.0 * math.pi
    radius_deg = 0.015 + (digest[1] / 255.0) * 0.025  # ~1.7–4.4 km
    return (
        round(math.sin(angle) * radius_deg, 5),
        round(math.cos(angle) * radius_deg, 5),
    )


def resolve_location_coordinates(
    location: str | None,
    latitude: float | None = None,
    longitude: float | None = None,
) -> tuple[float, float] | None:
    """Konum metninden (veya mevcut enlem/boylamdan) WGS84 koordinatı döndürür.

    Öncelik sırası:
    1. Geçerli `latitude` ve `longitude` değerleri verilmişse doğrudan kullanılır.
    2. `İl / İlçe` biçimindeki tam `(il, ilçe)` eşleşmesi.
    3. Bilinen benzersiz ilçe adı eşleşmesi (ör. "Bayraklı", "Amasra").
    4. Türkiye'nin 81 ilinden biriyle eşleşme (ek alt bölge adı varsa hafif ofsetle).
    5. Eşleşme yoksa `None`.
    """
    if latitude is not None and longitude is not None:
        try:
            lat_f, lon_f = float(latitude), float(longitude)
            if -90.0 <= lat_f <= 90.0 and -180.0 <= lon_f <= 180.0:
                return (lat_f, lon_f)
        except (TypeError, ValueError):
            pass

    if not location:
        return None

    normalized = normalize_location_text(str(location))
    if not normalized:
        return None

    parts = [p.strip() for p in re.split(r"[/,\-]+", normalized) if p.strip()]
    words = [w for w in re.split(r"[\s/,\-]+", normalized) if w]

    matched_province: str | None = None
    for part in parts:
        if part in TURKEY_PROVINCE_COORDS:
            matched_province = part
            break
    if matched_province is None:
        for word in words:
            if word in TURKEY_PROVINCE_COORDS:
                matched_province = word
                break

    # 1. Tam (il, ilçe) eşleşmesi
    if matched_province is not None:
        for candidate in parts + words:
            if candidate == matched_province:
                continue
            key = (matched_province, candidate)
            if key in KNOWN_PROVINCE_DISTRICT_COORDS:
                return KNOWN_PROVINCE_DISTRICT_COORDS[key]

    # 2. Benzersiz ilçe adı eşleşmesi (il yazılmasa bile)
    for candidate in parts + words:
        if candidate in _UNIQUE_DISTRICT_COORDS:
            return _UNIQUE_DISTRICT_COORDS[candidate]

    # 3. İl merkezi eşleşmesi (bilinmeyen ilçe/mahalle varsa küçük deterministik sapma)
    if matched_province is not None:
        base_lat, base_lon = TURKEY_PROVINCE_COORDS[matched_province]
        extra_parts = [
            p for p in parts if p != matched_province and p not in {"merkez", "il merkezi"}
        ]
        if extra_parts:
            dlat, dlon = _deterministic_sub_offset(f"{matched_province}:{extra_parts[0]}")
            return (round(base_lat + dlat, 5), round(base_lon + dlon, 5))
        return (base_lat, base_lon)

    return None


def resolve_incident_coordinates(incident: Mapping[str, Any]) -> tuple[float, float] | None:
    """İhbar sözlüğünden koordinat çözer."""
    return resolve_location_coordinates(
        location=str(incident.get("location") or ""),
        latitude=incident.get("latitude"),
        longitude=incident.get("longitude"),
    )


def is_izmir_location(location: str | None, coords: tuple[float, float] | None = None) -> bool:
    """Verilen konumun veya koordinatın İzmir bölgesi içinde olup olmadığını döndürür."""
    if location:
        norm = normalize_location_text(location)
        if "izmir" in norm:
            return True
        for (prov, dist) in KNOWN_PROVINCE_DISTRICT_COORDS:
            if prov == "izmir" and dist in norm:
                return True
    if coords is not None:
        lat, lon = coords
        return 37.8 <= lat <= 39.3 and 26.2 <= lon <= 28.4
    return False
