"""AFETNET uçtan uca entegrasyon, boş veri ve kenar durum testleri (FAZ 13)."""

from __future__ import annotations

import pytest

from src.agents import (
    create_coordination_workflow,
    forecast_demand_and_trends,
    load_field_teams,
    load_resource_depots,
    load_road_network,
)
from src.db import (
    create_incident,
    get_dashboard_summary,
    get_incident_by_id,
    list_incidents,
    list_priority_incidents,
    update_incident_status,
)
from src.models import (
    classify_incidents_batch,
    enrich_incidents_with_risk,
    get_default_classifier,
)
from src.simulation import (
    build_operations_map,
    render_map_html,
    run_disaster_simulation,
)


def test_e2e_incident_to_langgraph_approval_and_map_pipeline(tmp_path) -> None:
    """İhbar kaydından sınıflandırma, risk, LangGraph insan onayına ve Folium haritaya tam akışı doğrular."""
    db_path = tmp_path / "e2e_afetnet.db"

    incident_id = create_incident(
        title="Bornova merkezde bina hasarı ve enkaz riski",
        disaster_type="Deprem",
        location="İzmir / Bornova",
        affected_people=26,
        severity="Kritik",
        description="Sarsıntı sonrası taşıyıcı kolonlarda çatlak, arama kurtarma ve sağlık desteği gerekli.",
        db_path=db_path,
    )

    priority_rows = list_priority_incidents(db_path=db_path)
    assert len(priority_rows) == 1

    model = get_default_classifier()
    enriched = enrich_incidents_with_risk(classify_incidents_batch(priority_rows, model=model))
    assert enriched[0]["predicted_disaster_type"] == "Deprem"
    assert enriched[0]["is_type_match"] is True
    assert enriched[0]["risk_score"] > 60.0

    runner = create_coordination_workflow()
    wf_started = runner.start_workflow(
        enriched[0],
        all_incidents=enriched,
        support_days=3,
        horizon_hours=24,
        optimization_mode="Güvenli Rota",
    )
    assert wf_started.awaiting_human_approval is True
    assert wf_started.workflow_status == "İnsan Onayı Bekliyor"
    assert wf_started.draft_plan.requires_human_approval is True

    wf_approved = runner.submit_human_decision(
        wf_started.thread_id,
        decision="Onayla",
        reviewer_name="FAZ 13 Test Koordinatörü",
        note="Uçtan uca doğrulama onayı.",
    )
    assert wf_approved.awaiting_human_approval is False
    assert wf_approved.workflow_status == "Onaylandı"

    assert update_incident_status(incident_id, "Onaylandı", db_path=db_path) is True
    updated = get_incident_by_id(incident_id, db_path=db_path)
    assert updated is not None
    assert updated["status"] == "Onaylandı"

    teams = load_field_teams()
    depots = load_resource_depots()
    nodes, segments = load_road_network()
    sim = run_disaster_simulation("Deprem", intensity=3)

    fmap, stats = build_operations_map(
        incidents=[updated],
        teams=teams,
        depots=depots,
        road_nodes=nodes,
        road_segments=segments,
        route_plan=wf_approved.route_plan,
        impact_zones=sim.impact_zones,
    )
    html = render_map_html(fmap)
    assert stats.incident_marker_count == 1
    assert stats.team_marker_count == len(teams)
    assert stats.depot_marker_count == len(depots)
    assert "leaflet" in html.lower()


def test_edge_case_non_classifiable_incident_text_falls_back_safely(tmp_path) -> None:
    """Yalnızca sayı/noktalama veya durak kelime içeren ihbarların toplu sınıflandırmayı çökertmediğini doğrular."""
    db_path = tmp_path / "edge_non_classifiable.db"

    create_incident(
        title="12345",
        disaster_type="Deprem",
        location="İzmir / Konak",
        affected_people=5,
        severity="Orta",
        description="--- ve ile bu ---",
        db_path=db_path,
    )

    rows = list_priority_incidents(db_path=db_path)
    enriched = enrich_incidents_with_risk(classify_incidents_batch(rows))
    assert len(enriched) == 1
    assert enriched[0]["predicted_disaster_type"] == "Belirsiz"
    assert enriched[0]["prediction_confidence"] == 0.0
    assert enriched[0]["is_type_match"] is False
    assert enriched[0]["top_terms"] == []
    assert 0.0 <= enriched[0]["risk_score"] <= 100.0


def test_edge_case_empty_database_and_empty_filters(tmp_path) -> None:
    """Boş veritabanı ve boş filtre listelerinde tüm sorgu, tahmin ve harita bileşenlerinin güvenli çalıştığını doğrular."""
    db_path = tmp_path / "edge_empty.db"

    summary_empty = get_dashboard_summary(db_path=db_path)
    assert summary_empty["all_incidents_count"] == 0
    assert summary_empty["total_incidents"] == 0
    assert summary_empty["average_risk_score"] is None

    summary_no_filters = get_dashboard_summary(
        db_path=db_path,
        disaster_types=[],
        severities=[],
    )
    assert summary_no_filters["total_incidents"] == 0
    assert list_priority_incidents(db_path=db_path, disaster_types=[], severities=[]) == []

    forecast = forecast_demand_and_trends([], horizon_hours=12)
    assert forecast.analyzed_incident_count == 0
    assert forecast.projected_peak_affected_people == 0

    teams = load_field_teams()
    depots = load_resource_depots()
    nodes, segments = load_road_network()
    fmap, stats = build_operations_map(
        incidents=[],
        teams=teams,
        depots=depots,
        road_nodes=nodes,
        road_segments=segments,
        active_layers=(),
    )
    assert stats.incident_marker_count == 0
    assert stats.team_marker_count == 0
    assert stats.depot_marker_count == 0
    assert isinstance(render_map_html(fmap), str)


def test_edge_case_db_validation_bounds_and_limits(tmp_path) -> None:
    """Veritabanı katmanında geçersiz koordinat, limit ve zaman aralığı değerlerinin reddedildiğini doğrular."""
    db_path = tmp_path / "edge_validation.db"

    with pytest.raises(ValueError, match="Enlem"):
        create_incident(
            title="Geçersiz enlem testi",
            disaster_type="Sel",
            location="İzmir / Konak",
            affected_people=1,
            severity="Düşük",
            description="Koordinat sınırı testi.",
            latitude=120.0,
            longitude=27.1,
            db_path=db_path,
        )

    with pytest.raises(ValueError, match="Boylam"):
        create_incident(
            title="Geçersiz boylam testi",
            disaster_type="Sel",
            location="İzmir / Konak",
            affected_people=1,
            severity="Düşük",
            description="Koordinat sınırı testi.",
            latitude=38.4,
            longitude=-200.0,
            db_path=db_path,
        )

    with pytest.raises(ValueError, match="limit"):
        list_incidents(db_path=db_path, limit=0)

    with pytest.raises(ValueError, match="limit"):
        list_priority_incidents(db_path=db_path, limit=-5)

    with pytest.raises(ValueError, match="Geçersiz zaman aralığı"):
        get_dashboard_summary(db_path=db_path, time_window="Son 1 yıl")
