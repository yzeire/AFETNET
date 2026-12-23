"""AFETNET LangGraph çoklu ajan koordinasyonu ve insan onay akışı birim testleri (FAZ 11)."""

from __future__ import annotations

import pytest

from src.agents import (
    APPROVAL_DECISIONS,
    COORDINATOR_AGENT_LIMITATIONS,
    create_coordination_workflow,
)

SAMPLE_INCIDENTS = [
    {
        "id": 101,
        "title": "Bayraklı çok katlı bina ağır hasar ihbarı",
        "disaster_type": "Deprem",
        "severity": "Kritik",
        "location": "İzmir / Bayraklı",
        "affected_people": 32,
        "description": "Enkaz altında vatandaş şüphesi ve yoğun yapısal hasar bildirimi.",
    },
    {
        "id": 102,
        "title": "Karşıyaka alt geçit su baskını",
        "disaster_type": "Sel",
        "severity": "Yüksek",
        "location": "İzmir / Karşıyaka",
        "affected_people": 14,
        "description": "Sağanak sonrası alt geçitte araç mahsur kalması ve tahliye ihtiyacı.",
    },
]


def test_start_workflow_runs_all_agents_and_pauses_at_human_gate() -> None:
    """LangGraph akışının 5 uzman ajanı çalıştırıp insan onay kapısında durakladığını doğrular."""
    runner = create_coordination_workflow()
    result = runner.start_workflow(
        SAMPLE_INCIDENTS[0],
        all_incidents=SAMPLE_INCIDENTS,
        support_days=3,
        horizon_hours=24,
        optimization_mode="Güvenli Rota",
    )

    assert result.awaiting_human_approval is True
    assert result.workflow_status == "İnsan Onayı Bekliyor"
    assert result.requires_human_approval is True
    assert result.final_decision is None
    assert result.interrupt_payload is not None
    assert result.interrupt_payload["allowed_decisions"] == list(APPROVAL_DECISIONS)

    # Tüm uzman ajan çıktıları üretilmiş olmalı
    assert result.team_recommendation is not None
    assert result.resource_plan is not None
    assert result.route_plan is not None
    assert result.forecast_report is not None
    assert result.audit_report is not None

    # Düğüm yürütme sırası kontrolü
    node_sequence = [step.node_name for step in result.execution_trace]
    assert node_sequence == [
        "prepare_incident",
        "team_agent",
        "resource_agent",
        "route_agent",
        "forecast_agent",
        "audit_agent",
        "compose_plan",
    ]
    assert result.draft_plan.revision_count == 0
    assert result.draft_plan.incident_id == 101
    assert len(result.draft_plan.action_checklist) >= 5
    assert result.limitations == COORDINATOR_AGENT_LIMITATIONS


def test_human_approval_finalizes_plan_and_blocks_duplicate_decision() -> None:
    """Onayla kararının akışı sonlandırdığını ve tamamlanmış oturuma tekrar karar verilmesini engellediğini doğrular."""
    runner = create_coordination_workflow()
    started = runner.start_workflow(SAMPLE_INCIDENTS[0], all_incidents=SAMPLE_INCIDENTS)

    approved = runner.submit_human_decision(
        started.thread_id,
        decision="Onayla",
        reviewer_name="Dr. Ayşe Kaya",
        note="Ekip ve rota planı uygun bulundu.",
    )

    assert approved.awaiting_human_approval is False
    assert approved.workflow_status == "Onaylandı"
    assert approved.final_decision is not None
    assert approved.final_decision.decision == "Onayla"
    assert approved.final_decision.reviewer_name == "Dr. Ayşe Kaya"
    assert approved.final_decision.note == "Ekip ve rota planı uygun bulundu."
    assert len(approved.decision_history) == 1
    assert approved.execution_trace[-2].node_name == "human_approval_gate"
    assert approved.execution_trace[-1].node_name == "finalize_plan"

    with pytest.raises(ValueError, match="zaten tamamlanmış"):
        runner.submit_human_decision(started.thread_id, decision="Onayla")


def test_human_revision_loops_back_with_updated_parameters_then_approves() -> None:
    """Revizyon İste kararının güncel parametrelerle uzman ajanları yeniden çalıştırdığını doğrular."""
    runner = create_coordination_workflow()
    started = runner.start_workflow(
        SAMPLE_INCIDENTS[0],
        all_incidents=SAMPLE_INCIDENTS,
        support_days=3,
        optimization_mode="Güvenli Rota",
    )

    revised = runner.submit_human_decision(
        started.thread_id,
        decision="Revizyon İste",
        reviewer_name="Koordinatör Mehmet",
        note="Destek süresini 5 güne çıkarıp en kısa mesafe ile yeniden hesaplayın.",
        support_days=5,
        optimization_mode="En Kısa Mesafe",
    )

    assert revised.awaiting_human_approval is True
    assert revised.workflow_status == "Revizyon Sonrası Onay Bekliyor"
    assert revised.draft_plan.revision_count == 1
    assert revised.draft_plan.support_days == 5
    assert revised.draft_plan.optimization_mode == "En Kısa Mesafe"
    assert len(revised.decision_history) == 1
    assert revised.decision_history[0].decision == "Revizyon İste"

    # İkinci turda onay verildiğinde akış tamamlanmalı
    approved = runner.submit_human_decision(
        started.thread_id,
        decision="Onayla",
        reviewer_name="Koordinatör Mehmet",
        note="Revize taslak onaylandı.",
    )
    assert approved.awaiting_human_approval is False
    assert approved.workflow_status == "Onaylandı"
    assert len(approved.decision_history) == 2
    assert approved.final_decision is not None
    assert approved.final_decision.revision_round == 1


def test_human_rejection_finalizes_plan_as_rejected() -> None:
    """Reddet kararının planı yürürlüğe almadan Reddedildi olarak sonlandırdığını doğrular."""
    runner = create_coordination_workflow()
    started = runner.start_workflow(SAMPLE_INCIDENTS[1], all_incidents=SAMPLE_INCIDENTS)

    rejected = runner.submit_human_decision(
        started.thread_id,
        decision="Reddet",
        reviewer_name="Operasyon Amiri",
        note="Saha doğrulaması tamamlanmadan plan onaylanamaz.",
    )

    assert rejected.awaiting_human_approval is False
    assert rejected.workflow_status == "Reddedildi"
    assert rejected.final_decision is not None
    assert rejected.final_decision.decision == "Reddet"
    assert rejected.execution_trace[-1].node_name == "finalize_plan"


def test_invalid_inputs_and_unknown_thread_raise_value_error() -> None:
    """Geçersiz parametrelerin ve bilinmeyen oturum kimliğinin ValueError ürettiğini doğrular."""
    runner = create_coordination_workflow()

    with pytest.raises(ValueError, match="support_days"):
        runner.start_workflow(SAMPLE_INCIDENTS[0], support_days=0)

    with pytest.raises(ValueError, match="horizon_hours"):
        runner.start_workflow(SAMPLE_INCIDENTS[0], horizon_hours=2)

    with pytest.raises(ValueError, match="optimizasyon modu"):
        runner.start_workflow(SAMPLE_INCIDENTS[0], optimization_mode="Bilinmeyen Mod")

    with pytest.raises(ValueError, match="Geçersiz insan onayı kararı"):
        runner.submit_human_decision("nonexistent-thread", decision="Otomatik Uygula")

    with pytest.raises(ValueError, match="oturumu bulunamadı"):
        runner.submit_human_decision("nonexistent-thread", decision="Onayla")


def test_graph_mermaid_diagram_contains_expected_nodes() -> None:
    """Derlenen LangGraph akışının Mermaid çıktısının tüm temel düğümleri içerdiğini doğrular."""
    runner = create_coordination_workflow()
    mermaid_text = runner.get_graph_mermaid()

    for expected_node in (
        "prepare_incident",
        "team_agent",
        "resource_agent",
        "route_agent",
        "forecast_agent",
        "audit_agent",
        "compose_plan",
        "human_approval_gate",
        "finalize_plan",
    ):
        assert expected_node in mermaid_text
