"""FAZ 10 – Tahmin ve Denetim ajanları birim testleri."""

from src.agents.audit_agent import AUDIT_AGENT_LIMITATIONS, audit_agent_outputs
from src.agents.forecast_agent import (
    FORECAST_AGENT_LIMITATIONS,
    forecast_disaster_needs,
)
from src.agents.resource_manager import ResourceDepot, plan_resources_for_incident
from src.agents.route_planner import calculate_route, load_road_network, plan_route_for_incident
from src.agents.team_coordinator import recommend_team_for_incident


def _sample_incidents() -> list[dict]:
    return [
        {
            "id": 1,
            "title": "Bayraklı ağır yapısal hasar",
            "disaster_type": "Deprem",
            "location": "İzmir / Bayraklı",
            "affected_people": 45,
            "severity": "Kritik",
            "description": "Enkaz altında mahsur ve yaralı bildirimi var.",
            "status": "Yeni",
        },
        {
            "id": 2,
            "title": "Karşıyaka alt geçit taşkını",
            "disaster_type": "Sel",
            "location": "İzmir / Karşıyaka",
            "affected_people": 20,
            "severity": "Yüksek",
            "description": "Su baskını ve tahliye ihtiyacı mevcut.",
            "status": "İnceleniyor",
        },
        {
            "id": 3,
            "title": "Menderes orman kenarı yangını",
            "disaster_type": "Yangın",
            "location": "İzmir / Menderes",
            "affected_people": 12,
            "severity": "Orta",
            "description": "Rüzgârla yayılan duman ve alev ihbarı.",
            "status": "Yeni",
        },
    ]


def test_forecast_agent_empty_incidents_returns_safe_baseline() -> None:
    report = forecast_disaster_needs([], horizon_hours=24)
    assert report.total_active_incidents == 0
    assert report.overall_intensity == "Düşük"
    assert report.trend_direction == "Stabil"
    assert len(report.timeline) == 3  # 6, 12, 24
    assert report.limitations == FORECAST_AGENT_LIMITATIONS


def test_forecast_agent_projects_increasing_needs_over_horizon() -> None:
    report = forecast_disaster_needs(_sample_incidents(), horizon_hours=48)
    assert report.total_active_incidents == 3
    assert report.total_affected_people == 77
    assert len(report.timeline) == 4  # 6, 12, 24, 48
    assert report.timeline[0].projected_water_liters < report.timeline[-1].projected_water_liters
    assert report.timeline[0].projected_incidents <= report.timeline[-1].projected_incidents
    assert len(report.disaster_trends) == 3
    assert report.overall_intensity in {"Yüksek", "Kritik"}


def test_audit_agent_detects_consistent_plan_and_requires_human_approval() -> None:
    incident = _sample_incidents()[1]  # Sel, 20 kişi, Karşıyaka
    team_rec = recommend_team_for_incident(incident)
    res_plan = plan_resources_for_incident(incident, support_days=1)
    route_plan = plan_route_for_incident(incident)

    audit = audit_agent_outputs(
        incident,
        team_recommendation=team_rec,
        resource_plan=res_plan,
        route_plan=route_plan,
    )
    assert audit.human_approval_required is True
    assert audit.critical_count == 0
    assert audit.status in {"Uyumlu", "Revizyon Önerilir"}
    assert audit.consistency_score >= 60.0
    assert any(f.code == "HUMAN_APPROVAL_GATE" for f in audit.findings)
    assert audit.limitations == AUDIT_AGENT_LIMITATIONS


def test_audit_agent_flags_unreachable_route_and_resource_shortage_as_critical() -> None:
    incident = _sample_incidents()[0]
    team_rec = recommend_team_for_incident(incident)

    # Bilerek stoksuz depo ile eksik kaynak oluştur
    empty_depot = ResourceDepot(
        depot_id="DEP-EMPTY",
        name="Boş Test Deposu",
        location="İzmir / Konak",
        latitude=38.4189,
        longitude=27.1287,
        status="Aktif",
        dispatch_minutes=15,
        stock={"su": 0, "gida": 0, "ilac": 0, "battaniye": 0},
    )
    res_plan = plan_resources_for_incident(incident, depots=[empty_depot], support_days=3)

    # Tüm yolları kapatarak ulaşılamaz rota oluştur
    nodes, segments = load_road_network()
    all_edge_ids = [seg.edge_id for seg in segments]
    unreachable_route = calculate_route(
        origin_node_id="IZM-BORNOVA",
        destination_node_id="IZM-BAYRAKLI",
        nodes=nodes,
        segments=segments,
        closed_edge_ids=all_edge_ids,
    )
    forecast = forecast_disaster_needs(_sample_incidents(), horizon_hours=24)

    audit = audit_agent_outputs(
        incident,
        team_recommendation=team_rec,
        resource_plan=res_plan,
        route_plan=unreachable_route,
        forecast_report=forecast,
    )
    assert audit.status == "Kritik Çelişki"
    assert audit.critical_count >= 2
    codes = {f.code for f in audit.findings}
    assert "RESOURCE_SHORTAGE" in codes
    assert "ROUTE_UNREACHABLE" in codes
    assert "FORECAST_SUPPLY_RISK" in codes
