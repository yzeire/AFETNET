"""AFETNET LangGraph tabanlı çoklu ajan koordinasyonu ve insan onay akışı (FAZ 11).

Ekip koordinasyon (FAZ 07), kaynak yönetim (FAZ 08), Dijkstra rota hesaplama (FAZ 09),
ihtiyaç/eğilim tahmini (FAZ 10) ve tutarlılık denetim (FAZ 10) ajanlarını bir LangGraph
`StateGraph` iş akışında birleştirir ve üretilen operasyon planını `interrupt()` tabanlı
zorunlu insan onay kapısına sunar.
"""

from __future__ import annotations

from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Literal, TypedDict
from uuid import uuid4

from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt

from src.agents.audit_agent import AuditReport, audit_incident_plans
from src.agents.demand_forecaster import DemandForecastReport, forecast_demand_and_trends
from src.agents.resource_manager import (
    ResourceDepot,
    ResourcePlan,
    load_resource_depots,
    plan_resources_for_incident,
)
from src.agents.route_planner import (
    OPTIMIZATION_MODES,
    RoadNode,
    RoadSegment,
    RoutePlan,
    load_road_network,
    plan_route_for_incident,
)
from src.agents.team_coordinator import (
    FieldTeam,
    TeamRecommendation,
    load_field_teams,
    recommend_team_for_incident,
)

APPROVAL_DECISIONS: tuple[str, ...] = ("Onayla", "Revizyon İste", "Reddet")

WORKFLOW_STATUSES: tuple[str, ...] = (
    "İnsan Onayı Bekliyor",
    "Revizyon Sonrası Onay Bekliyor",
    "Onaylandı",
    "Reddedildi",
)

COORDINATOR_AGENT_LIMITATIONS: tuple[str, ...] = (
    "Simülasyon koordinasyonu: LangGraph akışı yalnızca AFETNET içindeki örnek veri setleri ve kural/ML tabanlı uzman ajanları orkestre eder; gerçek saha birimlerine komut göndermez.",
    "Oturum içi kontrol noktası (MemorySaver): İnsan onay akışındaki bekleme durumu bellek içi checkpoint ile tutulur; uygulama yeniden başlatıldığında bekleyen oturumlar sıfırlanır.",
    "İnsan onayı nihaidir: 'Onayla' kararı operasyon taslağını karar destek kaydı olarak onaylar ancak otomatik kurtarma, sevkiyat veya stok düşümü gerçekleştirmez.",
)


@dataclass(frozen=True)
class CoordinationStepTrace:
    """LangGraph iş akışında çalışan tek bir düğümün iz kaydı."""

    step_order: int
    node_name: str
    agent_label: str
    status: str
    summary: str


@dataclass(frozen=True)
class HumanDecisionRecord:
    """Yetkili insan karar vericinin onay / revizyon / ret kayıt özeti."""

    decision: str
    reviewer_name: str
    note: str
    revision_round: int
    decided_at: str
    applied_parameters: dict[str, Any]


@dataclass(frozen=True)
class OperationalDraftPlan:
    """Tüm uzman ajan çıktılarının birleştirildiği operasyon taslağı."""

    incident_id: int | None
    incident_title: str
    disaster_type: str
    severity: str
    location: str
    affected_people: int
    risk_score: float
    priority_code: str
    support_days: int
    horizon_hours: int
    optimization_mode: str
    closed_edge_ids: tuple[str, ...]
    primary_team_summary: str
    support_teams_summary: str
    resource_coverage_pct: float
    resource_shortage_count: int
    resource_summary: str
    route_reachable: bool
    route_summary: str
    route_minutes: float | None
    route_distance_km: float | None
    forecast_trend_direction: str
    forecast_peak_window: str
    forecast_summary: str
    audit_status: str
    audit_consistency_score: float
    audit_critical_count: int
    audit_warning_count: int
    audit_summary: str
    action_checklist: tuple[str, ...]
    executive_summary: str
    revision_count: int
    requires_human_approval: bool = True


@dataclass(frozen=True)
class CoordinationWorkflowResult:
    """LangGraph koordinasyon akışının güncel veya tamamlanmış sonucu."""

    thread_id: str
    workflow_status: str
    awaiting_human_approval: bool
    interrupt_payload: dict[str, Any] | None
    draft_plan: OperationalDraftPlan
    execution_trace: tuple[CoordinationStepTrace, ...]
    decision_history: tuple[HumanDecisionRecord, ...]
    final_decision: HumanDecisionRecord | None
    team_recommendation: TeamRecommendation | None
    resource_plan: ResourcePlan | None
    route_plan: RoutePlan | None
    forecast_report: DemandForecastReport | None
    audit_report: AuditReport | None
    limitations: tuple[str, ...]
    requires_human_approval: bool = True


class CoordinationGraphState(TypedDict):
    """LangGraph StateGraph durum şeması (JSON/msgpack serileştirilebilir)."""

    thread_id: str
    incident: dict[str, Any]
    all_incidents: list[dict[str, Any]]
    support_days: int
    horizon_hours: int
    optimization_mode: str
    closed_edge_ids: list[str]
    revision_count: int
    team_summary: dict[str, Any]
    resource_summary: dict[str, Any]
    route_summary: dict[str, Any]
    forecast_summary: dict[str, Any]
    audit_summary: dict[str, Any]
    draft_plan: dict[str, Any]
    execution_trace: list[dict[str, Any]]
    decision_history: list[dict[str, Any]]
    last_decision: dict[str, Any] | None
    approval_status: str
    workflow_status: str


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")


def _append_trace(
    existing_trace: Sequence[dict[str, Any]],
    *,
    node_name: str,
    agent_label: str,
    status: str,
    summary: str,
) -> list[dict[str, Any]]:
    next_trace = list(existing_trace)
    next_trace.append(
        {
            "step_order": len(next_trace) + 1,
            "node_name": node_name,
            "agent_label": agent_label,
            "status": status,
            "summary": summary,
        }
    )
    return next_trace


class CoordinationWorkflowRunner:
    """LangGraph StateGraph üzerinde çoklu ajan koordinasyonu ve insan onay kapısını yönetir."""

    def __init__(
        self,
        *,
        teams: Sequence[FieldTeam] | None = None,
        depots: Sequence[ResourceDepot] | None = None,
        nodes: Sequence[RoadNode] | None = None,
        segments: Sequence[RoadSegment] | None = None,
    ) -> None:
        self._teams: tuple[FieldTeam, ...] = tuple(teams) if teams is not None else load_field_teams()
        self._depots: tuple[ResourceDepot, ...] = (
            tuple(depots) if depots is not None else load_resource_depots()
        )
        if nodes is None or segments is None:
            loaded_nodes, loaded_segments = load_road_network()
            self._nodes: tuple[RoadNode, ...] = tuple(nodes) if nodes is not None else loaded_nodes
            self._segments: tuple[RoadSegment, ...] = (
                tuple(segments) if segments is not None else loaded_segments
            )
        else:
            self._nodes = tuple(nodes)
            self._segments = tuple(segments)

        self._checkpointer = MemorySaver()
        self._artifacts_by_thread: dict[str, dict[str, Any]] = {}
        self._graph = self._build_graph()

    def _build_graph(self) -> Any:
        builder = StateGraph(CoordinationGraphState)

        builder.add_node("prepare_incident", self._prepare_incident_node)
        builder.add_node("team_agent", self._team_agent_node)
        builder.add_node("resource_agent", self._resource_agent_node)
        builder.add_node("route_agent", self._route_agent_node)
        builder.add_node("forecast_agent", self._forecast_agent_node)
        builder.add_node("audit_agent", self._audit_agent_node)
        builder.add_node("compose_plan", self._compose_plan_node)
        builder.add_node("human_approval_gate", self._human_approval_gate_node)
        builder.add_node("finalize_plan", self._finalize_plan_node)

        builder.add_edge(START, "prepare_incident")
        builder.add_edge("prepare_incident", "team_agent")
        builder.add_edge("team_agent", "resource_agent")
        builder.add_edge("resource_agent", "route_agent")
        builder.add_edge("route_agent", "forecast_agent")
        builder.add_edge("forecast_agent", "audit_agent")
        builder.add_edge("audit_agent", "compose_plan")
        builder.add_edge("compose_plan", "human_approval_gate")
        builder.add_conditional_edges(
            "human_approval_gate",
            self._route_after_human_gate,
            {
                "revise": "team_agent",
                "finalize": "finalize_plan",
            },
        )
        builder.add_edge("finalize_plan", END)

        return builder.compile(checkpointer=self._checkpointer)

    def get_graph_mermaid(self) -> str:
        """Derlenmiş LangGraph düğüm/kenar yapısını Mermaid metni olarak döndürür."""
        return str(self._graph.get_graph().draw_mermaid())

    def _prepare_incident_node(self, state: CoordinationGraphState) -> dict[str, Any]:
        inc = dict(state["incident"])
        title = str(inc.get("title", "İsimsiz İhbar")).strip() or "İsimsiz İhbar"
        disaster_type = str(inc.get("disaster_type", "Deprem"))
        location = str(inc.get("location", "Belirtilmedi"))
        affected_people = max(0, int(inc.get("affected_people", 0) or 0))

        self._artifacts_by_thread.setdefault(state["thread_id"], {})

        trace = _append_trace(
            state.get("execution_trace", []),
            node_name="prepare_incident",
            agent_label="Koordinatör Giriş (FAZ 11)",
            status="Tamamlandı",
            summary=f"'{title}' ({disaster_type}, {location}, {affected_people} kişi) için çoklu ajan akışı başlatıldı.",
        )
        return {
            "incident": inc,
            "execution_trace": trace,
        }

    def _team_agent_node(self, state: CoordinationGraphState) -> dict[str, Any]:
        recommendation = recommend_team_for_incident(
            state["incident"],
            teams=self._teams,
        )
        self._artifacts_by_thread.setdefault(state["thread_id"], {})[
            "team_recommendation"
        ] = recommendation

        primary = recommendation.primary_team
        if primary is not None:
            primary_summary = (
                f"{primary.team.name} ({primary.team.team_id}, {primary.team.team_type}, "
                f"uygunluk {primary.match_score:.1f}/100, ETA ~{primary.estimated_eta_minutes} dk)"
            )
            primary_base = primary.team.base_location
        else:
            primary_summary = "Uygun ana ekip bulunamadı"
            primary_base = ""

        support_names = [f"{s.team.name} ({s.team.team_type})" for s in recommendation.support_teams]
        support_summary = ", ".join(support_names) if support_names else "Ek destek ekibi önerilmedi"

        team_dict = {
            "primary_summary": primary_summary,
            "primary_base_location": primary_base,
            "support_summary": support_summary,
            "risk_score": recommendation.risk_score,
            "priority_code": recommendation.priority_code,
            "summary_rationale": recommendation.summary_rationale,
        }
        trace = _append_trace(
            state.get("execution_trace", []),
            node_name="team_agent",
            agent_label="Ekip Koordinasyon Ajanı (FAZ 07)",
            status="Tamamlandı",
            summary=primary_summary,
        )
        return {
            "team_summary": team_dict,
            "execution_trace": trace,
        }

    def _resource_agent_node(self, state: CoordinationGraphState) -> dict[str, Any]:
        resource_plan = plan_resources_for_incident(
            state["incident"],
            depots=self._depots,
            support_days=int(state["support_days"]),
        )
        self._artifacts_by_thread.setdefault(state["thread_id"], {})[
            "resource_plan"
        ] = resource_plan

        res_dict = {
            "overall_coverage_pct": resource_plan.overall_coverage_pct,
            "shortage_count": len(resource_plan.shortage_items),
            "has_shortage": resource_plan.has_shortage,
            "allocation_count": len(resource_plan.allocations),
            "summary_rationale": resource_plan.summary_rationale,
        }
        status = "Uyarı" if resource_plan.has_shortage else "Tamamlandı"
        trace = _append_trace(
            state.get("execution_trace", []),
            node_name="resource_agent",
            agent_label="Kaynak Yönetim Ajanı (FAZ 08)",
            status=status,
            summary=(
                f"{state['support_days']} günlük plan: %{resource_plan.overall_coverage_pct:.1f} karşılama, "
                f"{len(resource_plan.shortage_items)} eksik kalem, {len(resource_plan.allocations)} depo tahsisi."
            ),
        )
        return {
            "resource_summary": res_dict,
            "execution_trace": trace,
        }

    def _route_agent_node(self, state: CoordinationGraphState) -> dict[str, Any]:
        origin_location = str(state.get("team_summary", {}).get("primary_base_location", ""))
        route_plan = plan_route_for_incident(
            state["incident"],
            origin_location=origin_location or None,
            nodes=self._nodes,
            segments=self._segments,
            closed_edge_ids=state.get("closed_edge_ids", []),
            optimization_mode=str(state["optimization_mode"]),
        )
        self._artifacts_by_thread.setdefault(state["thread_id"], {})["route_plan"] = route_plan

        if route_plan.reachable and route_plan.primary_route is not None:
            pr = route_plan.primary_route
            route_text = (
                f"{route_plan.origin_name} → {route_plan.destination_name}: "
                f"~{pr.total_minutes:.0f} dk ({pr.total_distance_km:.1f} km, "
                f"{len(route_plan.alternative_routes)} alternatif, {len(route_plan.excluded_edges)} kapalı yol dışlandı)"
            )
            route_minutes: float | None = pr.total_minutes
            route_distance: float | None = pr.total_distance_km
            status = "Tamamlandı"
        else:
            route_text = (
                f"{route_plan.origin_name} → {route_plan.destination_name}: "
                f"Açık karayolu rotası bulunamadı ({len(route_plan.excluded_edges)} kapalı yol)"
            )
            route_minutes = None
            route_distance = None
            status = "Kritik"

        route_dict = {
            "reachable": route_plan.reachable,
            "summary": route_text,
            "total_minutes": route_minutes,
            "total_distance_km": route_distance,
            "excluded_edge_count": len(route_plan.excluded_edges),
            "summary_rationale": route_plan.summary_rationale,
        }
        trace = _append_trace(
            state.get("execution_trace", []),
            node_name="route_agent",
            agent_label="Rota Hesaplama Ajanı (FAZ 09)",
            status=status,
            summary=route_text,
        )
        return {
            "route_summary": route_dict,
            "execution_trace": trace,
        }

    def _forecast_agent_node(self, state: CoordinationGraphState) -> dict[str, Any]:
        incidents_for_forecast = state.get("all_incidents") or [state["incident"]]
        forecast_report = forecast_demand_and_trends(
            incidents_for_forecast,
            horizon_hours=int(state["horizon_hours"]),
            depots=self._depots,
            teams=self._teams,
        )
        self._artifacts_by_thread.setdefault(state["thread_id"], {})[
            "forecast_report"
        ] = forecast_report

        fc_dict = {
            "overall_trend_direction": forecast_report.overall_trend_direction,
            "peak_window_label": forecast_report.peak_window_label,
            "overall_intensity_index": forecast_report.overall_intensity_index,
            "summary_rationale": forecast_report.summary_rationale,
        }
        trace = _append_trace(
            state.get("execution_trace", []),
            node_name="forecast_agent",
            agent_label="Tahmin Ajanı (FAZ 10)",
            status="Tamamlandı",
            summary=(
                f"{state['horizon_hours']} saatlik eğilim: {forecast_report.overall_trend_direction}, "
                f"tepe pencere {forecast_report.peak_window_label} "
                f"(indeks {forecast_report.overall_intensity_index:.1f}/100)."
            ),
        )
        return {
            "forecast_summary": fc_dict,
            "execution_trace": trace,
        }

    def _audit_agent_node(self, state: CoordinationGraphState) -> dict[str, Any]:
        artifacts = self._artifacts_by_thread.setdefault(state["thread_id"], {})
        audit_report = audit_incident_plans(
            state["incident"],
            team_recommendation=artifacts.get("team_recommendation"),
            resource_plan=artifacts.get("resource_plan"),
            route_plan=artifacts.get("route_plan"),
            forecast_report=artifacts.get("forecast_report"),
        )
        artifacts["audit_report"] = audit_report

        audit_dict = {
            "overall_status": audit_report.overall_status,
            "consistency_score": audit_report.consistency_score,
            "critical_count": audit_report.critical_count,
            "warning_count": audit_report.warning_count,
            "summary_rationale": audit_report.summary_rationale,
        }
        status = (
            "Kritik"
            if audit_report.critical_count > 0
            else ("Uyarı" if audit_report.warning_count > 0 else "Tamamlandı")
        )
        trace = _append_trace(
            state.get("execution_trace", []),
            node_name="audit_agent",
            agent_label="Denetim Ajanı (FAZ 10)",
            status=status,
            summary=(
                f"Denetim sonucu: {audit_report.overall_status} "
                f"(Tutarlılık {audit_report.consistency_score:.1f}/100, "
                f"{audit_report.critical_count} kritik, {audit_report.warning_count} uyarı)."
            ),
        )
        return {
            "audit_summary": audit_dict,
            "execution_trace": trace,
        }

    def _compose_plan_node(self, state: CoordinationGraphState) -> dict[str, Any]:
        inc = state["incident"]
        team_sum = state["team_summary"]
        res_sum = state["resource_summary"]
        route_sum = state["route_summary"]
        fc_sum = state["forecast_summary"]
        aud_sum = state["audit_summary"]

        revision_count = int(state.get("revision_count", 0))
        inc_id = inc.get("id")
        parsed_id = int(inc_id) if inc_id is not None else None
        inc_title = str(inc.get("title", "İsimsiz İhbar")).strip() or "İsimsiz İhbar"
        disaster_type = str(inc.get("disaster_type", "Deprem"))
        severity = str(inc.get("severity", "Orta"))
        location = str(inc.get("location", "Belirtilmedi"))
        affected_people = max(0, int(inc.get("affected_people", 0) or 0))

        checklist: list[str] = [
            f"Ekip görevlendirme önerisi: {team_sum['primary_summary']}.",
            f"Kaynak tahsis taslağı ({state['support_days']} gün): %{res_sum['overall_coverage_pct']:.1f} karşılama, {res_sum['shortage_count']} eksik kalem.",
            f"Ulaşım güzergâhı ({state['optimization_mode']}): {route_sum['summary']}.",
            f"Kısa vadeli yoğunluk ({state['horizon_hours']} saat): {fc_sum['overall_trend_direction']} (tepe pencere: {fc_sum['peak_window_label']}).",
            f"Çapraz denetim değerlendirmesi: {aud_sum['overall_status']} (puan {aud_sum['consistency_score']:.1f}/100).",
            "Zorunlu insan onayı: Yetkili karar verici onayı olmadan hiçbir saha sevkiyatı başlatılmaz.",
        ]

        executive_summary = (
            f"'{inc_title}' ({disaster_type} · {severity} · {location}) ihbarı için 5 uzman ajanın çıktıları "
            f"LangGraph koordinasyon akışında birleştirildi (revizyon #{revision_count}). "
            f"Denetim durumu '{aud_sum['overall_status']}' ({aud_sum['consistency_score']:.1f}/100); "
            "plan yetkili insan onay kapısında beklemektedir."
        )

        draft_dict = {
            "incident_id": parsed_id,
            "incident_title": inc_title,
            "disaster_type": disaster_type,
            "severity": severity,
            "location": location,
            "affected_people": affected_people,
            "risk_score": float(team_sum["risk_score"]),
            "priority_code": str(team_sum["priority_code"]),
            "support_days": int(state["support_days"]),
            "horizon_hours": int(state["horizon_hours"]),
            "optimization_mode": str(state["optimization_mode"]),
            "closed_edge_ids": list(state.get("closed_edge_ids", [])),
            "primary_team_summary": str(team_sum["primary_summary"]),
            "support_teams_summary": str(team_sum["support_summary"]),
            "resource_coverage_pct": float(res_sum["overall_coverage_pct"]),
            "resource_shortage_count": int(res_sum["shortage_count"]),
            "resource_summary": str(res_sum["summary_rationale"]),
            "route_reachable": bool(route_sum["reachable"]),
            "route_summary": str(route_sum["summary"]),
            "route_minutes": route_sum["total_minutes"],
            "route_distance_km": route_sum["total_distance_km"],
            "forecast_trend_direction": str(fc_sum["overall_trend_direction"]),
            "forecast_peak_window": str(fc_sum["peak_window_label"]),
            "forecast_summary": str(fc_sum["summary_rationale"]),
            "audit_status": str(aud_sum["overall_status"]),
            "audit_consistency_score": float(aud_sum["consistency_score"]),
            "audit_critical_count": int(aud_sum["critical_count"]),
            "audit_warning_count": int(aud_sum["warning_count"]),
            "audit_summary": str(aud_sum["summary_rationale"]),
            "action_checklist": checklist,
            "executive_summary": executive_summary,
            "revision_count": revision_count,
            "requires_human_approval": True,
        }

        waiting_status = (
            "Revizyon Sonrası Onay Bekliyor" if revision_count > 0 else "İnsan Onayı Bekliyor"
        )
        trace = _append_trace(
            state.get("execution_trace", []),
            node_name="compose_plan",
            agent_label="Operasyon Planı Birleştirici (FAZ 11)",
            status="Tamamlandı",
            summary=f"Taslak plan oluşturuldu (Revizyon #{revision_count}); insan onay kapısına yönlendiriliyor.",
        )
        return {
            "draft_plan": draft_dict,
            "approval_status": "Bekliyor",
            "workflow_status": waiting_status,
            "execution_trace": trace,
        }

    def _human_approval_gate_node(self, state: CoordinationGraphState) -> dict[str, Any]:
        draft = state["draft_plan"]
        revision_count = int(state.get("revision_count", 0))

        # LangGraph HITL interrupt: grafik burada durur ve insan kararını bekler.
        decision_payload = interrupt(
            {
                "workflow_status": state.get("workflow_status", "İnsan Onayı Bekliyor"),
                "incident_title": draft["incident_title"],
                "audit_status": draft["audit_status"],
                "consistency_score": draft["audit_consistency_score"],
                "revision_count": revision_count,
                "allowed_decisions": list(APPROVAL_DECISIONS),
                "message": (
                    "Operasyon taslağı yetkili insan onayına hazırdır. "
                    "Devam etmek için Onayla, Revizyon İste veya Reddet kararı veriniz."
                ),
            }
        )

        if not isinstance(decision_payload, Mapping):
            raise ValueError("İnsan onayı kararı sözlük (mapping) formatında olmalıdır.")

        decision = str(decision_payload.get("decision", "")).strip()
        if decision not in APPROVAL_DECISIONS:
            raise ValueError(
                f"Geçersiz insan onayı kararı: {decision!r}. Beklenen değerler: {APPROVAL_DECISIONS}"
            )

        reviewer_name = (
            str(decision_payload.get("reviewer_name", "Yetkili Operatör")).strip()
            or "Yetkili Operatör"
        )
        note = str(decision_payload.get("note", "")).strip()

        next_support_days = int(
            decision_payload.get("support_days", state["support_days"]) or state["support_days"]
        )
        next_horizon_hours = int(
            decision_payload.get("horizon_hours", state["horizon_hours"]) or state["horizon_hours"]
        )
        next_opt_mode = str(
            decision_payload.get("optimization_mode", state["optimization_mode"])
            or state["optimization_mode"]
        )
        if next_opt_mode not in OPTIMIZATION_MODES:
            raise ValueError(f"Geçersiz rota optimizasyon modu: {next_opt_mode!r}")

        raw_closed = decision_payload.get("closed_edge_ids", state.get("closed_edge_ids", []))
        next_closed_edges = list(dict.fromkeys(str(edge) for edge in raw_closed))

        decision_record = {
            "decision": decision,
            "reviewer_name": reviewer_name,
            "note": note,
            "revision_round": revision_count,
            "decided_at": _utc_now_iso(),
            "applied_parameters": {
                "support_days": next_support_days,
                "horizon_hours": next_horizon_hours,
                "optimization_mode": next_opt_mode,
                "closed_edge_ids": next_closed_edges,
            },
        }

        history = list(state.get("decision_history", []))
        history.append(decision_record)

        if decision == "Revizyon İste":
            next_revision = revision_count + 1
            trace = _append_trace(
                state.get("execution_trace", []),
                node_name="human_approval_gate",
                agent_label="İnsan Onay Kapısı (FAZ 11)",
                status="Revizyon",
                summary=(
                    f"{reviewer_name} revizyon talep etti (Tur #{next_revision}). "
                    f"Not: {note or 'Parametre güncellemesi ile yeniden planlama'}."
                ),
            )
            return {
                "support_days": next_support_days,
                "horizon_hours": next_horizon_hours,
                "optimization_mode": next_opt_mode,
                "closed_edge_ids": next_closed_edges,
                "revision_count": next_revision,
                "decision_history": history,
                "last_decision": decision_record,
                "approval_status": "Revizyon İstendi",
                "workflow_status": "Revizyon Sonrası Onay Bekliyor",
                "execution_trace": trace,
            }

        final_approval = "Onaylandı" if decision == "Onayla" else "Reddedildi"
        trace = _append_trace(
            state.get("execution_trace", []),
            node_name="human_approval_gate",
            agent_label="İnsan Onay Kapısı (FAZ 11)",
            status=final_approval,
            summary=(
                f"{reviewer_name} tarafından '{final_approval}' kararı verildi. "
                f"Not: {note or 'Ek not girilmedi'}."
            ),
        )
        return {
            "decision_history": history,
            "last_decision": decision_record,
            "approval_status": final_approval,
            "workflow_status": final_approval,
            "execution_trace": trace,
        }

    def _route_after_human_gate(
        self, state: CoordinationGraphState
    ) -> Literal["revise", "finalize"]:
        if state.get("approval_status") == "Revizyon İstendi":
            return "revise"
        return "finalize"

    def _finalize_plan_node(self, state: CoordinationGraphState) -> dict[str, Any]:
        final_status = str(state.get("approval_status", "Reddedildi"))
        last_dec = state.get("last_decision") or {}
        reviewer = str(last_dec.get("reviewer_name", "Yetkili Operatör"))

        if final_status == "Onaylandı":
            summary = (
                f"Operasyon planı {reviewer} tarafından onaylandı. "
                "Karar destek kaydı kesinleşti (simülasyon modu: otomatik sevk yapılmaz)."
            )
        else:
            summary = (
                f"Operasyon planı {reviewer} tarafından reddedildi; "
                "plan yürürlüğe alınmadan sonlandırıldı."
            )

        trace = _append_trace(
            state.get("execution_trace", []),
            node_name="finalize_plan",
            agent_label="Plan Sonuçlandırma (FAZ 11)",
            status=final_status,
            summary=summary,
        )
        return {
            "workflow_status": final_status,
            "execution_trace": trace,
        }

    def _build_result(
        self,
        *,
        thread_id: str,
        raw_output: Mapping[str, Any],
    ) -> CoordinationWorkflowResult:
        config = {"configurable": {"thread_id": thread_id}}
        snapshot = self._graph.get_state(config)
        state_values: Mapping[str, Any] = snapshot.values if snapshot and snapshot.values else raw_output

        interrupt_payload: dict[str, Any] | None = None
        awaiting_human_approval = False

        raw_interrupts = raw_output.get("__interrupt__")
        if raw_interrupts:
            first_interrupt = raw_interrupts[0]
            payload_value = getattr(first_interrupt, "value", first_interrupt)
            interrupt_payload = (
                dict(payload_value) if isinstance(payload_value, Mapping) else {"value": payload_value}
            )
            awaiting_human_approval = True
        elif snapshot and getattr(snapshot, "next", ()):
            awaiting_human_approval = True

        draft_raw = state_values["draft_plan"]
        draft_plan = OperationalDraftPlan(
            incident_id=draft_raw["incident_id"],
            incident_title=draft_raw["incident_title"],
            disaster_type=draft_raw["disaster_type"],
            severity=draft_raw["severity"],
            location=draft_raw["location"],
            affected_people=draft_raw["affected_people"],
            risk_score=draft_raw["risk_score"],
            priority_code=draft_raw["priority_code"],
            support_days=draft_raw["support_days"],
            horizon_hours=draft_raw["horizon_hours"],
            optimization_mode=draft_raw["optimization_mode"],
            closed_edge_ids=tuple(draft_raw["closed_edge_ids"]),
            primary_team_summary=draft_raw["primary_team_summary"],
            support_teams_summary=draft_raw["support_teams_summary"],
            resource_coverage_pct=draft_raw["resource_coverage_pct"],
            resource_shortage_count=draft_raw["resource_shortage_count"],
            resource_summary=draft_raw["resource_summary"],
            route_reachable=draft_raw["route_reachable"],
            route_summary=draft_raw["route_summary"],
            route_minutes=draft_raw["route_minutes"],
            route_distance_km=draft_raw["route_distance_km"],
            forecast_trend_direction=draft_raw["forecast_trend_direction"],
            forecast_peak_window=draft_raw["forecast_peak_window"],
            forecast_summary=draft_raw["forecast_summary"],
            audit_status=draft_raw["audit_status"],
            audit_consistency_score=draft_raw["audit_consistency_score"],
            audit_critical_count=draft_raw["audit_critical_count"],
            audit_warning_count=draft_raw["audit_warning_count"],
            audit_summary=draft_raw["audit_summary"],
            action_checklist=tuple(draft_raw["action_checklist"]),
            executive_summary=draft_raw["executive_summary"],
            revision_count=draft_raw["revision_count"],
            requires_human_approval=True,
        )

        trace_records = tuple(
            CoordinationStepTrace(
                step_order=int(item["step_order"]),
                node_name=str(item["node_name"]),
                agent_label=str(item["agent_label"]),
                status=str(item["status"]),
                summary=str(item["summary"]),
            )
            for item in state_values.get("execution_trace", [])
        )

        decision_records = tuple(
            HumanDecisionRecord(
                decision=str(item["decision"]),
                reviewer_name=str(item["reviewer_name"]),
                note=str(item["note"]),
                revision_round=int(item["revision_round"]),
                decided_at=str(item["decided_at"]),
                applied_parameters=dict(item.get("applied_parameters", {})),
            )
            for item in state_values.get("decision_history", [])
        )

        final_decision = None
        if not awaiting_human_approval and decision_records:
            final_decision = decision_records[-1]

        artifacts = self._artifacts_by_thread.get(thread_id, {})
        workflow_status = str(state_values.get("workflow_status", "İnsan Onayı Bekliyor"))

        return CoordinationWorkflowResult(
            thread_id=thread_id,
            workflow_status=workflow_status,
            awaiting_human_approval=awaiting_human_approval,
            interrupt_payload=interrupt_payload,
            draft_plan=draft_plan,
            execution_trace=trace_records,
            decision_history=decision_records,
            final_decision=final_decision,
            team_recommendation=artifacts.get("team_recommendation"),
            resource_plan=artifacts.get("resource_plan"),
            route_plan=artifacts.get("route_plan"),
            forecast_report=artifacts.get("forecast_report"),
            audit_report=artifacts.get("audit_report"),
            limitations=COORDINATOR_AGENT_LIMITATIONS,
            requires_human_approval=True,
        )

    def start_workflow(
        self,
        incident: Mapping[str, Any],
        *,
        all_incidents: Sequence[Mapping[str, Any]] | None = None,
        support_days: int = 3,
        horizon_hours: int = 24,
        optimization_mode: str = "Güvenli Rota",
        closed_edge_ids: Collection[str] = (),
        thread_id: str | None = None,
    ) -> CoordinationWorkflowResult:
        """Seçili ihbar için LangGraph çoklu ajan akışını başlatır ve insan onay kapısında duraklatır."""
        if support_days < 1:
            raise ValueError("Destek süresi (support_days) en az 1 gün olmalıdır.")
        if horizon_hours < 6:
            raise ValueError("Tahmin ufku (horizon_hours) en az 6 saat olmalıdır.")
        if optimization_mode not in OPTIMIZATION_MODES:
            raise ValueError(
                f"Geçersiz rota optimizasyon modu: {optimization_mode!r}. Beklenen: {OPTIMIZATION_MODES}"
            )

        active_thread_id = thread_id or f"afetnet-plan-{uuid4().hex[:8]}"
        normalized_all = (
            [dict(item) for item in all_incidents] if all_incidents else [dict(incident)]
        )

        initial_state: CoordinationGraphState = {
            "thread_id": active_thread_id,
            "incident": dict(incident),
            "all_incidents": normalized_all,
            "support_days": int(support_days),
            "horizon_hours": int(horizon_hours),
            "optimization_mode": str(optimization_mode),
            "closed_edge_ids": list(dict.fromkeys(str(e) for e in closed_edge_ids)),
            "revision_count": 0,
            "team_summary": {},
            "resource_summary": {},
            "route_summary": {},
            "forecast_summary": {},
            "audit_summary": {},
            "draft_plan": {},
            "execution_trace": [],
            "decision_history": [],
            "last_decision": None,
            "approval_status": "Bekliyor",
            "workflow_status": "İnsan Onayı Bekliyor",
        }

        config = {"configurable": {"thread_id": active_thread_id}}
        raw_output = self._graph.invoke(initial_state, config=config)
        return self._build_result(thread_id=active_thread_id, raw_output=raw_output)

    def submit_human_decision(
        self,
        thread_id: str,
        *,
        decision: str,
        reviewer_name: str = "Yetkili Operatör",
        note: str = "",
        support_days: int | None = None,
        horizon_hours: int | None = None,
        optimization_mode: str | None = None,
        closed_edge_ids: Collection[str] | None = None,
    ) -> CoordinationWorkflowResult:
        """İnsan onay kapısında bekleyen LangGraph akışını karar ile devam ettirir."""
        if decision not in APPROVAL_DECISIONS:
            raise ValueError(
                f"Geçersiz insan onayı kararı: {decision!r}. Beklenen değerler: {APPROVAL_DECISIONS}"
            )

        config = {"configurable": {"thread_id": thread_id}}
        snapshot = self._graph.get_state(config)
        if not snapshot or not snapshot.values:
            raise ValueError(f"Belirtilen koordinasyon oturumu bulunamadı: {thread_id!r}")
        if not getattr(snapshot, "next", ()):
            raise ValueError(
                f"Koordinasyon oturumu ({thread_id!r}) zaten tamamlanmış; yeni karar işlenemez."
            )

        resume_payload: dict[str, Any] = {
            "decision": decision,
            "reviewer_name": reviewer_name.strip() or "Yetkili Operatör",
            "note": note.strip(),
        }
        if support_days is not None:
            if support_days < 1:
                raise ValueError("Destek süresi (support_days) en az 1 gün olmalıdır.")
            resume_payload["support_days"] = int(support_days)
        if horizon_hours is not None:
            if horizon_hours < 6:
                raise ValueError("Tahmin ufku (horizon_hours) en az 6 saat olmalıdır.")
            resume_payload["horizon_hours"] = int(horizon_hours)
        if optimization_mode is not None:
            if optimization_mode not in OPTIMIZATION_MODES:
                raise ValueError(f"Geçersiz rota optimizasyon modu: {optimization_mode!r}")
            resume_payload["optimization_mode"] = str(optimization_mode)
        if closed_edge_ids is not None:
            resume_payload["closed_edge_ids"] = list(dict.fromkeys(str(e) for e in closed_edge_ids))

        raw_output = self._graph.invoke(Command(resume=resume_payload), config=config)
        return self._build_result(thread_id=thread_id, raw_output=raw_output)


def create_coordination_workflow(
    *,
    teams: Sequence[FieldTeam] | None = None,
    depots: Sequence[ResourceDepot] | None = None,
    nodes: Sequence[RoadNode] | None = None,
    segments: Sequence[RoadSegment] | None = None,
) -> CoordinationWorkflowRunner:
    """AFETNET LangGraph çoklu ajan koordinasyon akışı çalıştırıcısı oluşturur."""
    return CoordinationWorkflowRunner(
        teams=teams,
        depots=depots,
        nodes=nodes,
        segments=segments,
    )
