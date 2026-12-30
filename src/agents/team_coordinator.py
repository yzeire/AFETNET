"""AFETNET ekip koordinasyon ajanı (FAZ 07).

İhbar türüne, aciliyetine, etkilenen kişi sayısına ve konumuna göre
uygun saha ekibini şeffaf puanlama ve gerekçesiyle önerir.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
import json
import math
from pathlib import Path
from typing import Any

from src.models.risk_analyzer import calculate_incident_risk
from src.simulation.geocoding import resolve_incident_coordinates

DEFAULT_TEAMS_PATH = Path(__file__).resolve().parents[2] / "data" / "sample_field_teams.json"

TEAM_TYPES: tuple[str, ...] = ("Arama-Kurtarma", "Su Tahliye", "İtfaiye", "Sağlık")
TEAM_STATUSES: tuple[str, ...] = ("Müsait", "Hazırlıkta", "Görevde")
DISASTER_TYPES: tuple[str, ...] = ("Deprem", "Sel", "Yangın")

PRIMARY_TEAM_TYPE_BY_DISASTER: dict[str, str] = {
    "Deprem": "Arama-Kurtarma",
    "Sel": "Su Tahliye",
    "Yangın": "İtfaiye",
}

SECONDARY_TEAM_TYPES_BY_DISASTER: dict[str, tuple[str, ...]] = {
    "Deprem": ("Sağlık", "İtfaiye"),
    "Sel": ("Arama-Kurtarma", "Sağlık"),
    "Yangın": ("Sağlık", "Arama-Kurtarma"),
}

MAX_SPECIALTY_SCORE = 35.0
MAX_AVAILABILITY_SCORE = 25.0
MAX_CAPACITY_SCORE = 20.0
MAX_PROXIMITY_SCORE = 20.0

STATUS_SCORES: dict[str, float] = {
    "Müsait": 25.0,
    "Hazırlıkta": 15.0,
    "Görevde": 3.0,
}

STATUS_EXTRA_MINUTES: dict[str, int] = {
    "Müsait": 0,
    "Hazırlıkta": 8,
    "Görevde": 35,
}

# Simülasyon kapsamındaki İzmir ilçeleri için yaklaşık merkez koordinatları
KNOWN_DISTRICT_COORDS: dict[str, tuple[float, float]] = {
    "bayraklı": (38.4622, 27.1667),
    "bornova": (38.4697, 27.2137),
    "konak": (38.4189, 27.1287),
    "karşıyaka": (38.4602, 27.1102),
    "menemen": (38.6061, 27.0694),
    "menderes": (38.2544, 27.1319),
    "urla": (38.3229, 26.7647),
    "buca": (38.3887, 27.1753),
    "kemalpaşa": (38.4264, 27.4173),
    "çiğli": (38.4961, 27.0589),
    "gaziemir": (38.3208, 27.1325),
    "balçova": (38.3911, 27.0499),
    "narlıdere": (38.3976, 27.0017),
    "torbalı": (38.1563, 27.3622),
}

MEDICAL_SUPPORT_KEYWORDS: tuple[str, ...] = (
    "yaralı",
    "can kaybı",
    "enkaz",
    "göçük",
    "mahsur",
    "zehirli",
    "karbonmonoksit",
    "yoğun duman",
    "yanık",
    "triyaj",
    "ambulans",
    "baygın",
    "hipotermi",
)

TEAM_AGENT_LIMITATIONS: tuple[str, ...] = (
    "Örnek saha ekibi verisi: Ekip konumları, kapasiteleri ve müsaitlik durumları simülasyon amaçlı statik veri setinden okunur; gerçek zamanlı GPS veya AFAD telsiz takibi yapılmaz.",
    "Kuş uçuşu mesafe tahmini: Konum yakınlığı ve tahmini varış süresi (ETA) düz hat mesafesi ve ilçe eşleşmesine dayanır; kapalı yollar ve trafik yoğunluğu rota hesaplama ajanı ile ele alınır.",
    "İnsan onayı zorunluluğu: Önerilen ana ekip ve destek ekipleri yalnızca karar destek tavsiyesidir; yetkili insan onayı olmadan hiçbir ekip saha görevine sevk edilmez.",
)

_TURKISH_LOWER_MAP = str.maketrans(
    {
        "İ": "i",
        "I": "ı",
        "Â": "a",
        "â": "a",
        "Î": "i",
        "î": "i",
        "Û": "u",
        "û": "u",
    }
)


@dataclass(frozen=True)
class FieldTeam:
    """Örnek saha ekibi veri kaydı."""

    team_id: str
    name: str
    team_type: str
    supported_disasters: tuple[str, ...]
    base_location: str
    latitude: float
    longitude: float
    personnel_count: int
    capacity_people: int
    status: str
    response_minutes: int
    capabilities: tuple[str, ...]


@dataclass(frozen=True)
class TeamMatchCandidate:
    """Belirli bir ihbar için tek bir saha ekibinin uygunluk değerlendirmesi."""

    team: FieldTeam
    match_score: float
    specialty_score: float
    availability_score: float
    capacity_score: float
    proximity_score: float
    location_relation: str
    distance_km: float | None
    capacity_coverage_pct: float
    estimated_eta_minutes: int
    rationale: str
    warnings: tuple[str, ...]


@dataclass(frozen=True)
class TeamRecommendation:
    """Bir ihbar için ekip koordinasyon ajanının gerekçeli öneri çıktısı."""

    incident_title: str
    disaster_type: str
    severity: str
    location: str
    affected_people: int
    risk_score: float
    priority_code: str
    primary_team: TeamMatchCandidate | None
    support_teams: tuple[TeamMatchCandidate, ...]
    ranked_candidates: tuple[TeamMatchCandidate, ...]
    summary_rationale: str
    limitations: tuple[str, ...]
    requires_human_approval: bool = True


def _normalize_tr(text: str) -> str:
    """Türkçe karakterleri koruyarak küçük harfe dönüştürür."""
    return text.translate(_TURKISH_LOWER_MAP).strip().lower()


def _parse_city_district(location: str) -> tuple[str, str]:
    """`'İzmir / Bayraklı'` biçimindeki konum bilgisini `(il, ilçe)` olarak ayrıştırır."""
    cleaned = location.strip()
    if "/" in cleaned:
        parts = [part.strip() for part in cleaned.split("/") if part.strip()]
        if len(parts) >= 2:
            return _normalize_tr(parts[0]), _normalize_tr(parts[1])
    if "," in cleaned:
        parts = [part.strip() for part in cleaned.split(",") if part.strip()]
        if len(parts) >= 2:
            return _normalize_tr(parts[0]), _normalize_tr(parts[1])
    normalized = _normalize_tr(cleaned)
    return normalized, normalized


def _haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """İki enlem-boylam noktası arasındaki kuş uçuşu mesafeyi kilometre cinsinden hesaplar."""
    radius_km = 6371.0
    d_lat = math.radians(lat2 - lat1)
    d_lon = math.radians(lon2 - lon1)
    a = (
        math.sin(d_lat / 2.0) ** 2
        + math.cos(math.radians(lat1))
        * math.cos(math.radians(lat2))
        * math.sin(d_lon / 2.0) ** 2
    )
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(max(0.0, 1.0 - a)))
    return round(radius_km * c, 1)


def _resolve_incident_coords(incident: Mapping[str, Any]) -> tuple[float, float] | None:
    """İhbarın koordinatlarını açık alanlardan veya Türkiye il/ilçe sözlüğünden çözer."""
    resolved = resolve_incident_coordinates(incident)
    if resolved is not None:
        return resolved

    _, district = _parse_city_district(str(incident.get("location", "")))
    if district in KNOWN_DISTRICT_COORDS:
        return KNOWN_DISTRICT_COORDS[district]
    for known_name, coords in KNOWN_DISTRICT_COORDS.items():
        if known_name in district:
            return coords
    return None


def load_field_teams(dataset_path: Path | str | None = None) -> tuple[FieldTeam, ...]:
    """Örnek saha ekipleri JSON veri setini okur ve doğrular."""
    path = Path(dataset_path) if dataset_path is not None else DEFAULT_TEAMS_PATH
    if not path.exists():
        raise FileNotFoundError(f"Saha ekipleri veri seti bulunamadı: {path}")

    raw_data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw_data, list) or not raw_data:
        raise ValueError("Saha ekipleri veri seti boş olmayan bir JSON listesi olmalıdır.")

    required_fields = {
        "team_id",
        "name",
        "team_type",
        "supported_disasters",
        "base_location",
        "latitude",
        "longitude",
        "personnel_count",
        "capacity_people",
        "status",
        "response_minutes",
        "capabilities",
    }

    teams: list[FieldTeam] = []
    seen_ids: set[str] = set()
    for idx, item in enumerate(raw_data):
        if not isinstance(item, dict):
            raise ValueError(f"Saha ekibi kaydı #{idx + 1} sözlük biçiminde olmalıdır.")
        missing = required_fields - set(item.keys())
        if missing:
            raise ValueError(f"Saha ekibi kaydı #{idx + 1} eksik alan içeriyor: {sorted(missing)}")

        team_id = str(item["team_id"]).strip()
        if not team_id or team_id in seen_ids:
            raise ValueError(f"Geçersiz veya tekrarlı ekip kimliği: {team_id!r}")
        seen_ids.add(team_id)

        team_type = str(item["team_type"]).strip()
        if team_type not in TEAM_TYPES:
            raise ValueError(f"Geçersiz ekip türü: {team_type!r}. Beklenen: {TEAM_TYPES}")

        status = str(item["status"]).strip()
        if status not in TEAM_STATUSES:
            raise ValueError(f"Geçersiz ekip durumu: {status!r}. Beklenen: {TEAM_STATUSES}")

        supported_disasters = tuple(str(d).strip() for d in item["supported_disasters"])
        if not supported_disasters or any(d not in DISASTER_TYPES for d in supported_disasters):
            raise ValueError(f"Geçersiz desteklenen afet türleri ({team_id}): {supported_disasters}")

        personnel_count = int(item["personnel_count"])
        capacity_people = int(item["capacity_people"])
        response_minutes = int(item["response_minutes"])
        if personnel_count <= 0 or capacity_people <= 0 or response_minutes < 0:
            raise ValueError(f"Sayısal kapasite/süre değerleri geçersiz ({team_id}).")

        teams.append(
            FieldTeam(
                team_id=team_id,
                name=str(item["name"]).strip(),
                team_type=team_type,
                supported_disasters=supported_disasters,
                base_location=str(item["base_location"]).strip(),
                latitude=float(item["latitude"]),
                longitude=float(item["longitude"]),
                personnel_count=personnel_count,
                capacity_people=capacity_people,
                status=status,
                response_minutes=response_minutes,
                capabilities=tuple(str(c).strip() for c in item["capabilities"] if str(c).strip()),
            )
        )

    return tuple(teams)


def _score_specialty(
    team: FieldTeam,
    disaster_type: str,
    medical_signal: bool,
) -> tuple[float, str, str | None]:
    """Afet türüne göre ekip uzmanlık puanını (maks. 35) ve açıklamasını döndürür."""
    primary_type = PRIMARY_TEAM_TYPE_BY_DISASTER[disaster_type]
    secondary_types = SECONDARY_TEAM_TYPES_BY_DISASTER[disaster_type]

    if team.team_type == primary_type:
        return (
            MAX_SPECIALTY_SCORE,
            f"{disaster_type} ihbarları için birincil uzmanlık ({team.team_type})",
            None,
        )
    if team.team_type == "Sağlık" and medical_signal:
        return (
            26.0,
            "İhbardaki yaralı/sağlık sinyali nedeniyle yüksek öncelikli sağlık desteği",
            f"Birincil müdahale türü ({primary_type}) yerine destek uzmanlığı ({team.team_type}).",
        )
    if team.team_type in secondary_types and disaster_type in team.supported_disasters:
        return (
            22.0,
            f"{disaster_type} senaryolarında ikincil destek uzmanlığı ({team.team_type})",
            f"Birincil müdahale türü ({primary_type}) yerine destek uzmanlığı ({team.team_type}).",
        )
    if disaster_type in team.supported_disasters:
        return (
            15.0,
            f"{disaster_type} için sınırlı destek kapsamı ({team.team_type})",
            f"Uzmanlık alanı ({team.team_type}) birincil afet türüyle ({disaster_type}) kısmen örtüşüyor.",
        )
    return (
        4.0,
        f"{disaster_type} için doğrudan uzmanlık dışı ({team.team_type})",
        f"{team.team_type} ekibi {disaster_type} ihbarları için birincil uzmanlık taşımıyor.",
    )


def _score_availability(team: FieldTeam) -> tuple[float, str, str | None]:
    """Ekip müsaitlik puanını (maks. 25) döndürür."""
    score = STATUS_SCORES[team.status]
    if team.status == "Müsait":
        return score, "Ekip anlık olarak müsait ve hızlı çıkışa hazır", None
    if team.status == "Hazırlıkta":
        return (
            score,
            "Ekip hazırlık aşamasında (kısa mobilizasyon süresi gerekir)",
            "Ekip 'Hazırlıkta' durumunda; çıkış öncesi ek hazırlık süresi öngörülür.",
        )
    return (
        score,
        "Ekip şu an başka bir saha görevinde",
        "Ekip aktif görevde olduğundan yeniden yönlendirme için yetkili onayı ve devir süresi gerekir.",
    )


def _score_capacity(
    team: FieldTeam,
    affected_people: int,
    severity: str,
) -> tuple[float, float, str, str | None]:
    """Etkilenen kişi sayısına göre kapasite uyum puanını (maks. 20) döndürür."""
    if affected_people <= 0:
        return (
            MAX_CAPACITY_SCORE,
            100.0,
            f"Ekip kapasitesi ({team.capacity_people} kişi) ön kontrol ve keşif için yeterli",
            None,
        )

    coverage_ratio = min(1.0, team.capacity_people / affected_people)
    coverage_pct = round(coverage_ratio * 100.0, 1)
    score = round(MAX_CAPACITY_SCORE * coverage_ratio, 2)

    if team.capacity_people >= affected_people:
        return (
            score,
            100.0,
            f"Ekip kapasitesi ({team.capacity_people} kişi) bildirilen {affected_people} kişilik ihtiyacı karşılıyor",
            None,
        )

    shortfall = affected_people - team.capacity_people
    warning_msg = (
        f"Kapasite açığı: Ekip {team.capacity_people} kişi kapasiteli, ihbarda {affected_people} kişi "
        f"etkilenmiş ({shortfall} kişi için destek ekibi önerilir)."
    )
    if severity in ("Kritik", "Yüksek"):
        warning_msg += " Aciliyet yüksek olduğundan ek ekip takviyesi önceliklidir."
    return (
        score,
        coverage_pct,
        f"Ekip kapasitesi ({team.capacity_people} kişi) ihtiyacın %{coverage_pct:.0f}'ini karşılıyor",
        warning_msg,
    )


def _score_proximity(
    team: FieldTeam,
    incident_location: str,
    incident_coords: tuple[float, float] | None,
) -> tuple[float, str, float | None, int, str]:
    """Konum yakınlığı puanı (maks. 20), ilişki etiketi, mesafe (km) ve tahmini ETA hesaplar."""
    inc_city, inc_district = _parse_city_district(incident_location)
    team_city, team_district = _parse_city_district(team.base_location)

    distance_km: float | None = None
    if incident_coords is not None:
        distance_km = _haversine_km(
            incident_coords[0],
            incident_coords[1],
            team.latitude,
            team.longitude,
        )

    extra_status_min = STATUS_EXTRA_MINUTES[team.status]

    if inc_district and team_district and (inc_district == team_district or inc_district in team_district or team_district in inc_district):
        eta = team.response_minutes + extra_status_min + (int(round((distance_km or 2.0) * 1.4)))
        return (
            MAX_PROXIMITY_SCORE,
            "Aynı ilçe",
            distance_km if distance_km is not None else 0.0,
            max(1, eta),
            f"Aynı ilçe konuşlanması ({team.base_location}) ile en hızlı erişim",
        )

    if distance_km is not None:
        # 0–40 km aralığında 18'den 6'ya doğrusal azalan yakınlık puanı
        scaled = max(6.0, min(18.0, 18.0 - (distance_km / 40.0) * 12.0))
        score = round(scaled, 2)
        travel_min = max(4, int(round(distance_km * 1.5)))
        eta = team.response_minutes + extra_status_min + travel_min
        relation = "Aynı il (yakın bölge)" if distance_km <= 15.0 else "Aynı il (uzak bölge)"
        return (
            score,
            relation,
            distance_km,
            max(1, eta),
            f"Konuma yaklaşık {distance_km:.1f} km mesafede ({team.base_location})",
        )

    if inc_city and team_city and inc_city == team_city:
        eta = team.response_minutes + extra_status_min + 18
        return (
            12.0,
            "Aynı il",
            None,
            max(1, eta),
            f"Aynı il içinde ({team.base_location}) konuşlu",
        )

    eta = team.response_minutes + extra_status_min + 35
    return (
        5.0,
        "Farklı bölge",
        None,
        max(1, eta),
        f"Farklı bölgede konuşlu ({team.base_location}); uzun ulaşım süresi beklenir",
    )


def _has_medical_signal(title: str, description: str) -> bool:
    """İhbar metninde tıbbi/yaralı/duman sinyali olup olmadığını kontrol eder."""
    combined = _normalize_tr(f"{title} {description}")
    return any(keyword in combined for keyword in MEDICAL_SUPPORT_KEYWORDS)


def recommend_team_for_incident(
    incident: Mapping[str, Any],
    teams: Sequence[FieldTeam] | None = None,
    *,
    top_k: int = 3,
) -> TeamRecommendation:
    """Tek bir afet ihbarı için en uygun ana ekibi ve varsa destek ekiplerini gerekçesiyle önerir."""
    if top_k < 1:
        raise ValueError("top_k en az 1 olmalıdır.")

    disaster_type = str(incident.get("disaster_type", "")).strip()
    if disaster_type not in DISASTER_TYPES:
        raise ValueError(f"Geçersiz afet türü: {disaster_type!r}. Beklenen: {DISASTER_TYPES}")

    severity = str(incident.get("severity", "Orta")).strip()
    location = str(incident.get("location", "")).strip()
    title = str(incident.get("title", "")).strip()
    description = str(incident.get("description", "")).strip()
    affected_people = int(incident.get("affected_people", 0))
    if affected_people < 0:
        raise ValueError("Etkilenen kişi sayısı negatif olamaz.")

    available_teams = tuple(teams) if teams is not None else load_field_teams()
    if not available_teams:
        raise ValueError("Değerlendirilecek en az bir saha ekibi gereklidir.")

    risk = calculate_incident_risk(
        disaster_type=disaster_type,
        severity=severity,
        affected_people=affected_people,
        title=title,
        description=description,
    )
    medical_signal = _has_medical_signal(title, description)
    incident_coords = _resolve_incident_coords(incident)

    candidates: list[TeamMatchCandidate] = []
    for team in available_teams:
        spec_score, spec_reason, spec_warn = _score_specialty(team, disaster_type, medical_signal)
        avail_score, avail_reason, avail_warn = _score_availability(team)
        cap_score, cap_pct, cap_reason, cap_warn = _score_capacity(team, affected_people, severity)
        prox_score, loc_rel, dist_km, eta_min, prox_reason = _score_proximity(
            team,
            location,
            incident_coords,
        )

        total_score = round(min(100.0, spec_score + avail_score + cap_score + prox_score), 2)
        warnings = tuple(w for w in (spec_warn, avail_warn, cap_warn) if w is not None)
        rationale = (
            f"{team.name} ({team.team_type}): {spec_reason}; {avail_reason}; "
            f"{cap_reason}; {prox_reason} (tahmini varış ~{eta_min} dk)."
        )

        candidates.append(
            TeamMatchCandidate(
                team=team,
                match_score=total_score,
                specialty_score=spec_score,
                availability_score=avail_score,
                capacity_score=cap_score,
                proximity_score=prox_score,
                location_relation=loc_rel,
                distance_km=dist_km,
                capacity_coverage_pct=cap_pct,
                estimated_eta_minutes=eta_min,
                rationale=rationale,
                warnings=warnings,
            )
        )

    # Sıralama: toplam puan DESC, müsaitlik DESC, tahmini varış ASC, kapasite DESC, kimlik ASC
    candidates.sort(
        key=lambda c: (
            -c.match_score,
            -c.availability_score,
            c.estimated_eta_minutes,
            -c.team.capacity_people,
            c.team.team_id,
        )
    )

    primary = candidates[0]
    primary_type = PRIMARY_TEAM_TYPE_BY_DISASTER[disaster_type]
    support_list: list[TeamMatchCandidate] = []
    chosen_ids = {primary.team.team_id}

    # 1) Kapasite açığı varsa aynı uzmanlıkta en iyi ikinci müsait/hazırlıkta ekibi öner
    if affected_people > primary.team.capacity_people:
        for cand in candidates[1:]:
            if cand.team.team_id in chosen_ids:
                continue
            if cand.team.team_type == primary_type and cand.team.status != "Görevde":
                support_list.append(cand)
                chosen_ids.add(cand.team.team_id)
                break

    # 2) Kritik/Yüksek aciliyet veya yaralı/duman/enkaz sinyali varsa Sağlık ekibi öner
    needs_medical = severity in ("Kritik", "Yüksek") or medical_signal
    if needs_medical and primary.team.team_type != "Sağlık":
        health_candidates = [
            c
            for c in candidates[1:]
            if c.team.team_type == "Sağlık" and c.team.team_id not in chosen_ids
        ]
        if health_candidates:
            # Sağlık ekipleri arasında müsaitlik + yakınlığa göre en iyi olanı seç
            health_candidates.sort(
                key=lambda c: (-c.availability_score, -c.proximity_score, c.estimated_eta_minutes)
            )
            best_health = health_candidates[0]
            support_list.append(best_health)
            chosen_ids.add(best_health.team.team_id)

    support_tuple = tuple(support_list)

    support_text = ""
    if support_tuple:
        support_names = ", ".join(f"{c.team.name} ({c.team.team_type})" for c in support_tuple)
        support_text = f" Destek olarak {support_names} önerilir."

    summary_rationale = (
        f"{disaster_type} ihbarı ({severity} aciliyet, risk puanı {risk.risk_score:.1f}/100, "
        f"{risk.priority_code}, {affected_people} etkilenen kişi, {location}) için "
        f"{primary.team.name} ({primary.team.team_id}) {primary.match_score:.1f}/100 uygunluk puanıyla "
        f"birincil ekip olarak önerilmiştir. {primary.rationale}{support_text}"
    )

    return TeamRecommendation(
        incident_title=title or f"{disaster_type} ihbarı",
        disaster_type=disaster_type,
        severity=severity,
        location=location,
        affected_people=affected_people,
        risk_score=risk.risk_score,
        priority_code=risk.priority_code,
        primary_team=primary,
        support_teams=support_tuple,
        ranked_candidates=tuple(candidates[: max(top_k, len(candidates))]),
        summary_rationale=summary_rationale,
        limitations=TEAM_AGENT_LIMITATIONS,
        requires_human_approval=True,
    )


def recommend_teams_for_incidents(
    incidents: Sequence[Mapping[str, Any]],
    teams: Sequence[FieldTeam] | None = None,
) -> list[TeamRecommendation]:
    """Birden fazla ihbar için toplu ekip önerisi üretir."""
    available_teams = tuple(teams) if teams is not None else load_field_teams()
    return [recommend_team_for_incident(inc, teams=available_teams) for inc in incidents]
