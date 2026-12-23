"""FAZ 10 – Tutarlılık ve güvenlik denetim ajanı birim testleri."""

from __future__ import annotations

from dataclasses import replace

from src.agents import (
    AUDIT_AGENT_LIMITATIONS,
    AUDIT_OVERALL_STATUSES,
    ResourceDepot,
    audit_incident_plans,
    forecast_demand_and_trends,
    load_road_network,
    plan_resources_for_incident,
    plan_route_for_incident,
    recommend_team_for_incident,
    run_full_incident_audit,
)
from src.db import SAMPLE_SIMULATION_INCIDENTS


def _sample_incident() -> dict:
    return dict(SAMPLE_SIMULATION_INCIDENTS[0])


def test_run_full_incident_audit_returns_consistent_report() -> None:
    """Tam denetim akışının 4 uzman ajanı çalıştırıp geçerli AuditReport ürettiğini doğrular."""
    incident = _sample_incident()
    report, team_rec, res_plan, route_plan, forecast = run_full_incident_audit(
        incident,
        all_incidents=SAMPLE_SIMULATION_INCIDENTS,
        support_days=3,
    )

    assert report.incident_title == incident["title"]
    assert report.overall_status in AUDIT_OVERALL_STATUSES
    assert 0.0 <= report.consistency_score <= 100.0
    assert report.requires_human_approval is True
    assert report.limitations == AUDIT_AGENT_LIMITATIONS
    assert len(report.audited_agents) == 4
    assert team_rec.primary_team is not None
    assert res_plan.resource_needs
    assert route_plan.reachable is True
    assert forecast.analyzed_incident_count == len(SAMPLE_SIMULATION_INCIDENTS)

    codes = {f.check_code for f in report.findings}
    assert {"AUD-01", "AUD-02", "AUD-03", "AUD-04", "AUD-05"}.issubset(codes)


def test_audit_detects_human_approval_gate_violation() -> None:
    """Herhangi bir ajan çıktısında requires_human_approval=False varsa AUD-01 kritik bulgu üretir."""
    incident = _sample_incident()
    team_rec = replace(
        recommend_team_for_incident(incident),
        requires_human_approval=False,
    )
    res_plan = plan_resources_for_incident(incident, support_days=1)
    route_plan = plan_route_for_incident(incident)

    report = audit_incident_plans(
        incident,
        team_recommendation=team_rec,
        resource_plan=res_plan,
        route_plan=route_plan,
    )

    aud01 = next(f for f in report.findings if f.check_code == "AUD-01")
    assert aud01.severity == "Kritik"
    assert report.overall_status == "Revizyon Gerekli"
    assert report.critical_count >= 1


def test_audit_detects_cross_agent_incident_metadata_mismatch() -> None:
    """Ekip ve kaynak ajanlarının farklı afet türü/kişi sayısıyla çalıştırılmasını yakalar."""
    earthquake = dict(SAMPLE_SIMULATION_INCIDENTS[0])  # Deprem
    flood = dict(SAMPLE_SIMULATION_INCIDENTS[1])  # Sel

    team_rec = recommend_team_for_incident(earthquake)
    wrong_resource_plan = plan_resources_for_incident(flood, support_days=1)
    route_plan = plan_route_for_incident(earthquake)

    report = audit_incident_plans(
        earthquake,
        team_recommendation=team_rec,
        resource_plan=wrong_resource_plan,
        route_plan=route_plan,
    )

    aud02 = next(f for f in report.findings if f.check_code == "AUD-02")
    assert aud02.severity == "Kritik"
    assert "Kaynak Yönetim" in aud02.related_agents
    assert report.overall_status == "Revizyon Gerekli"


def test_audit_detects_unreachable_route_conflict_with_team_and_logistics() -> None:
    """Hedef bölgeye tüm yollar kapandığında AUD-03 ve AUD-06 kritik çelişkileri üretilir."""
    incident = {
        "title": "Urla izole yerleşim depremi",
        "disaster_type": "Deprem",
        "location": "İzmir / Urla",
        "affected_people": 12,
        "severity": "Yüksek",
        "description": "Arama-kurtarma gerekli, tüm kara bağlantıları kapalı.",
        "status": "Yeni",
    }
    nodes, segments = load_road_network()
    # Urla'ya bağlanan tüm kenarları kapat
    urla_edges = [s.edge_id for s in segments if "IZM-URLA" in (s.source, s.target)]

    report, _, _, route_plan, _ = run_full_incident_audit(
        incident,
        all_incidents=[incident],
        closed_edge_ids=urla_edges,
        nodes=nodes,
        segments=segments,
    )

    assert route_plan.reachable is False
    aud03 = next(f for f in report.findings if f.check_code == "AUD-03")
    aud06 = next(f for f in report.findings if f.check_code == "AUD-06")
    assert aud03.severity == "Kritik"
    assert aud06.severity == "Kritik"
    assert report.overall_status == "Revizyon Gerekli"


def test_audit_detects_resource_shortage_and_forecast_divergence() -> None:
    """Stok açığı ve tahmin–kaynak ayrışmasını yakaladığını doğrular."""
    small_incident = {
        "title": "Konak küçük su baskını",
        "disaster_type": "Sel",
        "location": "İzmir / Konak",
        "affected_people": 4,
        "severity": "Orta",
        "description": "Zemin katta su birikmesi.",
        "status": "Yeni",
    }
    tight_depots = (
        ResourceDepot(
            depot_id="DEP-TIGHT",
            name="Sınırlı Test Deposu",
            location="İzmir / Konak",
            latitude=38.4189,
            longitude=27.1287,
            status="Aktif",
            dispatch_minutes=10,
            stock={"su": 80, "gida": 40, "ilac": 10, "battaniye": 20},
        ),
    )

    # Tekil ihbar için stok yeterli, ancak tüm simülasyon ihbarlarının 24 saatlik tahmini stok açığı öngörür
    team_rec = recommend_team_for_incident(small_incident)
    res_plan = plan_resources_for_incident(small_incident, depots=tight_depots, support_days=1)
    route_plan = plan_route_for_incident(small_incident)
    forecast = forecast_demand_and_trends(
        SAMPLE_SIMULATION_INCIDENTS,
        horizon_hours=24,
        depots=tight_depots,
    )

    assert res_plan.has_shortage is False
    report = audit_incident_plans(
        small_incident,
        team_recommendation=team_rec,
        resource_plan=res_plan,
        route_plan=route_plan,
        forecast_report=forecast,
    )

    aud07 = next(f for f in report.findings if f.check_code == "AUD-07")
    assert aud07.severity == "Uyarı"
    assert "Tahmin Ajanı" in aud07.related_agents


def test_audit_flags_missing_core_agents_with_aud08() -> None:
    """Temel ajanlardan bazıları verilmediğinde AUD-08 kapsam uyarısı üretilir."""
    incident = _sample_incident()
    team_rec = recommend_team_for_incident(incident)

    report = audit_incident_plans(incident, team_recommendation=team_rec)
    aud08 = next(f for f in report.findings if f.check_code == "AUD-08")
    assert aud08.severity == "Uyarı"
    assert "Kaynak Yönetim (FAZ 08)" in aud08.related_agents
    assert "Rota Hesaplama (FAZ 09)" in aud08.related_agents
