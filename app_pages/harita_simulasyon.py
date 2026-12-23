"""Harita ve afet simülasyonu ekranı (FAZ 12 – Folium harita ve deprem/sel/yangın simülasyonları)."""

import pandas as pd
import streamlit as st

from src.agents import (
    FieldTeam,
    ResourceDepot,
    RoadNode,
    RoadSegment,
    load_field_teams,
    load_resource_depots,
    load_road_network,
    plan_route_for_incident,
)
from src.db import list_priority_incidents
from src.simulation import (
    MAP_LAYER_OPTIONS,
    SIMULATION_LIMITATIONS,
    SIMULATION_TYPES,
    build_operations_map,
    render_map_html,
    run_disaster_simulation,
)


@st.cache_data(ttl=300)
def _get_cached_map_assets() -> tuple[
    tuple[FieldTeam, ...],
    tuple[ResourceDepot, ...],
    tuple[RoadNode, ...],
    tuple[RoadSegment, ...],
]:
    """Harita için örnek ekip, depo ve yol ağı verilerini önbellekler."""
    teams = load_field_teams()
    depots = load_resource_depots()
    nodes, segments = load_road_network()
    return teams, depots, nodes, segments


st.caption("İhbar, ekip, depo ve güvenli rota konumlarının Folium harita görünümü ile afet simülasyonları.")

teams, depots, road_nodes, road_segments = _get_cached_map_assets()
incidents = list_priority_incidents()

map_col, scenario_col = st.columns([2, 1])

with scenario_col.container(border=True, height="stretch"):
    st.subheader("Simülasyon senaryoları", icon=":material/play_arrow:")
    selected_disaster = st.segmented_control(
        "Senaryo seçimi",
        options=list(SIMULATION_TYPES),
        default="Deprem",
        key="sim_disaster_type",
    )
    if selected_disaster is None:
        selected_disaster = "Deprem"

    intensity = st.slider(
        "Simülasyon şiddeti",
        min_value=1,
        max_value=5,
        value=3,
        key="sim_intensity_slider",
    )

    if st.button(
        "Simülasyonu başlat",
        key="start_simulation_btn",
        icon=":material/play_arrow:",
        type="primary",
        width="stretch",
    ):
        st.session_state["active_simulation"] = run_disaster_simulation(
            str(selected_disaster),
            intensity=int(intensity),
        )

    active_sim = st.session_state.get("active_simulation")
    if active_sim is not None:
        if st.button(
            "Simülasyonu temizle",
            key="clear_simulation_btn",
            icon=":material/restart_alt:",
            width="stretch",
        ):
            st.session_state.pop("active_simulation", None)
            st.rerun()

        st.badge(
            f"Aktif: {active_sim.disaster_type} · Şiddet {active_sim.intensity}/5",
            icon=":material/crisis_alert:",
            color="orange",
        )
        st.caption(active_sim.summary)
    else:
        st.caption(
            "Deprem, sel veya yangın senaryosu seçip şiddet belirleyerek harita üzerinde "
            "etki alanı, sentetik ihbarlar ve kapalı yolları simüle edebilirsiniz."
        )

# Aktif simülasyon varsa ilk sentetik ihbar için örnek güvenli rota hesapla
highlighted_route = None
active_sim = st.session_state.get("active_simulation")
if active_sim is not None and active_sim.simulated_incidents:
    first_pt = active_sim.simulated_incidents[0]
    highlighted_route = plan_route_for_incident(
        {
            "title": first_pt.title,
            "disaster_type": first_pt.disaster_type,
            "location": first_pt.location,
        },
        nodes=road_nodes,
        segments=road_segments,
        closed_edge_ids=active_sim.closed_edge_ids,
    )
elif incidents:
    highlighted_route = plan_route_for_incident(
        incidents[0],
        nodes=road_nodes,
        segments=road_segments,
    )

with map_col.container(border=True, height="stretch"):
    st.subheader("Operasyon haritası (Folium)", icon=":material/map:")
    selected_layers = st.pills(
        "Harita katmanları",
        options=list(MAP_LAYER_OPTIONS),
        selection_mode="multi",
        default=["İhbar noktaları", "Saha ekipleri", "Stok depoları", "Güvenli rotalar"],
        key="map_layer_pills",
    )
    fmap = build_operations_map(
        incidents=incidents,
        teams=teams,
        depots=depots,
        road_nodes=road_nodes,
        road_segments=road_segments,
        simulation=active_sim,
        highlighted_route=highlighted_route,
        active_layers=selected_layers or (),
    )
    map_html = render_map_html(fmap)
    st.iframe(
        map_html,
        width="stretch",
        height=480,
        alt="İzmir afet ihbarları, saha ekipleri, stok depoları ve güvenli rotaları gösteren etkileşimli Folium haritası",
    )
    st.caption(
        "Yeşil çizgiler açık yolları, turuncu çizgiler riskli yolları, kesikli kırmızı çizgiler kapalı yolları "
        "ve kalın mavi çizgi Dijkstra ile hesaplanan önerilen güvenli rotayı gösterir."
    )

if active_sim is not None:
    st.divider()
    st.subheader(active_sim.scenario_title, icon=":material/analytics:")

    sim_kpis = st.columns(4)
    sim_kpis[0].metric(
        "Tahmini etkilenen",
        f"~{active_sim.estimated_affected_people} kişi",
        delta=active_sim.epicenter_location,
        delta_color="off",
        border=True,
        height="stretch",
    )
    sim_kpis[1].metric(
        "Etki yarıçapı",
        f"{active_sim.impact_radius_km:.1f} km",
        delta=f"Şiddet {active_sim.intensity} / 5",
        delta_color="off",
        border=True,
        height="stretch",
    )
    sim_kpis[2].metric(
        "Simüle ihbar noktası",
        str(len(active_sim.simulated_incidents)),
        delta=active_sim.disaster_type,
        delta_color="off",
        border=True,
        height="stretch",
    )
    sim_kpis[3].metric(
        "Simüle kapalı yol",
        str(len(active_sim.closed_edge_ids)),
        delta=", ".join(active_sim.closed_edge_ids) if active_sim.closed_edge_ids else "Ek kapalı yol yok",
        delta_color="off",
        border=True,
        height="stretch",
    )

    sim_df = pd.DataFrame(
        [
            {
                "code": pt.code,
                "title": pt.title,
                "location": pt.location,
                "severity": pt.severity,
                "affected_people": pt.affected_people,
                "description": pt.description,
            }
            for pt in active_sim.simulated_incidents
        ]
    )
    st.markdown("**Simülasyon ihbar noktaları**")
    st.dataframe(
        sim_df,
        alt="Aktif afet simülasyonu tarafından üretilen sentetik ihbar noktaları ve etkilenen kişi tablosu",
        hide_index=True,
        column_config={
            "code": st.column_config.TextColumn("Kod"),
            "title": st.column_config.TextColumn("Senaryo ihbarı"),
            "location": st.column_config.TextColumn("Konum"),
            "severity": st.column_config.TextColumn("Aciliyet"),
            "affected_people": st.column_config.NumberColumn("Tahmini kişi", format="%d"),
            "description": st.column_config.TextColumn("Açıklama"),
        },
    )

    st.info(
        "\n".join(f"- {act}" for act in active_sim.recommended_actions),
        title="Önerilen karar destek aksiyonları (insan onayı gerektirir)",
        icon=":material/checklist:",
    )

show_sim_limits = st.toggle(
    "Harita ve simülasyon sınırlamalarını göster",
    value=False,
    key="show_simulation_limitations",
)
if show_sim_limits:
    st.warning(
        "\n".join(f"- {item}" for item in SIMULATION_LIMITATIONS),
        title="Simülasyon ve harita sınırlamaları",
        icon=":material/info:",
    )
