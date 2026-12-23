"""AFETNET afet simülasyon senaryosu üreticileri (FAZ 12).

Güvenli örnek koordinatlar üzerinde deterministik deprem, sel ve yangın
senaryoları üretir; risk puanı, ekip, kaynak ve Dijkstra güvenli rota
önerileriyle karar destek simülasyon çıktısı hazırlar.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from src.agents import (
    RoutePlan,
    load_field_teams,
    load_resource_depots,
    load_road_network,
    plan_resources_for_incident,
    plan_route_for_incident,
    recommend_team_for_incident,
)
from src.models.risk_analyzer import calculate_incident_risk

SIMULATION_SCENARIO_TYPES: tuple[str, ...] = ("Deprem", "Sel", "Yangın")
MIN_SIMULATION_INTENSITY = 1
MAX_SIMULATION_INTENSITY = 5

INTENSITY_LABELS: dict[int, str] = {
    1: "Hafif",
    2: "Orta",
    3: "Şiddetli",
    4: "Çok Şiddetli",
    5: "Ekstrem",
}

SIMULATION_LIMITATIONS: tuple[str, ...] = (
    "Sentetik senaryo verisi: Deprem, sel ve yangın simülasyonları İzmir ilçeleri için tanımlı statik koordinatlar ve deterministik şiddet katsayılarıyla üretilir; gerçek AFAD, Kandilli, MGM veya uydu sensör verisi kullanılmaz.",
    "Fiziksel yayılım modeli sınırı: Etki alanları (çember yarıçapları) ve yol kapanmaları eğitim/prototip amaçlı temsilî katmanlardır; gerçek zemin büyütmesi, hidrolojik akış veya rüzgâr dinamiği hesaplamaz.",
    "Harita altlığı ve çevrimdışı kullanım: Folium/Leaflet harita döşemeleri (OpenStreetMap) internet bağlantısı gerektirir; bağlantı yoksa işaretçiler ve katman mantığı çalışır ancak altlık harita görselleri yüklenmeyebilir.",
    "İnsan onayı zorunluluğu: Simülasyon çıktıları gerçek saha müdahalesi veya otomatik sevkiyat başlatmaz; tüm operasyon planları yetkili insan onayına tabidir.",
)


@dataclass(frozen=True)
class ImpactZone:
    """Haritada çember katmanı olarak gösterilen simülasyon etki alanı."""

    zone_id: str
    name: str
    location: str
    latitude: float
    longitude: float
    radius_meters: int
    risk_level: str
    color: str
    summary: str


@dataclass(frozen=True)
class SimulatedIncident:
    """Simülasyon senaryosu tarafından üretilen örnek afet ihbarı."""

    sim_id: str
    title: str
    disaster_type: str
    location: str
    latitude: float
    longitude: float
    affected_people: int
    severity: str
    description: str
    risk_score: float
    priority_level: str
    status: str = "Simülasyon"

    def to_incident_dict(self) -> dict[str, Any]:
        """Diğer ajanlar ve harita katmanı için standart ihbar sözlüğüne dönüştürür."""
        return {
            "id": self.sim_id,
            "title": self.title,
            "disaster_type": self.disaster_type,
            "location": self.location,
            "latitude": self.latitude,
            "longitude": self.longitude,
            "affected_people": self.affected_people,
            "severity": self.severity,
            "description": self.description,
            "risk_score": self.risk_score,
            "priority_level": self.priority_level,
            "status": self.status,
            "is_simulation": True,
        }


@dataclass(frozen=True)
class SimulationScenarioResult:
    """Bir afet simülasyonu çalıştırmasının tam karar destek çıktısı."""

    scenario_id: str
    disaster_type: str
    intensity: int
    intensity_label: str
    title: str
    summary: str
    epicenter_name: str
    epicenter_latitude: float
    epicenter_longitude: float
    incidents: tuple[SimulatedIncident, ...]
    impact_zones: tuple[ImpactZone, ...]
    extra_closed_edges: tuple[str, ...]
    total_affected_people: int
    average_risk_score: float
    critical_incident_count: int
    recommended_team_name: str
    recommended_route_summary: str
    primary_route_plan: RoutePlan | None
    resource_summary: str
    safety_notes: tuple[str, ...]
    limitations: tuple[str, ...]
    is_simulation: bool = True
    requires_human_approval: bool = True


def _validate_intensity(intensity: int) -> int:
    """Simülasyon şiddetini 1–5 aralığında doğrular."""
    if isinstance(intensity, bool) or not isinstance(intensity, int):
        raise ValueError("Simülasyon şiddeti 1 ile 5 arasında bir tam sayı olmalıdır.")
    if not MIN_SIMULATION_INTENSITY <= intensity <= MAX_SIMULATION_INTENSITY:
        raise ValueError(
            f"Simülasyon şiddeti {MIN_SIMULATION_INTENSITY} ile {MAX_SIMULATION_INTENSITY} arasında olmalıdır."
        )
    return intensity


def _severity_for_tier(intensity: int, base_tier: int) -> str:
    """Şiddet ve ihbar kademesine göre standart aciliyet seviyesi döndürür."""
    score = intensity + base_tier
    if score >= 5:
        return "Kritik"
    if score >= 4:
        return "Yüksek"
    if score >= 2:
        return "Orta"
    return "Düşük"


def _build_simulated_incident(
    *,
    sim_id: str,
    title: str,
    disaster_type: str,
    location: str,
    latitude: float,
    longitude: float,
    affected_people: int,
    severity: str,
    description: str,
) -> SimulatedIncident:
    """Açıklanabilir risk puanını hesaplayarak `SimulatedIncident` oluşturur."""
    risk = calculate_incident_risk(
        disaster_type=disaster_type,
        severity=severity,
        affected_people=affected_people,
        title=title,
        description=description,
    )
    return SimulatedIncident(
        sim_id=sim_id,
        title=title,
        disaster_type=disaster_type,
        location=location,
        latitude=latitude,
        longitude=longitude,
        affected_people=affected_people,
        severity=severity,
        description=description,
        risk_score=risk.risk_score,
        priority_level=risk.priority_level,
    )


def _enrich_scenario_with_agents(
    *,
    scenario_id: str,
    disaster_type: str,
    intensity: int,
    title: str,
    summary: str,
    epicenter_name: str,
    epicenter_latitude: float,
    epicenter_longitude: float,
    incidents: tuple[SimulatedIncident, ...],
    impact_zones: tuple[ImpactZone, ...],
    extra_closed_edges: tuple[str, ...],
    safety_notes: tuple[str, ...],
) -> SimulationScenarioResult:
    """Üretilen senaryoyu ekip, kaynak ve Dijkstra rota ajan çıktılarıyla zenginleştirir."""
    teams = load_field_teams()
    depots = load_resource_depots()
    road_nodes, road_segments = load_road_network()

    top_incident = max(incidents, key=lambda inc: (inc.risk_score, inc.affected_people))
    top_dict = top_incident.to_incident_dict()

    team_rec = recommend_team_for_incident(top_dict, teams=teams)
    recommended_team_name = (
        f"{team_rec.primary_team.team.name} ({team_rec.primary_team.team.team_type}, "
        f"{team_rec.primary_team.match_score:.0f}/100)"
        if team_rec.primary_team is not None
        else "Uygun saha ekibi belirlenemedi"
    )

    origin_location = (
        team_rec.primary_team.team.base_location if team_rec.primary_team is not None else None
    )
    route_plan = plan_route_for_incident(
        top_dict,
        origin_location=origin_location,
        nodes=road_nodes,
        segments=road_segments,
        closed_edge_ids=extra_closed_edges,
        optimization_mode="Güvenli Rota",
    )
    if route_plan.reachable and route_plan.primary_route is not None:
        primary_route = route_plan.primary_route
        route_summary = (
            f"{route_plan.origin_name} → {route_plan.destination_name}: "
            f"{primary_route.total_distance_km:.1f} km, ~{primary_route.total_minutes:.0f} dk "
            f"({len(route_plan.excluded_edges)} kapalı segment dışlandı)"
        )
    else:
        route_summary = (
            f"{route_plan.origin_name} → {route_plan.destination_name}: "
            "Açık karayolu rotası bulunamadı; hava/yol açma desteği önerilir."
        )

    resource_plan = plan_resources_for_incident(
        top_dict,
        depots=depots,
        support_days=min(3, max(1, intensity - 1)),
    )
    if resource_plan.shortage_items:
        shortage_names = ", ".join(item.label for item in resource_plan.shortage_items)
        resource_summary = (
            f"Karşılama %{resource_plan.overall_coverage_pct:.0f} — "
            f"Eksik kaynak uyarısı: {shortage_names}"
        )
    else:
        used_depots = {alloc.depot_id for alloc in resource_plan.allocations}
        resource_summary = (
            f"Karşılama %{resource_plan.overall_coverage_pct:.0f} — "
            f"{len(used_depots)} aktif depodan ikmal planlandı"
        )

    total_affected = sum(inc.affected_people for inc in incidents)
    avg_risk = round(sum(inc.risk_score for inc in incidents) / len(incidents), 1)
    critical_count = sum(1 for inc in incidents if inc.severity == "Kritik")

    return SimulationScenarioResult(
        scenario_id=scenario_id,
        disaster_type=disaster_type,
        intensity=intensity,
        intensity_label=INTENSITY_LABELS[intensity],
        title=title,
        summary=summary,
        epicenter_name=epicenter_name,
        epicenter_latitude=epicenter_latitude,
        epicenter_longitude=epicenter_longitude,
        incidents=incidents,
        impact_zones=impact_zones,
        extra_closed_edges=extra_closed_edges,
        total_affected_people=total_affected,
        average_risk_score=avg_risk,
        critical_incident_count=critical_count,
        recommended_team_name=recommended_team_name,
        recommended_route_summary=route_summary,
        primary_route_plan=route_plan,
        resource_summary=resource_summary,
        safety_notes=safety_notes,
        limitations=SIMULATION_LIMITATIONS,
        is_simulation=True,
        requires_human_approval=True,
    )


def generate_earthquake_scenario(intensity: int = 3) -> SimulationScenarioResult:
    """İzmir merkez/Bayraklı–Bornova hattı için güvenli deprem simülasyonu üretir."""
    level = _validate_intensity(intensity)
    magnitude = round(4.6 + level * 0.5, 1)

    templates: tuple[dict[str, Any], ...] = (
        {
            "sim_id": f"SIM-EQ-{level}-01",
            "title": f"Bayraklı merkezde Mw {magnitude} sarsıntı sonrası yapısal hasar ihbarı",
            "location": "İzmir / Bayraklı",
            "latitude": 38.4635,
            "longitude": 27.1690,
            "base_people": 14,
            "tier": 1,
            "description": (
                f"Simülasyon (Deprem Mw {magnitude}): Çok katlı yapıda kolon çatlağı, "
                "enkaz ve arama-kurtarma erişim ihtiyacı bildirildi."
            ),
        },
        {
            "sim_id": f"SIM-EQ-{level}-02",
            "title": "Bornova ana bağlantı aksında cephe kopması ve trafo hasarı",
            "location": "İzmir / Bornova",
            "latitude": 38.4712,
            "longitude": 27.2110,
            "base_people": 9,
            "tier": 0,
            "description": (
                f"Simülasyon (Deprem Mw {magnitude}): Artçı sarsıntı sonrası dış cephe düşmesi "
                "ve elektrik kesintisi raporlandı."
            ),
        },
        {
            "sim_id": f"SIM-EQ-{level}-03",
            "title": "Konak eski yapı stokunda tahliye ve acil sağlık desteği talebi",
            "location": "İzmir / Konak",
            "latitude": 38.4205,
            "longitude": 27.1310,
            "base_people": 11,
            "tier": 1,
            "description": (
                f"Simülasyon (Deprem Mw {magnitude}): Yoğun yerleşim bölgesinde yaralı triyaj "
                "ve güvenli toplanma alanı yönlendirmesi gerekiyor."
            ),
        },
        {
            "sim_id": f"SIM-EQ-{level}-04",
            "title": "Buca güney aksında zemin sıvılaşması ve yol çatlağı",
            "location": "İzmir / Buca",
            "latitude": 38.3902,
            "longitude": 27.1735,
            "base_people": 7,
            "tier": 0,
            "description": (
                f"Simülasyon (Deprem Mw {magnitude}): Çevre yolu bağlantı noktasında hasar "
                "ve ambulans geçiş daralması gözlendi."
            ),
        },
        {
            "sim_id": f"SIM-EQ-{level}-05",
            "title": "Karşıyaka sahil hattında artçı kaynaklı doğalgaz sızıntı şüphesi",
            "location": "İzmir / Karşıyaka",
            "latitude": 38.4585,
            "longitude": 27.1145,
            "base_people": 10,
            "tier": 1,
            "description": (
                f"Simülasyon (Deprem Mw {magnitude}): Kıyı dolgu zemininde acil güvenlik çemberi "
                "ve teknik ekip kontrolü talep edildi."
            ),
        },
    )

    incident_count = min(len(templates), level + 1)
    incidents = tuple(
        _build_simulated_incident(
            sim_id=item["sim_id"],
            title=item["title"],
            disaster_type="Deprem",
            location=item["location"],
            latitude=item["latitude"],
            longitude=item["longitude"],
            affected_people=max(2, int(round(item["base_people"] * (0.65 + level * 0.45)))),
            severity=_severity_for_tier(level, item["tier"]),
            description=item["description"],
        )
        for item in templates[:incident_count]
    )

    impact_zones: list[ImpactZone] = [
        ImpactZone(
            zone_id=f"ZONE-EQ-{level}-1",
            name="Birincil sismik etki alanı (Bayraklı–Bornova)",
            location="İzmir / Bayraklı",
            latitude=38.4635,
            longitude=27.1690,
            radius_meters=1400 + level * 700,
            risk_level="Kritik" if level >= 3 else "Yüksek",
            color="#dc2626",
            summary=f"Simülasyon Mw {magnitude} merkez üssü çevresinde yüksek yapısal hasar riski.",
        ),
    ]
    if level >= 3:
        impact_zones.append(
            ImpactZone(
                zone_id=f"ZONE-EQ-{level}-2",
                name="İkincil yapısal denetim bölgesi (Konak–Kıyı)",
                location="İzmir / Konak",
                latitude=38.4205,
                longitude=27.1310,
                radius_meters=1000 + level * 450,
                risk_level="Yüksek" if level >= 4 else "Orta",
                color="#ea580c",
                summary="Artçı sarsıntı ve eski yapı stoğu nedeniyle kontrollü geçiş bölgesi.",
            )
        )

    extra_closed_edges: list[str] = []
    if level >= 3:
        extra_closed_edges.append("R-07")  # Şehitler ve Yeşildere Bağlantı Yolu
    if level >= 5:
        extra_closed_edges.append("R-01")  # Ankara Caddesi (alternatif O-30 üzerinden sağlanır)

    return _enrich_scenario_with_agents(
        scenario_id=f"SIM-DEPREM-S{level}",
        disaster_type="Deprem",
        intensity=level,
        title=f"İzmir Merkez Deprem Simülasyonu (Mw {magnitude} — {INTENSITY_LABELS[level]})",
        summary=(
            f"Bayraklı–Bornova hattında Mw {magnitude} büyüklüğünde senaryo depremi üretildi. "
            f"{len(incidents)} sentetik ihbar ve {len(impact_zones)} sismik etki alanı oluşturuldu."
        ),
        epicenter_name="İzmir / Bayraklı (Simülasyon Merkez Üssü)",
        epicenter_latitude=38.4635,
        epicenter_longitude=27.1690,
        incidents=incidents,
        impact_zones=tuple(impact_zones),
        extra_closed_edges=tuple(extra_closed_edges),
        safety_notes=(
            "Artçı sarsıntı riski nedeniyle hasarlı yapılara yetkili USAR ekibi olmadan giriş yapılmamalıdır.",
            "Kapalı yol segmentleri dışlanarak Dijkstra ile hesaplanan alternatif güvenli koridorlar insan onayına sunulur.",
        ),
    )


def generate_flood_scenario(intensity: int = 3) -> SimulationScenarioResult:
    """İzmir kuzey kıyı (Karşıyaka–Çiğli–Menemen) hattı için güvenli sel simülasyonu üretir."""
    level = _validate_intensity(intensity)
    rainfall_mm = 35 + level * 22

    templates: tuple[dict[str, Any], ...] = (
        {
            "sim_id": f"SIM-FL-{level}-01",
            "title": f"Karşıyaka sahil ve alt geçit hattında {rainfall_mm} mm yağış kaynaklı su baskını",
            "location": "İzmir / Karşıyaka",
            "latitude": 38.4590,
            "longitude": 27.1125,
            "base_people": 12,
            "tier": 1,
            "description": (
                f"Simülasyon (Sel {rainfall_mm} mm/3sa): Alt geçitte araç mahsur kalması ve "
                "zemin katlarda su tahliye ile kurtarma botu ihtiyacı."
            ),
        },
        {
            "sim_id": f"SIM-FL-{level}-02",
            "title": "Menemen tahliye kanalı taşması ve kırsal bağlantı kesintisi",
            "location": "İzmir / Menemen",
            "latitude": 38.6042,
            "longitude": 27.0725,
            "base_people": 8,
            "tier": 0,
            "description": (
                f"Simülasyon (Sel {rainfall_mm} mm/3sa): Dere yatağında debi yükselmesi, "
                "tarım ve yerleşim geçişlerinde su birikintisi."
            ),
        },
        {
            "sim_id": f"SIM-FL-{level}-03",
            "title": "Çiğli çevre yolu alt bağlantısında yoğun yüzey akışı",
            "location": "İzmir / Çiğli",
            "latitude": 38.4948,
            "longitude": 27.0640,
            "base_people": 9,
            "tier": 1,
            "description": (
                f"Simülasyon (Sel {rainfall_mm} mm/3sa): Yağmur suyu hattı taşması nedeniyle "
                "ulaşım yavaşlaması ve motopomp talebi."
            ),
        },
        {
            "sim_id": f"SIM-FL-{level}-04",
            "title": "Bayraklı kıyı kesiminde dere taşkını ve bodrum kat tahliyesi",
            "location": "İzmir / Bayraklı",
            "latitude": 38.4648,
            "longitude": 27.1630,
            "base_people": 10,
            "tier": 0,
            "description": (
                f"Simülasyon (Sel {rainfall_mm} mm/3sa): Kıyı kotunda su yükselmesi, "
                "yaşlı ve hareket kısıtlı vatandaşlar için tahliye desteği."
            ),
        },
        {
            "sim_id": f"SIM-FL-{level}-05",
            "title": "Konak sahil bulvarı deniz kabarması ve ulaşım riski",
            "location": "İzmir / Konak",
            "latitude": 38.4198,
            "longitude": 27.1275,
            "base_people": 6,
            "tier": 0,
            "description": (
                f"Simülasyon (Sel {rainfall_mm} mm/3sa): Kıyı bandında su birikimi nedeniyle "
                "kontrollü trafik yönlendirmesi öneriliyor."
            ),
        },
    )

    incident_count = min(len(templates), level + 1)
    incidents = tuple(
        _build_simulated_incident(
            sim_id=item["sim_id"],
            title=item["title"],
            disaster_type="Sel",
            location=item["location"],
            latitude=item["latitude"],
            longitude=item["longitude"],
            affected_people=max(2, int(round(item["base_people"] * (0.65 + level * 0.40)))),
            severity=_severity_for_tier(level, item["tier"]),
            description=item["description"],
        )
        for item in templates[:incident_count]
    )

    impact_zones: list[ImpactZone] = [
        ImpactZone(
            zone_id=f"ZONE-FL-{level}-1",
            name="Kuzey kıyı taşkın havzası (Karşıyaka–Çiğli)",
            location="İzmir / Karşıyaka",
            latitude=38.4690,
            longitude=27.0950,
            radius_meters=1500 + level * 650,
            risk_level="Kritik" if level >= 4 else "Yüksek",
            color="#2563eb",
            summary=f"Simülasyon {rainfall_mm} mm yağış altında alt geçit ve kıyı su baskını riski.",
        ),
    ]
    if level >= 3:
        impact_zones.append(
            ImpactZone(
                zone_id=f"ZONE-FL-{level}-2",
                name="Menemen taşkın kanalı yayılım bölgesi",
                location="İzmir / Menemen",
                latitude=38.6042,
                longitude=27.0725,
                radius_meters=1200 + level * 500,
                risk_level="Yüksek" if level >= 4 else "Orta",
                color="#0284c7",
                summary="Dere yatağı çevresinde su seviyesi artışı ve tarım yolu kesintisi.",
            )
        )

    extra_closed_edges: list[str] = []
    if level >= 4:
        extra_closed_edges.append("R-03")  # Anadolu Caddesi (Bayraklı–Karşıyaka) su baskını

    return _enrich_scenario_with_agents(
        scenario_id=f"SIM-SEL-S{level}",
        disaster_type="Sel",
        intensity=level,
        title=f"İzmir Kuzey Kıyı Sel Simülasyonu ({rainfall_mm} mm — {INTENSITY_LABELS[level]})",
        summary=(
            f"Karşıyaka–Çiğli–Menemen hattında {rainfall_mm} mm yoğun yağış senaryosu üretildi. "
            f"{len(incidents)} sentetik sel ihbarı ve {len(impact_zones)} taşkın etki alanı oluşturuldu."
        ),
        epicenter_name="İzmir / Karşıyaka (Simülasyon Taşkın Merkezi)",
        epicenter_latitude=38.4590,
        epicenter_longitude=27.1125,
        incidents=incidents,
        impact_zones=tuple(impact_zones),
        extra_closed_edges=tuple(extra_closed_edges),
        safety_notes=(
            "Su baskını görülen alt geçitler ve dere yatakları araç geçişine kapatılmalıdır.",
            "Yüksek debili motopomp ve şişme bot timi yönlendirmesi insan onayına sunulur.",
        ),
    )


def generate_fire_scenario(intensity: int = 3) -> SimulationScenarioResult:
    """İzmir güney/batı kırsal (Menderes–Urla–Gaziemir) hattı için güvenli yangın simülasyonu üretir."""
    level = _validate_intensity(intensity)
    wind_kmh = 20 + level * 11

    templates: tuple[dict[str, Any], ...] = (
        {
            "sim_id": f"SIM-FR-{level}-01",
            "title": f"Menderes orman sınırında {wind_kmh} km/sa rüzgâr etkili yangın ihbarı",
            "location": "İzmir / Menderes",
            "latitude": 38.2565,
            "longitude": 27.1355,
            "base_people": 13,
            "tier": 1,
            "description": (
                f"Simülasyon (Yangın, rüzgâr {wind_kmh} km/sa): Orman–yerleşim sınırında hızlı alev "
                "yayılımı, arazöz ve duman tahliye desteği gereksinimi."
            ),
        },
        {
            "sim_id": f"SIM-FR-{level}-02",
            "title": "Urla kırsal koridorunda makilik yangını ve duman yoğunluğu",
            "location": "İzmir / Urla",
            "latitude": 38.3210,
            "longitude": 26.7685,
            "base_people": 8,
            "tier": 0,
            "description": (
                f"Simülasyon (Yangın, rüzgâr {wind_kmh} km/sa): Kırsal yerleşim hattı yakınında "
                "güvenlik koridoru açma ve soğutma ekibi talebi."
            ),
        },
        {
            "sim_id": f"SIM-FR-{level}-03",
            "title": "Gaziemir güney koridorunda yoğun duman ve görüş mesafesi düşüşü",
            "location": "İzmir / Gaziemir",
            "latitude": 38.3250,
            "longitude": 27.1310,
            "base_people": 9,
            "tier": 1,
            "description": (
                f"Simülasyon (Yangın, rüzgâr {wind_kmh} km/sa): Duman inhalasyonu riski nedeniyle "
                "acil sağlık ve solunum destek ekibi ön hazırlığı."
            ),
        },
        {
            "sim_id": f"SIM-FR-{level}-04",
            "title": "Buca kırsal yamacında sıçrama kaynaklı ikincil alev noktası",
            "location": "İzmir / Buca",
            "latitude": 38.3855,
            "longitude": 27.1795,
            "base_people": 7,
            "tier": 0,
            "description": (
                f"Simülasyon (Yangın, rüzgâr {wind_kmh} km/sa): Kozalak/kıvılcım sıçramasıyla oluşan "
                "ikincil odak için hızlı müdahale aracı yönlendirmesi."
            ),
        },
        {
            "sim_id": f"SIM-FR-{level}-05",
            "title": "Kemalpaşa doğu kırsalında kuru ot ve bahçe hattı yangın riski",
            "location": "İzmir / Kemalpaşa",
            "latitude": 38.4245,
            "longitude": 27.4135,
            "base_people": 6,
            "tier": 0,
            "description": (
                f"Simülasyon (Yangın, rüzgâr {wind_kmh} km/sa): Rüzgâr yönü değişimine karşı "
                "önleyici soğutma ve su tankeri desteği."
            ),
        },
    )

    incident_count = min(len(templates), level + 1)
    incidents = tuple(
        _build_simulated_incident(
            sim_id=item["sim_id"],
            title=item["title"],
            disaster_type="Yangın",
            location=item["location"],
            latitude=item["latitude"],
            longitude=item["longitude"],
            affected_people=max(2, int(round(item["base_people"] * (0.65 + level * 0.42)))),
            severity=_severity_for_tier(level, item["tier"]),
            description=item["description"],
        )
        for item in templates[:incident_count]
    )

    impact_zones: list[ImpactZone] = [
        ImpactZone(
            zone_id=f"ZONE-FR-{level}-1",
            name="Menderes orman yangını aktif yayılım kuşağı",
            location="İzmir / Menderes",
            latitude=38.2565,
            longitude=27.1355,
            radius_meters=1600 + level * 750,
            risk_level="Kritik" if level >= 3 else "Yüksek",
            color="#ea580c",
            summary=f"Simülasyon {wind_kmh} km/sa rüzgâr altında aktif alev ve duman etki alanı.",
        ),
    ]
    if level >= 3:
        impact_zones.append(
            ImpactZone(
                zone_id=f"ZONE-FR-{level}-2",
                name="Urla kırsal duman ve sıçrama riski bölgesi",
                location="İzmir / Urla",
                latitude=38.3210,
                longitude=26.7685,
                radius_meters=1100 + level * 500,
                risk_level="Yüksek" if level >= 4 else "Orta",
                color="#d97706",
                summary="Kırsal hat boyunca düşük görüş mesafesi ve önleyici tahliye alanı.",
            )
        )

    extra_closed_edges: list[str] = []
    if level >= 2:
        extra_closed_edges.append("R-20")  # Seferihisar–Urla Güney Kırsal Yolu
    if level >= 4:
        extra_closed_edges.append("R-16")  # Akçay–Menderes (alternatif Buca R-17 üzerinden açık)

    return _enrich_scenario_with_agents(
        scenario_id=f"SIM-YANGIN-S{level}",
        disaster_type="Yangın",
        intensity=level,
        title=f"İzmir Güney Kırsal Yangın Simülasyonu ({wind_kmh} km/sa rüzgâr — {INTENSITY_LABELS[level]})",
        summary=(
            f"Menderes–Urla–Gaziemir hattında {wind_kmh} km/sa rüzgâr etkili yangın senaryosu üretildi. "
            f"{len(incidents)} sentetik yangın ihbarı ve {len(impact_zones)} yayılım etki alanı oluşturuldu."
        ),
        epicenter_name="İzmir / Menderes (Simülasyon Yangın Odağı)",
        epicenter_latitude=38.2565,
        epicenter_longitude=27.1355,
        incidents=incidents,
        impact_zones=tuple(impact_zones),
        extra_closed_edges=tuple(extra_closed_edges),
        safety_notes=(
            "Duman yoğunluğu ve rüzgâr yönü değişimine karşı kırsal yol segmentleri kapalı işaretlenmiştir.",
            "İtfaiye, arazöz ve duman inhalasyonu sağlık desteği yönlendirmeleri yetkili insan onayına sunulur.",
        ),
    )


def run_disaster_simulation(
    disaster_type: str,
    intensity: int = 3,
) -> SimulationScenarioResult:
    """Seçilen afet türü ve şiddetine göre ilgili simülasyon senaryosunu çalıştırır."""
    clean_type = str(disaster_type).strip()
    if clean_type == "Deprem":
        return generate_earthquake_scenario(intensity=intensity)
    if clean_type == "Sel":
        return generate_flood_scenario(intensity=intensity)
    if clean_type == "Yangın":
        return generate_fire_scenario(intensity=intensity)
    raise ValueError(
        f"Desteklenmeyen simülasyon türü: {disaster_type!r}. "
        f"Geçerli türler: {', '.join(SIMULATION_SCENARIO_TYPES)}"
    )
