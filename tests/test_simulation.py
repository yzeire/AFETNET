"""FAZ 12 afet simülasyonu ve Folium harita oluşturucu birim testleri."""

from __future__ import annotations

import folium
import pytest

from src.agents import load_field_teams, load_resource_depots, load_road_network
from src.simulation import (
    MAP_LAYER_OPTIONS,
    SIMULATION_SCENARIO_TYPES,
    build_operations_map,
    generate_earthquake_scenario,
    generate_fire_scenario,
    generate_flood_scenario,
    render_map_html,
    resolve_incident_coordinates,
    run_disaster_simulation,
)


@pytest.mark.parametrize("disaster_type", SIMULATION_SCENARIO_TYPES)
def test_run_disaster_simulation_produces_valid_result_for_all_types(disaster_type: str) -> None:
    """Deprem, sel ve yangın simülasyonlarının geçerli ihbar, etki alanı ve ajan özeti ürettiğini doğrular."""
    result = run_disaster_simulation(disaster_type, intensity=3)

    assert result.disaster_type == disaster_type
    assert result.intensity == 3
    assert result.is_simulation is True
    assert result.requires_human_approval is True
    assert len(result.incidents) >= 3
    assert len(result.impact_zones) >= 1
    assert result.total_affected_people > 0
    assert 0.0 <= result.average_risk_score <= 100.0
    assert result.recommended_team_name
    assert result.recommended_route_summary
    assert result.resource_summary
    assert result.primary_route_plan is not None
    assert result.primary_route_plan.reachable is True
    assert len(result.limitations) >= 3

    for inc in result.incidents:
        assert inc.disaster_type == disaster_type
        assert 0.0 <= inc.risk_score <= 100.0
        assert inc.affected_people > 0
        assert 38.0 <= inc.latitude <= 39.0
        assert 26.5 <= inc.longitude <= 28.0


def test_simulation_intensity_scales_incidents_and_affected_people() -> None:
    """Şiddet arttıkça üretilen ihbar sayısının, etki yarıçapının ve etkilenen kişinin arttığını doğrular."""
    low = generate_earthquake_scenario(intensity=1)
    high = generate_earthquake_scenario(intensity=5)

    assert len(high.incidents) > len(low.incidents)
    assert high.total_affected_people > low.total_affected_people
    assert high.impact_zones[0].radius_meters > low.impact_zones[0].radius_meters
    assert len(high.extra_closed_edges) > len(low.extra_closed_edges)
    assert high.primary_route_plan is not None
    assert high.primary_route_plan.reachable is True


def test_flood_and_fire_extra_closed_edges_keep_route_reachable() -> None:
    """Sel ve yangın senaryolarında ek yol kapanmalarına rağmen Dijkstra alternatif rota bulabilmelidir."""
    flood = generate_flood_scenario(intensity=4)
    assert "R-03" in flood.extra_closed_edges
    assert flood.primary_route_plan is not None
    assert flood.primary_route_plan.reachable is True

    fire = generate_fire_scenario(intensity=4)
    assert "R-20" in fire.extra_closed_edges
    assert "R-16" in fire.extra_closed_edges
    assert fire.primary_route_plan is not None
    assert fire.primary_route_plan.reachable is True


def test_run_disaster_simulation_validates_inputs() -> None:
    """Geçersiz afet türü veya 1–5 dışı şiddet değerlerinde `ValueError` fırlatıldığını doğrular."""
    with pytest.raises(ValueError, match="Desteklenmeyen simülasyon türü"):
        run_disaster_simulation("Tsunami", intensity=3)

    with pytest.raises(ValueError, match="1 ile 5"):
        generate_earthquake_scenario(intensity=0)

    with pytest.raises(ValueError, match="1 ile 5"):
        generate_fire_scenario(intensity=6)

    with pytest.raises(ValueError, match="tam sayı"):
        generate_flood_scenario(intensity=True)  # type: ignore[arg-type]


def test_build_operations_map_renders_all_layers_and_valid_html() -> None:
    """Folium haritasının tüm katmanları doğru sayıda çizdiğini ve geçerli Leaflet HTML ürettiğini doğrular."""
    sim = run_disaster_simulation("Deprem", intensity=3)
    teams = load_field_teams()
    depots = load_resource_depots()
    nodes, segments = load_road_network()

    fmap, stats = build_operations_map(
        incidents=[inc.to_incident_dict() for inc in sim.incidents],
        teams=teams,
        depots=depots,
        road_nodes=nodes,
        road_segments=segments,
        route_plan=sim.primary_route_plan,
        impact_zones=sim.impact_zones,
        extra_closed_edge_ids=sim.extra_closed_edges,
        active_layers=MAP_LAYER_OPTIONS,
    )

    assert isinstance(fmap, folium.Map)
    assert stats.incident_marker_count == len(sim.incidents)
    assert stats.team_marker_count == len(teams)
    assert stats.depot_marker_count == len(depots)
    assert stats.impact_zone_count == len(sim.impact_zones)
    assert stats.closed_road_count >= 2
    assert stats.route_segment_count >= 0

    map_html = render_map_html(fmap)
    assert "leaflet" in map_html.lower()
    assert "Bayraklı" in map_html
    assert "OpenStreetMap" in map_html or "openstreetmap" in map_html.lower()


def test_build_operations_map_respects_layer_filtering_and_escapes_html() -> None:
    """Katman filtresinin seçilmeyen katmanları dışladığını ve popup içeriğinin HTML kaçışından geçtiğini doğrular."""
    xss_incident = {
        "id": 999,
        "title": "<script>alert('xss')</script> Bayraklı Test",
        "disaster_type": "Deprem",
        "location": "İzmir / Bayraklı",
        "affected_people": 5,
        "severity": "Yüksek",
        "risk_score": 72.5,
        "status": "Yeni",
    }
    lat, lon = resolve_incident_coordinates(xss_incident)
    assert 38.0 <= lat <= 39.0
    assert 27.0 <= lon <= 27.5

    fmap, stats = build_operations_map(
        incidents=[xss_incident],
        teams=load_field_teams(),
        depots=load_resource_depots(),
        active_layers=("İhbar noktaları",),
    )

    assert stats.incident_marker_count == 1
    assert stats.team_marker_count == 0
    assert stats.depot_marker_count == 0
    assert stats.impact_zone_count == 0
    assert stats.route_segment_count == 0

    rendered = render_map_html(fmap)
    assert "<script>alert('xss')</script>" not in rendered
    assert "&lt;script&gt;alert(&#x27;xss&#x27;)&lt;/script&gt;" in rendered
