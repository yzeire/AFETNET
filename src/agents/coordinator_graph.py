"""AFETNET çoklu ajan koordinasyonu – LangGraph iş akışı ve insan onay kapısı (FAZ 11).

Ekip koordinasyon (FAZ 07), kaynak yönetim (FAZ 08), rota hesaplama (FAZ 09),
tahmin (FAZ 10) ve denetim (FAZ 10) ajanlarını LangGraph `StateGraph` akışında
birleştirerek yetkili insan onayına sunulan taslak operasyon planı üretir.
"""

from __future__ import annotations

from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, replace
from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph

from src.agents.audit_agent import AuditReport, audit_agent_outputs
from src.agents.forecast_agent import ForecastReport, forecast_disaster_needs
from src.agents.resource_manager import (
    ResourceDepot,
    ResourcePlan,
    plan_resources_for_incident,
)
from src.agents.route_planner import (
    RoadNode,
    RoadSegment,
    RoutePlan,
    plan_route_for_incident,
)
from src.agents.team_coordinator import (
    FieldTeam,
    TeamRecommendation,
    recommend_team_for_incident,
)

APPROVAL_DECISIONS: tuple[str, ...] = (
    "Onay Bekliyor",
    "Onaylandı",
    "Revizyon İstendi",
)

COORDINATOR_GRAPH_LIMITATIONS: tuple[str, ...] = (
    "Simülasyon koordinasyon akışı: LangGraph iş akışı yalnızca örnek yerel veriler üzerinde çalışır; gerçek AFAD/112 sistemlerine veri göndermez.",
    "Zorunlu insan onayı: Plan durumu 'Onaylandı' olarak işaretlense dahi sistem hiçbir saha ekibini veya stoğu otomatik sevk etmez; yalnızca karar destek kaydı üretir.",
)


class OperationPlanState(TypedDict, total=False):
    """LangGraph çoklu ajan koordinasyon akışının paylaşımlı durum şeması."""

    incident: Mapping[str, Any]
    all_incidents: Sequence[Mapping[str, Any]]
    teams: Sequence[FieldTeam] | None
    depots: Sequence[ResourceDepot] | None
    road_nodes: Sequence[RoadNode] | None
    road_segments: Sequence[RoadSegment] | None
    support_days: int
    forecast_horizon_hours: int
    optimization_mode: str
    closed_edge_ids: Collection[str]
    human_decision: str
    human_note: str

    team_recommendation: TeamRecommendation
    resource_plan: ResourcePlan
    route_plan: RoutePlan
    forecast_report: ForecastReport
    audit_report: AuditReport
    execution_trace: list[str]
    approval_status: str
    ready_for_execution: bool
    plan_summary: str


@dataclass(frozen=True)
class CoordinatedOperationPlan:
    """LangGraph iş akışının ürettiği birleşik operasyon planı ve insan onay durumu."""

    incident_id: int | None
    incident_title: str
    disaster_type: str
    location: str
    team_recommendation: TeamRecommendation
    resource_plan: ResourcePlan
    route_plan: RoutePlan
    forecast_report: ForecastReport
    audit_report: AuditReport
    execution_trace: tuple[str, ...]
    approval_status: str
    human_note: str
    ready_for_execution: bool
    plan_summary: str
    limitations: tuple[str, ...]


def _team_node(state: OperationPlanState) -> dict[str, Any]:
    incident = state["incident"]
    teams = state.get("teams")
    recommendation = recommend_team_for_incident(incident, teams=teams)
    trace = list(state.get("execution_trace", []))
    primary_id = (
        recommendation.primary_team.team.team_id
        if recommendation.primary_team is not None
        else "YOK"
    )
    trace.append(f"1. Ekip Koordinasyon Ajanı → Ana ekip: {primary_id}")
    return {"team_recommendation": recommendation, "execution_trace": trace}


def _resource_node(state: OperationPlanState) -> dict[str, Any]:
    incident = state["incident"]
    depots = state.get("depots")
    support_days = int(state.get("support_days", 3))
    plan = plan_resources_for_incident(incident, depots=depots, support_days=support_days)
    trace = list(state.get("execution_trace", []))
    trace.append(
        f"2. Kaynak Yönetim Ajanı → Karşılama: %{plan.overall_coverage_pct:.1f} "
        f"({len(plan.shortage_items)} eksik)"
    )
    return {"resource_plan": plan, "execution_trace": trace}


def _route_node(state: OperationPlanState) -> dict[str, Any]:
    incident = state["incident"]
    team_rec = state.get("team_recommendation")
    origin_location = (
        team_rec.primary_team.team.base_location
        if team_rec is not None and team_rec.primary_team is not None
        else None
    )
    route_plan = plan_route_for_incident(
        incident,
        origin_location=origin_location,
        nodes=state.get("road_nodes"),
        segments=state.get("road_segments"),
        closed_edge_ids=state.get("closed_edge_ids", ()),
        optimization_mode=str(state.get("optimization_mode", "Güvenli Rota")),
    )
    trace = list(state.get("execution_trace", []))
    if route_plan.reachable and route_plan.primary_route is not None:
        route_note = f"~{route_plan.primary_route.total_minutes:.0f} dk ({route_plan.primary_route.total_distance_km:.1f} km)"
    else:
        route_note = "Ulaşılamıyor"
    trace.append(f"3. Rota Hesaplama Ajanı (Dijkstra) → {route_note}")
    return {"route_plan": route_plan, "execution_trace": trace}


def _forecast_node(state: OperationPlanState) -> dict[str, Any]:
    all_incidents = state.get("all_incidents")
    if not all_incidents:
        all_incidents = [state["incident"]]
    horizon = int(state.get("forecast_horizon_hours", 24))
    report = forecast_disaster_needs(all_incidents, horizon_hours=horizon)
    trace = list(state.get("execution_trace", []))
    trace.append(
        f"4. Tahmin Ajanı → +{report.horizon_hours}s yoğunluk: {report.overall_intensity} ({report.trend_direction})"
    )
    return {"forecast_report": report, "execution_trace": trace}


def _audit_node(state: OperationPlanState) -> dict[str, Any]:
    audit = audit_agent_outputs(
        state["incident"],
        team_recommendation=state.get("team_recommendation"),
        resource_plan=state.get("resource_plan"),
        route_plan=state.get("route_plan"),
        forecast_report=state.get("forecast_report"),
    )
    trace = list(state.get("execution_trace", []))
    trace.append(
        f"5. Denetim Ajanı → {audit.status} (Puan: {audit.consistency_score:.1f}/100)"
    )
    return {"audit_report": audit, "execution_trace": trace}


def _human_approval_gate_node(state: OperationPlanState) -> dict[str, Any]:
    decision = str(state.get("human_decision", "Onay Bekliyor")).strip()
    if decision not in APPROVAL_DECISIONS:
        decision = "Onay Bekliyor"

    audit = state["audit_report"]
    team_rec = state["team_recommendation"]
    res_plan = state["resource_plan"]
    route_plan = state["route_plan"]

    # Kritik çelişki varsa veya onay verilmemişse yürütmeye hazır sayılmaz
    ready = decision == "Onaylandı" and audit.status != "Kritik Çelişki"

    primary_team_name = (
        f"{team_rec.primary_team.team.name} ({team_rec.primary_team.team.team_id})"
        if team_rec.primary_team is not None
        else "Atanamadı"
    )
    route_summary = (
        f"~{route_plan.primary_route.total_minutes:.0f} dk / {route_plan.primary_route.total_distance_km:.1f} km"
        if route_plan.reachable and route_plan.primary_route is not None
        else "Açık karayolu yok"
    )
    plan_summary = (
        f"Ana Ekip: {primary_team_name} | "
        f"Kaynak Karşılama: %{res_plan.overall_coverage_pct:.1f} | "
        f"Rota: {route_summary} | "
        f"Denetim: {audit.status} ({audit.consistency_score:.1f}/100) | "
        f"İnsan Onayı: {decision}."
    )

    trace = list(state.get("execution_trace", []))
    trace.append(f"6. İnsan Onay Kapısı → Durum: {decision}")
    return {
        "approval_status": decision,
        "ready_for_execution": ready,
        "plan_summary": plan_summary,
        "execution_trace": trace,
    }


def build_coordination_graph():
    """Tüm uzman ajanları ve insan onay kapısını bağlayan LangGraph akışını derler."""
    graph = StateGraph(OperationPlanState)
    graph.add_node("team_agent", _team_node)
    graph.add_node("resource_agent", _resource_node)
    graph.add_node("route_agent", _route_node)
    graph.add_node("forecast_agent", _forecast_node)
    graph.add_node("audit_agent", _audit_node)
    graph.add_node("human_approval_gate", _human_approval_gate_node)

    graph.add_edge(START, "team_agent")
    graph.add_edge("team_agent", "resource_agent")
    graph.add_edge("resource_agent", "route_agent")
    graph.add_edge("route_agent", "forecast_agent")
    graph.add_edge("forecast_agent", "audit_agent")
    graph.add_edge("audit_agent", "human_approval_gate")
    graph.add_edge("human_approval_gate", END)

    return graph.compile()


def run_coordinated_operation_plan(
    incident: Mapping[str, Any],
    *,
    all_incidents: Sequence[Mapping[str, Any]] | None = None,
    teams: Sequence[FieldTeam] | None = None,
    depots: Sequence[ResourceDepot] | None = None,
    road_nodes: Sequence[RoadNode] | None = None,
    road_segments: Sequence[RoadSegment] | None = None,
    support_days: int = 3,
    forecast_horizon_hours: int = 24,
    optimization_mode: str = "Güvenli Rota",
    closed_edge_ids: Collection[str] = (),
    human_decision: str = "Onay Bekliyor",
    human_note: str = "",
) -> CoordinatedOperationPlan:
    """Seçili ihbar için LangGraph çoklu ajan iş akışını çalıştırır."""
    compiled = build_coordination_graph()
    initial_state: OperationPlanState = {
        "incident": incident,
        "all_incidents": all_incidents if all_incidents is not None else [incident],
        "teams": teams,
        "depots": depots,
        "road_nodes": road_nodes,
        "road_segments": road_segments,
        "support_days": support_days,
        "forecast_horizon_hours": forecast_horizon_hours,
        "optimization_mode": optimization_mode,
        "closed_edge_ids": closed_edge_ids,
        "human_decision": human_decision,
        "human_note": human_note,
        "execution_trace": [],
    }
    result = compiled.invoke(initial_state)

    raw_id = incident.get("id")
    incident_id = int(raw_id) if raw_id is not None else None
    return CoordinatedOperationPlan(
        incident_id=incident_id,
        incident_title=str(incident.get("title", "İsimsiz ihbar")).strip() or "İsimsiz ihbar",
        disaster_type=str(incident.get("disaster_type", "Deprem")).strip(),
        location=str(incident.get("location", "Belirtilmedi")).strip(),
        team_recommendation=result["team_recommendation"],
        resource_plan=result["resource_plan"],
        route_plan=result["route_plan"],
        forecast_report=result["forecast_report"],
        audit_report=result["audit_report"],
        execution_trace=tuple(result["execution_trace"]),
        approval_status=result["approval_status"],
        human_note=human_note.strip(),
        ready_for_execution=bool(result["ready_for_execution"]),
        plan_summary=result["plan_summary"],
        limitations=COORDINATOR_GRAPH_LIMITATIONS,
    )


def apply_human_approval_decision(
    plan: CoordinatedOperationPlan,
    *,
    decision: str,
    note: str = "",
) -> CoordinatedOperationPlan:
    """Mevcut taslak operasyon planına yetkili insan onay veya revizyon kararını uygular."""
    normalized = decision.strip()
    if normalized not in APPROVAL_DECISIONS:
        raise ValueError(f"Geçersiz insan onay kararı: {decision!r}")

    ready = normalized == "Onaylandı" and plan.audit_report.status != "Kritik Çelişki"
    updated_trace = (
        *plan.execution_trace,
        f"İnsan Kararı Güncellendi → {normalized}"
        + (f" ({note.strip()})" if note.strip() else ""),
    )
    updated_summary = (
        plan.plan_summary.rsplit("İnsan Onayı:", 1)[0] + f"İnsan Onayı: {normalized}."
    )
    return replace(
        plan,
        approval_status=normalized,
        human_note=note.strip(),
        ready_for_execution=ready,
        execution_trace=updated_trace,
        plan_summary=updated_summary,
    )
