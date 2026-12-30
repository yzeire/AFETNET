"""AFETNET deprem, sel ve yangın simülasyon senaryo üreticileri.

Tüm senaryolar güvenli, sentetik karar destek verileri üretir; seçilen bir
ihbar verildiğinde o ihbarın gerçek il/ilçe koordinatını merkez alır.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from src.simulation.geocoding import (
    is_izmir_location,
    resolve_incident_coordinates,
    resolve_location_coordinates,
)

SIMULATION_TYPES: tuple[str, ...] = ("Deprem", "Sel", "Yangın")

SIMULATION_LIMITATIONS: tuple[str, ...] = (
    "Sentetik senaryo verisi: Deprem, sel ve yangın simülasyonları tamamen eğitim ve karar destek prototipi amaçlı kurgusal değerler üretir; gerçek sismik, meteorolojik veya uydu verisi kullanmaz.",
    "Deterministik etki modeli: Etki yarıçapı, etkilenen kişi sayısı ve kapalı yol simülasyonları şiddet seviyesine (1–5) göre ölçeklenir; gerçek yapı stoğu veya arazi fiziği modellemez.",
    "İnsan onayı zorunluluğu: Simülasyon çıktıları gerçek kurtarma, tahliye veya sevkiyat başlatmaz; yalnızca yetkili operatör hazırlık ve değerlendirmesi içindir.",
)


@dataclass(frozen=True)
class SimulationIncidentPoint:
    """Simülasyon sırasında haritada gösterilen sentetik afet ihbar noktası."""

    code: str
    title: str
    disaster_type: str
    location: str
    latitude: float
    longitude: float
    severity: str
    affected_people: int
    description: str
    radius_meters: int


@dataclass(frozen=True)
class DisasterSimulationResult:
    """Deprem, sel veya yangın simülasyonunun yapısal çıktısı."""

    disaster_type: str
    intensity: int
    scenario_title: str
    epicenter_location: str
    epicenter_lat: float
    epicenter_lon: float
    impact_radius_km: float
    estimated_affected_people: int
    closed_edge_ids: tuple[str, ...]
    simulated_incidents: tuple[SimulationIncidentPoint, ...]
    recommended_actions: tuple[str, ...]
    summary: str
    limitations: tuple[str, ...]


def _validate_intensity(intensity: int) -> int:
    value = int(intensity)
    if value < 1 or value > 5:
        raise ValueError(f"Simülasyon şiddeti 1 ile 5 arasında olmalıdır (verilen: {intensity}).")
    return value


def _severity_for_intensity(intensity: int, offset: int = 0) -> str:
    score = max(1, min(5, intensity + offset))
    if score >= 5:
        return "Kritik"
    if score >= 4:
        return "Yüksek"
    if score >= 2:
        return "Orta"
    return "Düşük"


def _resolve_simulation_anchor(
    *,
    target_incident: Mapping[str, Any] | None = None,
    location: str | None = None,
    latitude: float | None = None,
    longitude: float | None = None,
) -> tuple[str, float, float] | None:
    """Seçilen ihbar veya konum bilgisinden simülasyon merkezini çözer."""
    if target_incident is not None:
        coords = resolve_incident_coordinates(target_incident)
        loc_label = str(target_incident.get("location") or "").strip()
        if coords is not None:
            return (loc_label or f"{coords[0]:.4f}, {coords[1]:.4f}", coords[0], coords[1])

    if location is not None or (latitude is not None and longitude is not None):
        coords = resolve_location_coordinates(location, latitude=latitude, longitude=longitude)
        if coords is not None:
            loc_label = (location or "").strip() or f"{coords[0]:.4f}, {coords[1]:.4f}"
            return (loc_label, coords[0], coords[1])

    return None


def _build_anchored_points(
    *,
    code_prefix: str,
    disaster_type: str,
    anchor_label: str,
    anchor_lat: float,
    anchor_lon: float,
    level: int,
    primary_title: str,
    primary_desc: str,
    secondary_title: str,
    secondary_desc: str,
    tertiary_title: str,
    tertiary_desc: str,
    people_weights: tuple[int, int, int],
    radii: tuple[int, int, int],
) -> list[SimulationIncidentPoint]:
    """Verilen gerçek merkez koordinatı çevresinde sentetik simülasyon noktaları üretir."""
    return [
        SimulationIncidentPoint(
            code=f"{code_prefix}-01",
            title=primary_title,
            disaster_type=disaster_type,
            location=anchor_label,
            latitude=round(anchor_lat, 5),
            longitude=round(anchor_lon, 5),
            severity=_severity_for_intensity(level, 1),
            affected_people=people_weights[0] * level,
            description=primary_desc,
            radius_meters=radii[0] * level,
        ),
        SimulationIncidentPoint(
            code=f"{code_prefix}-02",
            title=secondary_title,
            disaster_type=disaster_type,
            location=f"{anchor_label} – Kuzeydoğu Hattı",
            latitude=round(anchor_lat + 0.012, 5),
            longitude=round(anchor_lon + 0.015, 5),
            severity=_severity_for_intensity(level, 0),
            affected_people=people_weights[1] * level,
            description=secondary_desc,
            radius_meters=radii[1] * level,
        ),
        SimulationIncidentPoint(
            code=f"{code_prefix}-03",
            title=tertiary_title,
            disaster_type=disaster_type,
            location=f"{anchor_label} – Güneybatı Çevresi",
            latitude=round(anchor_lat - 0.011, 5),
            longitude=round(anchor_lon - 0.014, 5),
            severity=_severity_for_intensity(level, -1),
            affected_people=people_weights[2] * level,
            description=tertiary_desc,
            radius_meters=radii[2] * level,
        ),
    ]


def run_earthquake_simulation(
    intensity: int = 3,
    *,
    target_incident: Mapping[str, Any] | None = None,
    location: str | None = None,
    latitude: float | None = None,
    longitude: float | None = None,
) -> DisasterSimulationResult:
    """Seçilen ihbar konumuna (veya varsayılan senaryoya) göre sentetik deprem simülasyonu üretir."""
    level = _validate_intensity(intensity)
    magnitude = round(4.6 + level * 0.45, 1)
    impact_radius_km = round(3.0 + level * 2.2, 1)

    anchor = _resolve_simulation_anchor(
        target_incident=target_incident,
        location=location,
        latitude=latitude,
        longitude=longitude,
    )

    if anchor is not None:
        epicenter_location, epicenter_lat, epicenter_lon = anchor
        base_points = _build_anchored_points(
            code_prefix="SIM-DEP",
            disaster_type="Deprem",
            anchor_label=epicenter_location,
            anchor_lat=epicenter_lat,
            anchor_lon=epicenter_lon,
            level=level,
            primary_title=f"{epicenter_location} yapısal hasar senaryosu (Mw {magnitude})",
            primary_desc="Simülasyon: Merkez bölgede çok katlı yapılarda hasar ve arama-kurtarma ihtiyacı.",
            secondary_title=f"{epicenter_location} artçı sarsıntı toplanma alanı",
            secondary_desc="Simülasyon: Geçici barınma, battaniye ve içme suyu desteği ihtiyacı.",
            tertiary_title=f"{epicenter_location} altyapı ve ulaşım kontrol noktası",
            tertiary_desc="Simülasyon: Köprü/bağlantı yolu hasar kontrolü ve ilk yardım desteği.",
            people_weights=(12, 8, 5),
            radii=(450, 350, 300),
        )
        in_izmir = is_izmir_location(epicenter_location, (epicenter_lat, epicenter_lon))
        closed_edges: tuple[str, ...] = (
            (("E01", "E05") if level >= 4 else ("E01",) if level >= 2 else ())
            if in_izmir
            else ()
        )
        title_prefix = epicenter_location
        focus_axis = epicenter_location
    else:
        epicenter_location = "İzmir / Bayraklı"
        epicenter_lat = 38.4622
        epicenter_lon = 27.1667
        base_points = [
            SimulationIncidentPoint(
                code="SIM-DEP-01",
                title=f"Bayraklı yapısal hasar senaryosu (Mw {magnitude})",
                disaster_type="Deprem",
                location="İzmir / Bayraklı",
                latitude=38.4622,
                longitude=27.1667,
                severity=_severity_for_intensity(level, 1),
                affected_people=12 * level,
                description="Simülasyon: Çok katlı binalarda hasar ve arama-kurtarma ihtiyacı.",
                radius_meters=450 * level,
            ),
            SimulationIncidentPoint(
                code="SIM-DEP-02",
                title="Bornova artçı sarsıntı toplanma ihtiyacı",
                disaster_type="Deprem",
                location="İzmir / Bornova",
                latitude=38.4697,
                longitude=27.2137,
                severity=_severity_for_intensity(level, 0),
                affected_people=8 * level,
                description="Simülasyon: Geçici barınma, battaniye ve içme suyu desteği ihtiyacı.",
                radius_meters=350 * level,
            ),
            SimulationIncidentPoint(
                code="SIM-DEP-03",
                title="Konak altyapı ve ulaşım kontrol noktası",
                disaster_type="Deprem",
                location="İzmir / Konak",
                latitude=38.4189,
                longitude=27.1287,
                severity=_severity_for_intensity(level, -1),
                affected_people=5 * level,
                description="Simülasyon: Köprü/üst geçit hasar kontrolü ve ilk yardım desteği.",
                radius_meters=300 * level,
            ),
        ]
        closed_edges = ("E01", "E05") if level >= 4 else ("E01",) if level >= 2 else ()
        title_prefix = "İzmir"
        focus_axis = "Bayraklı–Bornova ekseninde"

    incidents = tuple(base_points[: max(2, min(len(base_points), level))])
    total_affected = sum(item.affected_people for item in incidents)

    actions = (
        f"Arama-kurtarma ve sağlık ekiplerini {focus_axis} bölgesinde önceliklendirin.",
        "Hasarlı veya riskli bağlantı yollarını rota planlamasından dışlayın.",
        "İlk 24 saat için su, battaniye ve ilk yardım kiti stoklarını doğrulayın.",
    )
    summary = (
        f"{epicenter_location} deprem simülasyonu (Şiddet {level}/5 · Tahmini Mw {magnitude}): "
        f"{len(incidents)} kritik ihbar noktası, ~{total_affected} etkilenen kişi ve "
        f"{impact_radius_km:.1f} km etki yarıçapı öngörüldü."
    )
    return DisasterSimulationResult(
        disaster_type="Deprem",
        intensity=level,
        scenario_title=f"{title_prefix} Deprem Simülasyonu (Şiddet {level}/5 · Mw {magnitude})",
        epicenter_location=epicenter_location,
        epicenter_lat=epicenter_lat,
        epicenter_lon=epicenter_lon,
        impact_radius_km=impact_radius_km,
        estimated_affected_people=total_affected,
        closed_edge_ids=closed_edges,
        simulated_incidents=incidents,
        recommended_actions=actions,
        summary=summary,
        limitations=SIMULATION_LIMITATIONS,
    )


def run_flood_simulation(
    intensity: int = 3,
    *,
    target_incident: Mapping[str, Any] | None = None,
    location: str | None = None,
    latitude: float | None = None,
    longitude: float | None = None,
) -> DisasterSimulationResult:
    """Seçilen ihbar konumuna (veya varsayılan senaryoya) göre sentetik sel simülasyonu üretir."""
    level = _validate_intensity(intensity)
    rainfall_mm = 35 + level * 25
    impact_radius_km = round(2.5 + level * 1.8, 1)

    anchor = _resolve_simulation_anchor(
        target_incident=target_incident,
        location=location,
        latitude=latitude,
        longitude=longitude,
    )

    if anchor is not None:
        epicenter_location, epicenter_lat, epicenter_lon = anchor
        base_points = _build_anchored_points(
            code_prefix="SIM-SEL",
            disaster_type="Sel",
            anchor_label=epicenter_location,
            anchor_lat=epicenter_lat,
            anchor_lon=epicenter_lon,
            level=level,
            primary_title=f"{epicenter_location} su baskını ve dere taşkını ({rainfall_mm} mm)",
            primary_desc="Simülasyon: Zemin kat su baskını ve su tahliye ekibi ihtiyacı.",
            secondary_title=f"{epicenter_location} dere yatağı su yükselmesi",
            secondary_desc="Simülasyon: Tahliye botu ve yüksek araç desteği ihtiyacı.",
            tertiary_title=f"{epicenter_location} bağlantı yolu su birikimi",
            tertiary_desc="Simülasyon: Ulaşım kesintisi ve temiz içme suyu desteği.",
            people_weights=(10, 7, 4),
            radii=(400, 350, 300),
        )
        in_izmir = is_izmir_location(epicenter_location, (epicenter_lat, epicenter_lon))
        closed_edges: tuple[str, ...] = (
            (("E03", "E07") if level >= 4 else ("E03",) if level >= 2 else ())
            if in_izmir
            else ()
        )
        title_prefix = epicenter_location
        focus_axis = epicenter_location
    else:
        epicenter_location = "İzmir / Karşıyaka"
        epicenter_lat = 38.4602
        epicenter_lon = 27.1102
        base_points = [
            SimulationIncidentPoint(
                code="SIM-SEL-01",
                title=f"Karşıyaka alt geçit ve dere taşkını ({rainfall_mm} mm)",
                disaster_type="Sel",
                location="İzmir / Karşıyaka",
                latitude=38.4602,
                longitude=27.1102,
                severity=_severity_for_intensity(level, 1),
                affected_people=10 * level,
                description="Simülasyon: Zemin kat su baskını ve su tahliye ekibi ihtiyacı.",
                radius_meters=400 * level,
            ),
            SimulationIncidentPoint(
                code="SIM-SEL-02",
                title="Çiğli dere yatağı su yükselmesi",
                disaster_type="Sel",
                location="İzmir / Çiğli",
                latitude=38.4961,
                longitude=27.0589,
                severity=_severity_for_intensity(level, 0),
                affected_people=7 * level,
                description="Simülasyon: Kıyı bandında tahliye botu ve yüksek araç desteği ihtiyacı.",
                radius_meters=350 * level,
            ),
            SimulationIncidentPoint(
                code="SIM-SEL-03",
                title="Menemen tarım ve bağlantı yolu su birikimi",
                disaster_type="Sel",
                location="İzmir / Menemen",
                latitude=38.6061,
                longitude=27.0694,
                severity=_severity_for_intensity(level, -1),
                affected_people=4 * level,
                description="Simülasyon: Ulaşım kesintisi ve temiz içme suyu desteği.",
                radius_meters=300 * level,
            ),
        ]
        closed_edges = ("E03", "E07") if level >= 4 else ("E03",) if level >= 2 else ()
        title_prefix = "İzmir"
        focus_axis = "Karşıyaka ve Çiğli kıyı hattına"

    incidents = tuple(base_points[: max(2, min(len(base_points), level))])
    total_affected = sum(item.affected_people for item in incidents)

    actions = (
        f"Su tahliye ekiplerini {focus_axis} yönlendirin.",
        "Su basan alt geçitleri kapalı yol olarak işaretleyip alternatif rota çıkarın.",
        "Temiz içme suyu ve hijyen/battaniye paketlerini ön hazırlık olarak ayırın.",
    )
    summary = (
        f"{epicenter_location} sel simülasyonu (Şiddet {level}/5 · ~{rainfall_mm} mm yağış): "
        f"{len(incidents)} taşkın noktası, ~{total_affected} etkilenen kişi ve "
        f"{impact_radius_km:.1f} km etki yarıçapı öngörüldü."
    )
    return DisasterSimulationResult(
        disaster_type="Sel",
        intensity=level,
        scenario_title=f"{title_prefix} Sel Simülasyonu (Şiddet {level}/5 · {rainfall_mm} mm)",
        epicenter_location=epicenter_location,
        epicenter_lat=epicenter_lat,
        epicenter_lon=epicenter_lon,
        impact_radius_km=impact_radius_km,
        estimated_affected_people=total_affected,
        closed_edge_ids=closed_edges,
        simulated_incidents=incidents,
        recommended_actions=actions,
        summary=summary,
        limitations=SIMULATION_LIMITATIONS,
    )


def run_fire_simulation(
    intensity: int = 3,
    *,
    target_incident: Mapping[str, Any] | None = None,
    location: str | None = None,
    latitude: float | None = None,
    longitude: float | None = None,
) -> DisasterSimulationResult:
    """Seçilen ihbar konumuna (veya varsayılan senaryoya) göre sentetik yangın simülasyonu üretir."""
    level = _validate_intensity(intensity)
    wind_kmh = 15 + level * 11
    impact_radius_km = round(2.0 + level * 2.0, 1)

    anchor = _resolve_simulation_anchor(
        target_incident=target_incident,
        location=location,
        latitude=latitude,
        longitude=longitude,
    )

    if anchor is not None:
        epicenter_location, epicenter_lat, epicenter_lon = anchor
        base_points = _build_anchored_points(
            code_prefix="SIM-YAN",
            disaster_type="Yangın",
            anchor_label=epicenter_location,
            anchor_lat=epicenter_lat,
            anchor_lon=epicenter_lon,
            level=level,
            primary_title=f"{epicenter_location} aktif alev hattı (Rüzgâr {wind_kmh} km/s)",
            primary_desc="Simülasyon: Rüzgârla yayılan yangın hattı, itfaiye ve arazöz önceliği.",
            secondary_title=f"{epicenter_location} duman tahliye ve güvenlik koridoru",
            secondary_desc="Simülasyon: Yoğun duman nedeniyle solunum desteği ve ön tahliye.",
            tertiary_title=f"{epicenter_location} kırsal yayılım izleme noktası",
            tertiary_desc="Simülasyon: Sıçrama riskine karşı yedek itfaiye konuşlandırması.",
            people_weights=(9, 6, 4),
            radii=(500, 350, 300),
        )
        in_izmir = is_izmir_location(epicenter_location, (epicenter_lat, epicenter_lon))
        closed_edges: tuple[str, ...] = (
            (("E08", "E10") if level >= 4 else ("E08",) if level >= 2 else ())
            if in_izmir
            else ()
        )
        title_prefix = epicenter_location
        focus_axis = epicenter_location
    else:
        epicenter_location = "İzmir / Menderes"
        epicenter_lat = 38.2544
        epicenter_lon = 27.1319
        base_points = [
            SimulationIncidentPoint(
                code="SIM-YAN-01",
                title=f"Menderes orman kenarı aktif alev hattı (Rüzgâr {wind_kmh} km/s)",
                disaster_type="Yangın",
                location="İzmir / Menderes",
                latitude=38.2544,
                longitude=27.1319,
                severity=_severity_for_intensity(level, 1),
                affected_people=9 * level,
                description="Simülasyon: Rüzgârla yayılan orman yangını, itfaiye ve arazöz önceliği.",
                radius_meters=500 * level,
            ),
            SimulationIncidentPoint(
                code="SIM-YAN-02",
                title="Gaziemir duman tahliye ve güvenlik koridoru",
                disaster_type="Yangın",
                location="İzmir / Gaziemir",
                latitude=38.3208,
                longitude=27.1325,
                severity=_severity_for_intensity(level, 0),
                affected_people=6 * level,
                description="Simülasyon: Yoğun duman nedeniyle solunum desteği ve ön tahliye.",
                radius_meters=350 * level,
            ),
            SimulationIncidentPoint(
                code="SIM-YAN-03",
                title="Urla kırsal yayılım izleme noktası",
                disaster_type="Yangın",
                location="İzmir / Urla",
                latitude=38.3229,
                longitude=26.7647,
                severity=_severity_for_intensity(level, -1),
                affected_people=4 * level,
                description="Simülasyon: Sıçrama riskine karşı yedek itfaiye konuşlandırması.",
                radius_meters=300 * level,
            ),
        ]
        closed_edges = ("E08", "E10") if level >= 4 else ("E08",) if level >= 2 else ()
        title_prefix = "İzmir"
        focus_axis = "Menderes–Gaziemir hattında"

    incidents = tuple(base_points[: max(2, min(len(base_points), level))])
    total_affected = sum(item.affected_people for item in incidents)

    actions = (
        f"İtfaiye ve sağlık ekiplerini {focus_axis} güvenlik koridoruna alın.",
        "Duman altındaki bağlantı yollarını rota planından çıkarıp güvenli tahliye hattı açın.",
        "Solunum/yanık ilk yardım kitleri ve içme suyu stoklarını önceliklendirin.",
    )
    summary = (
        f"{epicenter_location} yangın simülasyonu (Şiddet {level}/5 · Rüzgâr ~{wind_kmh} km/s): "
        f"{len(incidents)} sıcak nokta, ~{total_affected} etkilenen kişi ve "
        f"{impact_radius_km:.1f} km etki yarıçapı öngörüldü."
    )
    return DisasterSimulationResult(
        disaster_type="Yangın",
        intensity=level,
        scenario_title=f"{title_prefix} Yangın Simülasyonu (Şiddet {level}/5 · {wind_kmh} km/s)",
        epicenter_location=epicenter_location,
        epicenter_lat=epicenter_lat,
        epicenter_lon=epicenter_lon,
        impact_radius_km=impact_radius_km,
        estimated_affected_people=total_affected,
        closed_edge_ids=closed_edges,
        simulated_incidents=incidents,
        recommended_actions=actions,
        summary=summary,
        limitations=SIMULATION_LIMITATIONS,
    )


def run_disaster_simulation(
    disaster_type: str,
    intensity: int = 3,
    *,
    target_incident: Mapping[str, Any] | None = None,
    location: str | None = None,
    latitude: float | None = None,
    longitude: float | None = None,
) -> DisasterSimulationResult:
    """Seçilen afet türü, şiddet ve hedef ihbar konumuna göre ilgili simülasyonu çalıştırır."""
    normalized = disaster_type.strip()
    if normalized == "Deprem":
        return run_earthquake_simulation(
            intensity=intensity,
            target_incident=target_incident,
            location=location,
            latitude=latitude,
            longitude=longitude,
        )
    if normalized == "Sel":
        return run_flood_simulation(
            intensity=intensity,
            target_incident=target_incident,
            location=location,
            latitude=latitude,
            longitude=longitude,
        )
    if normalized == "Yangın":
        return run_fire_simulation(
            intensity=intensity,
            target_incident=target_incident,
            location=location,
            latitude=latitude,
            longitude=longitude,
        )
    raise ValueError(
        f"Desteklenmeyen simülasyon türü: {disaster_type!r}. "
        f"Geçerli türler: {', '.join(SIMULATION_TYPES)}"
    )
