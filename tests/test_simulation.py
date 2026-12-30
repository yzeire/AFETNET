"""FAZ 12 – Deprem, sel, yangın simülasyonları ve Folium harita testleri."""

import pytest

from src.simulation import (
    MAP_LAYER_OPTIONS,
    SIMULATION_LIMITATIONS,
    SIMULATION_TYPES,
    build_operations_map,
    render_map_html,
    run_disaster_simulation,
    run_earthquake_simulation,
    run_fire_simulation,
    run_flood_simulation,
)


@pytest.mark.parametrize("disaster_type", SIMULATION_TYPES)
def test_all_three_disaster_simulations_scale_with_intensity(disaster_type: str) -> None:
    low = run_disaster_simulation(disaster_type, intensity=1)
    high = run_disaster_simulation(disaster_type, intensity=5)

    assert low.disaster_type == disaster_type
    assert high.disaster_type == disaster_type
    assert high.impact_radius_km > low.impact_radius_km
    assert high.estimated_affected_people > low.estimated_affected_people
    assert len(high.simulated_incidents) >= len(low.simulated_incidents)
    assert len(high.closed_edge_ids) >= len(low.closed_edge_ids)
    assert low.limitations == SIMULATION_LIMITATIONS


def test_simulation_rejects_invalid_inputs() -> None:
    with pytest.raises(ValueError):
        run_disaster_simulation("Tsunami", intensity=3)
    with pytest.raises(ValueError):
        run_earthquake_simulation(intensity=0)
    with pytest.raises(ValueError):
        run_flood_simulation(intensity=6)


def test_folium_operations_map_renders_html_with_all_layers() -> None:
    sim = run_fire_simulation(intensity=4)
    sample_incidents = [
        {
            "id": 1,
            "title": "Test ihbarı",
            "disaster_type": "Yangın",
            "location": "İzmir / Menderes",
            "affected_people": 10,
            "severity": "Yüksek",
        }
    ]
    fmap = build_operations_map(
        incidents=sample_incidents,
        simulation=sim,
        active_layers=MAP_LAYER_OPTIONS,
    )
    html = render_map_html(fmap)
    assert "leaflet" in html.lower()
    assert "SIM-YAN-01" in html
    assert "Menderes" in html


def test_folium_map_handles_empty_layers_gracefully() -> None:
    fmap = build_operations_map(incidents=[], active_layers=())
    html = render_map_html(fmap)
    assert "leaflet" in html.lower()


def test_folium_map_escapes_html_in_incident_popups() -> None:
    xss_incident = {
        "id": 99,
        "title": "<script>alert('xss')</script>",
        "disaster_type": "Yangın",
        "location": "İzmir / Konak",
        "affected_people": 3,
        "severity": "Yüksek",
    }
    fmap = build_operations_map(incidents=[xss_incident])
    html_output = render_map_html(fmap)
    assert "<script>alert('xss')</script>" not in html_output
    assert "&lt;script&gt;" in html_output


def test_geocoding_resolves_bartin_and_other_turkish_locations() -> None:
    from src.simulation import resolve_location_coordinates

    bartin = resolve_location_coordinates("Bartın / Merkez")
    assert bartin is not None
    assert pytest.approx(bartin[0], abs=0.02) == 41.6344
    assert pytest.approx(bartin[1], abs=0.02) == 32.3375

    amasra = resolve_location_coordinates("Bartin - Amasra")
    assert amasra is not None
    assert pytest.approx(amasra[0], abs=0.02) == 41.7463

    ankara = resolve_location_coordinates("Ankara / Çankaya")
    assert ankara is not None
    assert pytest.approx(ankara[0], abs=0.05) == 39.9033

    assert resolve_location_coordinates("Bilinmeyen Gezegen / XYZ") is None


def test_incident_creation_persists_coordinates_and_map_focuses_on_bartin(tmp_path) -> None:
    from src.db import create_incident, list_incidents

    db_path = tmp_path / "bartin_map.db"
    inc_id = create_incident(
        title="Bartın Merkez dere taşkını ihbarı",
        disaster_type="Sel",
        location="Bartın / Merkez",
        affected_people=18,
        severity="Yüksek",
        description="Yoğun yağış nedeniyle merkezde su baskını.",
        db_path=db_path,
    )
    saved = list_incidents(db_path=db_path)
    assert len(saved) == 1
    assert saved[0]["id"] == inc_id
    assert pytest.approx(saved[0]["latitude"], abs=0.02) == 41.6344
    assert pytest.approx(saved[0]["longitude"], abs=0.02) == 32.3375

    fmap = build_operations_map(incidents=saved, focus_incident=saved[0])
    assert pytest.approx(fmap.location[0], abs=0.02) == 41.6344
    assert pytest.approx(fmap.location[1], abs=0.02) == 32.3375
    html_output = render_map_html(fmap)
    assert "Bartın / Merkez" in html_output
    assert "41.6344" in html_output


@pytest.mark.parametrize("disaster_type", SIMULATION_TYPES)
def test_simulations_anchor_to_selected_incident_location(disaster_type: str) -> None:
    bartin_incident = {
        "id": 7,
        "title": "Bartın Merkez acil ihbar",
        "disaster_type": disaster_type,
        "location": "Bartın / Merkez",
        "affected_people": 20,
        "severity": "Kritik",
    }
    sim = run_disaster_simulation(disaster_type, intensity=3, target_incident=bartin_incident)
    assert sim.epicenter_location == "Bartın / Merkez"
    assert pytest.approx(sim.epicenter_lat, abs=0.02) == 41.6344
    assert pytest.approx(sim.epicenter_lon, abs=0.02) == 32.3375
    assert "Bartın / Merkez" in sim.scenario_title
    assert sim.closed_edge_ids == ()
    assert all(pytest.approx(pt.latitude, abs=0.05) == 41.6344 for pt in sim.simulated_incidents)


def test_multiple_incidents_render_distinct_markers() -> None:
    multi = [
        {
            "id": 1,
            "title": "Bartın sel ihbarı",
            "disaster_type": "Sel",
            "location": "Bartın / Merkez",
            "affected_people": 12,
            "severity": "Yüksek",
        },
        {
            "id": 2,
            "title": "Bartın ikinci ihbar",
            "disaster_type": "Deprem",
            "location": "Bartın / Merkez",
            "affected_people": 5,
            "severity": "Orta",
        },
        {
            "id": 3,
            "title": "Antalya orman yangını",
            "disaster_type": "Yangın",
            "location": "Antalya / Manavgat",
            "affected_people": 25,
            "severity": "Kritik",
        },
    ]
    fmap = build_operations_map(incidents=multi)
    html_output = render_map_html(fmap)
    assert "Bartın sel ihbarı" in html_output
    assert "Bartın ikinci ihbar" in html_output
    assert "Antalya orman yangını" in html_output
    assert "fitBounds" in html_output
