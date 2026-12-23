"""FAZ 11 – LangGraph çoklu ajan koordinasyonu ve insan onay kapısı testleri."""

import pytest

from src.agents import (
    APPROVAL_DECISIONS,
    apply_human_approval_decision,
    build_coordination_graph,
    load_road_network,
    run_coordinated_operation_plan,
)


def _sample_incident() -> dict:
    return {
        "id": 101,
        "title": "Bayraklı enkaz arama-kurtarma ihbarı",
        "disaster_type": "Deprem",
        "location": "İzmir / Bayraklı",
        "affected_people": 18,
        "severity": "Yüksek",
        "description": "Apartmanda yapısal hasar ve mahsur kalan vatandaş bildirimi.",
        "status": "Yeni",
    }


def test_langgraph_workflow_runs_all_six_nodes_in_order() -> None:
    graph = build_coordination_graph()
    assert graph is not None

    plan = run_coordinated_operation_plan(
        _sample_incident(),
        support_days=1,
        forecast_horizon_hours=24,
    )
    assert plan.incident_id == 101
    assert plan.approval_status == "Onay Bekliyor"
    assert plan.ready_for_execution is False
    assert len(plan.execution_trace) == 6
    assert plan.team_recommendation.primary_team is not None
    assert plan.resource_plan.overall_coverage_pct > 0
    assert plan.route_plan.reachable is True
    assert plan.forecast_report.total_active_incidents == 1
    assert plan.audit_report.human_approval_required is True


def test_human_approval_and_revision_transitions() -> None:
    plan = run_coordinated_operation_plan(_sample_incident(), support_days=1)
    assert plan.approval_status == "Onay Bekliyor"
    assert plan.ready_for_execution is False

    approved = apply_human_approval_decision(
        plan,
        decision="Onaylandı",
        note="Saha amiri teyidi alındı.",
    )
    assert approved.approval_status == "Onaylandı"
    assert approved.human_note == "Saha amiri teyidi alındı."
    assert approved.ready_for_execution is (approved.audit_report.status != "Kritik Çelişki")
    assert "İnsan Onayı: Onaylandı." in approved.plan_summary

    revised = apply_human_approval_decision(
        approved,
        decision="Revizyon İstendi",
        note="Ek su tankeri eklenmeli.",
    )
    assert revised.approval_status == "Revizyon İstendi"
    assert revised.ready_for_execution is False

    with pytest.raises(ValueError):
        apply_human_approval_decision(plan, decision="Geçersiz Karar")


def test_critical_audit_blocks_ready_for_execution_even_when_approved() -> None:
    _, segments = load_road_network()
    all_edges = [seg.edge_id for seg in segments]

    distant_incident = {
        "id": 102,
        "title": "Urla yapısal hasar ihbarı",
        "disaster_type": "Deprem",
        "location": "İzmir / Urla",
        "affected_people": 25,
        "severity": "Kritik",
        "description": "Enkaz altında mahsur kalanlar için acil destek gerekli.",
        "status": "Yeni",
    }

    plan = run_coordinated_operation_plan(
        distant_incident,
        closed_edge_ids=all_edges,
        human_decision="Onaylandı",
    )
    assert plan.audit_report.status == "Kritik Çelişki"
    assert plan.approval_status == "Onaylandı"
    assert plan.ready_for_execution is False
    assert set(APPROVAL_DECISIONS) == {"Onay Bekliyor", "Onaylandı", "Revizyon İstendi"}
