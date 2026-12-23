"""FAZ 09 – Dijkstra tabanlı rota hesaplama ajanı birim testleri."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from src.agents.route_planner import (
    OPTIMIZATION_MODES,
    ROAD_STATUSES,
    ROUTE_AGENT_LIMITATIONS,
    build_road_graph,
    calculate_route,
    load_road_network,
    plan_route_for_incident,
    resolve_location_to_node,
)


def test_load_sample_road_network_validates_schema() -> None:
    """Örnek İzmir yol ağı veri setinin tüm düğüm ve kenar kurallarına uyduğunu doğrular."""
    nodes, segments = load_road_network()
    assert len(nodes) >= 10
    assert len(segments) >= 18

    node_ids = {n.node_id for n in nodes}
    assert len(node_ids) == len(nodes)

    edge_ids = {s.edge_id for s in segments}
    assert len(edge_ids) == len(segments)

    statuses = {s.status for s in segments}
    assert statuses.issubset(set(ROAD_STATUSES))
    assert "Kapalı" in statuses
    assert "Riskli" in statuses

    for seg in segments:
        assert seg.source in node_ids
        assert seg.target in node_ids
        assert seg.source != seg.target
        assert seg.distance_km > 0
        assert seg.travel_minutes > 0
        assert seg.risk_penalty_minutes >= 0


def test_load_road_network_rejects_invalid_edge_reference(tmp_path: Path) -> None:
    """Tanımsız düğüme işaret eden kenar içeren veri setinin reddedildiğini doğrular."""
    bad_file = tmp_path / "bad_network.json"
    bad_file.write_text(
        json.dumps(
            {
                "nodes": [
                    {
                        "node_id": "N1",
                        "name": "Nokta 1",
                        "district": "Bayraklı",
                        "location": "İzmir / Bayraklı",
                        "latitude": 38.46,
                        "longitude": 27.16,
                    }
                ],
                "edges": [
                    {
                        "edge_id": "E1",
                        "source": "N1",
                        "target": "UNKNOWN",
                        "road_name": "Test Yolu",
                        "distance_km": 5.0,
                        "travel_minutes": 8.0,
                        "road_type": "Ana Arter",
                        "status": "Açık",
                    }
                ],
            }
        ),
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="tanımsız düğüme"):
        load_road_network(bad_file)


def test_build_road_graph_excludes_default_and_dynamic_closed_edges() -> None:
    """Varsayılan kapalı yolların ve ek kapalı yol/düğüm seçimlerinin graftan çıkarıldığını doğrular."""
    nodes, segments = load_road_network()
    graph, excluded_edges, excluded_nodes = build_road_graph(
        nodes,
        segments,
        closed_edge_ids=("R-01",),
        closed_node_ids=("IZM-MENEMEN",),
    )

    excluded_ids = {e.edge_id for e in excluded_edges}
    assert "R-02" in excluded_ids  # varsayılan kapalı
    assert "R-22" in excluded_ids  # varsayılan kapalı
    assert "R-01" in excluded_ids  # dinamik kapalı
    assert "IZM-MENEMEN" in excluded_nodes
    assert "IZM-MENEMEN" not in graph.nodes
    assert not graph.has_edge("IZM-BAYRAKLI", "IZM-BORNOVA")
    assert not graph.has_edge("IZM-BAYRAKLI", "IZM-KONAK")


def test_dijkstra_excludes_closed_roads_and_returns_alternatives() -> None:
    """Bayraklı–Konak arasında kapalı Altınyol dışlanarak ana ve alternatif rota üretildiğini doğrular."""
    plan = calculate_route(
        "IZM-BAYRAKLI",
        "IZM-KONAK",
        optimization_mode="Güvenli Rota",
        max_alternatives=2,
    )

    assert plan.reachable is True
    assert plan.requires_human_approval is True
    assert plan.limitations == ROUTE_AGENT_LIMITATIONS
    assert plan.primary_route is not None

    primary = plan.primary_route
    assert primary.node_ids[0] == "IZM-BAYRAKLI"
    assert primary.node_ids[-1] == "IZM-KONAK"
    assert primary.total_distance_km > 0
    assert primary.total_minutes > 0

    # Varsayılan kapalı R-02 ve R-22 rotada yer almamalı
    used_edge_ids = {step.edge_id for step in primary.steps}
    assert "R-02" not in used_edge_ids
    assert "R-22" not in used_edge_ids
    assert any(e.edge_id == "R-02" for e in plan.excluded_edges)

    # En az 1 alternatif rota dönmeli ve ana rotadan farklı olmalı
    assert len(plan.alternative_routes) >= 1
    for alt in plan.alternative_routes:
        assert alt.node_ids != primary.node_ids
        assert alt.effective_cost >= primary.effective_cost


def test_safe_route_mode_avoids_risky_segment_when_safer_path_exists() -> None:
    """Güvenli Rota modunun riskli segmenti (R-07) atlayıp güvenli otoyol/ana arteri seçtiğini doğrular."""
    safe_plan = calculate_route(
        "IZM-BAYRAKLI",
        "IZM-BUCA",
        optimization_mode="Güvenli Rota",
    )
    fast_plan = calculate_route(
        "IZM-BAYRAKLI",
        "IZM-BUCA",
        optimization_mode="En Kısa Süre",
    )

    assert safe_plan.primary_route is not None
    assert fast_plan.primary_route is not None

    safe_edges = {s.edge_id for s in safe_plan.primary_route.steps}
    fast_edges = {s.edge_id for s in fast_plan.primary_route.steps}

    # R-07 riskli (16 dk + 6 dk ceza): Güvenli Rota'da 16+12=28 vs R-01+R-05 (9+13=22) -> R-07'den kaçınır
    assert "R-07" not in safe_edges
    assert safe_plan.primary_route.risk_segment_count == 0
    # En Kısa Süre'de 16+3=19 < 22 -> R-07 seçilir ve risk uyarısı eklenir
    assert "R-07" in fast_edges
    assert fast_plan.primary_route.risk_segment_count == 1
    assert any("Riskli" in w for w in fast_plan.warnings)


def test_dynamic_closure_blocks_destination_gracefully() -> None:
    """Hedef ilçeye giden tüm yollar kapatıldığında sistemin çökmeden erişilemez raporu ürettiğini doğrular."""
    plan = calculate_route(
        "IZM-BAYRAKLI",
        "IZM-URLA",
        closed_edge_ids=("R-19", "R-20"),
    )

    assert plan.reachable is False
    assert plan.primary_route is None
    assert plan.alternative_routes == ()
    assert any("açık karayolu bağlantısı kalmadı" in w for w in plan.warnings)


def test_same_origin_and_destination_returns_zero_cost_route() -> None:
    """Başlangıç ve hedef aynı düğüm olduğunda 0 km / 0 dk yerel erişim döndüğünü doğrular."""
    plan = calculate_route("IZM-BORNOVA", "IZM-BORNOVA")

    assert plan.reachable is True
    assert plan.primary_route is not None
    assert plan.primary_route.total_distance_km == 0.0
    assert plan.primary_route.total_minutes == 0.0
    assert plan.primary_route.steps == ()


def test_closed_origin_or_destination_node_is_unreachable() -> None:
    """Kapalı olarak işaretlenen hedef düğüm için erişilemez sonucu döndüğünü doğrular."""
    plan = calculate_route(
        "IZM-BAYRAKLI",
        "IZM-MENDERES",
        closed_node_ids=("IZM-MENDERES",),
    )

    assert plan.reachable is False
    assert plan.primary_route is None
    assert "IZM-MENDERES" in plan.excluded_nodes


def test_plan_route_for_incident_resolves_location_and_hub() -> None:
    """İhbar kaydındaki konumun yol ağı düğümüyle eşleşip rota ürettiğini doğrular."""
    nodes, _ = load_road_network()
    matched = resolve_location_to_node("İzmir / Menderes", nodes)
    assert matched is not None
    assert matched.node_id == "IZM-MENDERES"

    incident = {
        "title": "Menderes orman kenarı yangın ihbarı",
        "disaster_type": "Yangın",
        "location": "İzmir / Menderes",
        "severity": "Kritik",
        "affected_people": 18,
    }
    plan = plan_route_for_incident(incident)

    assert plan.reachable is True
    assert plan.destination_node_id == "IZM-MENDERES"
    assert plan.origin_node_id != plan.destination_node_id
    assert plan.incident_title == incident["title"]
    assert plan.disaster_type == "Yangın"
    assert plan.primary_route is not None
    assert plan.primary_route.total_minutes > 0


@pytest.mark.parametrize("mode", OPTIMIZATION_MODES)
def test_all_optimization_modes_succeed(mode: str) -> None:
    """Tüm optimizasyon modlarının geçerli ve tutarlı rota ürettiğini doğrular."""
    plan = calculate_route("IZM-BORNOVA", "IZM-MENDERES", optimization_mode=mode)
    assert plan.reachable is True
    assert plan.primary_route is not None
    assert plan.primary_route.total_distance_km > 0
    assert plan.primary_route.total_minutes > 0
