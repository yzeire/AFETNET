"""Harita ve afet simülasyonu ekranı (FAZ 12)."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from src.agents import (
    RoutePlan,
    plan_route_for_incident,
)
from src.db import list_priority_incidents, seed_sample_incidents
from src.models.streamlit_cache import (
    get_cached_field_teams,
    get_cached_resource_depots,
    get_cached_road_network,
)
from src.simulation import (
    INTENSITY_LABELS,
    IZMIR_CENTER,
    MAP_LAYER_OPTIONS,
    SIMULATION_LIMITATIONS,
    SIMULATION_SCENARIO_TYPES,
    SimulationScenarioResult,
    build_operations_map,
    render_map_html,
    run_disaster_simulation,
)


st.caption(
    "Folium operasyon haritası üzerinde ihbar, saha ekibi, stok deposu ve güvenli rota katmanları ile "
    "deprem, sel ve yangın simülasyon senaryoları."
)

st.warning(
    "Harita üzerindeki konumlar ve deprem/sel/yangın senaryoları yalnızca güvenli simülasyon verileridir. "
    "Hiçbir simülasyon çıktısı otomatik saha kararına dönüşmez; operasyon planları yetkili insan onayına tabidir.",
    title="Simülasyon katmanı ve insan onayı zorunluluğu",
    icon=":material/shield:",
)

teams = get_cached_field_teams()
depots = get_cached_resource_depots()
road_nodes, road_segments = get_cached_road_network()
db_incidents = list_priority_incidents(limit=100)

if "active_simulation_result" not in st.session_state:
    st.session_state["active_simulation_result"] = None

active_sim: SimulationScenarioResult | None = st.session_state["active_simulation_result"]

# Hızlı üst metrik şeridi
active_depots_count = sum(1 for d in depots if d.status != "Kapalı")
available_teams_count = sum(1 for t in teams if t.status == "Müsait")
sim_incident_count = len(active_sim.incidents) if active_sim is not None else 0
default_closed_count = sum(1 for seg in road_segments if seg.status == "Kapalı")
extra_closed_count = len(active_sim.extra_closed_edges) if active_sim is not None else 0

kpi_cols = st.columns(4)
kpi_cols[0].metric(
    "Kayıtlı ihbar",
    value=f"{len(db_incidents)}",
    border=True,
    height="stretch",
    help="SQLite veritabanında kayıtlı öncelikli ihbar sayısı.",
)
kpi_cols[1].metric(
    "Aktif simülasyon ihbarı",
    value=f"{sim_incident_count}",
    border=True,
    height="stretch",
    help="Çalıştırılan deprem/sel/yangın senaryosunda üretilen sentetik ihbar sayısı.",
)
kpi_cols[2].metric(
    "Müsait saha ekibi / aktif depo",
    value=f"{available_teams_count} / {active_depots_count}",
    border=True,
    height="stretch",
    help="Örnek veri setindeki müsait saha ekibi ve sevkiyata açık stok deposu sayısı.",
)
kpi_cols[3].metric(
    "Kapalı yol segmenti",
    value=f"{default_closed_count + extra_closed_count}",
    border=True,
    height="stretch",
    help="Yol ağındaki varsayılan kapalı yollar ile aktif senaryoda kapanan segmentlerin toplamı.",
)

map_col, scenario_col = st.columns([2, 1])

# Sağ panel: Simülasyon senaryo kontrolleri (önce işlenir ki harita aynı çalıştırmada güncellensin)
with scenario_col.container(border=True, height="stretch"):
    st.subheader("Simülasyon senaryoları", icon=":material/play_arrow:")
    selected_disaster = st.segmented_control(
        "Senaryo seçimi",
        options=list(SIMULATION_SCENARIO_TYPES),
        default="Deprem",
        key="sim_scenario_type",
    )
    resolved_disaster = str(selected_disaster) if selected_disaster else "Deprem"

    selected_intensity = st.slider(
        "Simülasyon şiddeti",
        min_value=1,
        max_value=5,
        value=3,
        key="sim_intensity",
        help="1 (Hafif) ile 5 (Ekstrem) arasında sentetik etki şiddeti belirler.",
    )
    st.caption(
        f"Seçili seviye: **{selected_intensity} / 5 — {INTENSITY_LABELS[selected_intensity]}**"
    )

    btn_col1, btn_col2 = st.columns(2)
    run_clicked = btn_col1.button(
        "Simülasyonu başlat",
        icon=":material/play_arrow:",
        type="primary",
        width="stretch",
        key="run_simulation_btn",
    )
    clear_clicked = btn_col2.button(
        "Temizle",
        icon=":material/restart_alt:",
        width="stretch",
        key="clear_simulation_btn",
        disabled=active_sim is None,
    )

    if run_clicked:
        active_sim = run_disaster_simulation(
            disaster_type=resolved_disaster,
            intensity=int(selected_intensity),
        )
        st.session_state["active_simulation_result"] = active_sim
        st.success(
            f"{active_sim.disaster_type} simülasyonu (şiddet {active_sim.intensity}/5) oluşturuldu.",
            icon=":material/check_circle:",
        )
    elif clear_clicked:
        active_sim = None
        st.session_state["active_simulation_result"] = None
        st.info("Aktif simülasyon katmanı temizlendi.", icon=":material/info:")

    if active_sim is not None:
        st.divider()
        st.badge(
            f"Aktif senaryo: {active_sim.disaster_type} ({active_sim.intensity_label})",
            icon=":material/crisis_alert:",
            color="orange",
        )
        st.caption(active_sim.summary)
        st.markdown(
            f"- **Merkez üssü / odak:** {active_sim.epicenter_name}\n"
            f"- **Tahmini etkilenen:** {active_sim.total_affected_people} kişi\n"
            f"- **Ortalama risk puanı:** {active_sim.average_risk_score:.1f} / 100\n"
            f"- **Kritik ihbar sayısı:** {active_sim.critical_incident_count}\n"
            f"- **Önerilen birincil ekip:** {active_sim.recommended_team_name}\n"
            f"- **Güvenli rota:** {active_sim.recommended_route_summary}\n"
            f"- **Kaynak durumu:** {active_sim.resource_summary}"
        )
        if active_sim.extra_closed_edges:
            st.caption(
                f"Senaryo kaynaklı ek kapalı yol segmentleri: `{', '.join(active_sim.extra_closed_edges)}`"
            )
    else:
        st.divider()
        st.caption(
            "Bir afet türü ve şiddet seviyesi seçip **Simülasyonu başlat** düğmesine basın; "
            "sentetik ihbarlar, etki çemberleri, kapalı yollar ve Dijkstra güvenli rotası haritaya yansıtılır."
        )

    if not db_incidents:
        st.space("small")
        if st.button(
            "Örnek ihbarları veritabanına yükle",
            icon=":material/database:",
            width="stretch",
            key="map_seed_incidents_btn",
        ):
            inserted = seed_sample_incidents()
            st.success(f"{inserted} örnek simülasyon ihbarı veritabanına eklendi.")
            st.rerun()

# Sol panel: Folium harita ve katman kontrolleri
with map_col.container(border=True, height="stretch"):
    st.subheader("Operasyon haritası alanı", icon=":material/map:")

    selected_layers = st.pills(
        "Harita katmanları",
        options=list(MAP_LAYER_OPTIONS),
        selection_mode="multi",
        default=list(MAP_LAYER_OPTIONS),
        key="map_active_layers",
    )
    active_layers_tuple = tuple(selected_layers) if selected_layers else ()

    source_options = ["Veritabanı ihbarları", "Aktif simülasyon", "Birleşik görünüm"]
    default_source = "Birleşik görünüm" if active_sim is not None else "Veritabanı ihbarları"
    selected_source = st.segmented_control(
        "Harita veri kaynağı",
        options=source_options,
        default=default_source,
        key="map_data_source",
    )
    resolved_source = str(selected_source) if selected_source else default_source

    if resolved_source == "Aktif simülasyon" and active_sim is None:
        st.info(
            "Henüz aktif bir afet simülasyonu başlatılmadı. Sağ panelden Deprem, Sel veya Yangın "
            "senaryosu seçip **Simülasyonu başlat** düğmesine basabilirsiniz.",
            title="Aktif simülasyon katmanı yok",
            icon=":material/info:",
        )

    # Seçilen kaynağa göre haritada gösterilecek ihbarları ve rota planını belirle
    map_incidents: list[dict[str, object]] = []
    if resolved_source in ("Veritabanı ihbarları", "Birleşik görünüm"):
        map_incidents.extend(db_incidents)
    if resolved_source in ("Aktif simülasyon", "Birleşik görünüm") and active_sim is not None:
        map_incidents.extend(inc.to_incident_dict() for inc in active_sim.incidents)

    route_plan: RoutePlan | None = None
    extra_closed_edges: tuple[str, ...] = ()
    impact_zones = ()
    map_center = IZMIR_CENTER

    if active_sim is not None and resolved_source in ("Aktif simülasyon", "Birleşik görünüm"):
        route_plan = active_sim.primary_route_plan
        extra_closed_edges = active_sim.extra_closed_edges
        impact_zones = active_sim.impact_zones
        map_center = (active_sim.epicenter_latitude, active_sim.epicenter_longitude)
    elif db_incidents:
        route_plan = plan_route_for_incident(
            db_incidents[0],
            nodes=road_nodes,
            segments=road_segments,
            optimization_mode="Güvenli Rota",
        )

    fmap, map_stats = build_operations_map(
        incidents=map_incidents,
        teams=teams,
        depots=depots,
        road_nodes=road_nodes,
        road_segments=road_segments,
        route_plan=route_plan,
        impact_zones=impact_zones,
        extra_closed_edge_ids=extra_closed_edges,
        active_layers=active_layers_tuple,
        center=map_center,
    )
    map_html = render_map_html(fmap)

    st.iframe(
        map_html,
        width="stretch",
        height=520,
        alt=(
            f"İzmir operasyon haritası: {map_stats.incident_marker_count} ihbar noktası, "
            f"{map_stats.team_marker_count} saha ekibi, {map_stats.depot_marker_count} stok deposu, "
            f"{map_stats.route_segment_count} güvenli rota segmenti ve "
            f"{map_stats.impact_zone_count} etki alanı gösteriliyor."
        ),
    )

    st.caption(
        f"Aktif çizim özeti — İhbar: **{map_stats.incident_marker_count}** | "
        f"Ekip: **{map_stats.team_marker_count}** | Depo: **{map_stats.depot_marker_count}** | "
        f"Güvenli rota segmenti: **{map_stats.route_segment_count}** | "
        f"Kapalı yol: **{map_stats.closed_road_count}** | "
        f"Etki alanı: **{map_stats.impact_zone_count}**"
    )
    st.caption(
        "Gösterim rehberi — Kırmızı/Turuncu işaretçi: Kritik/Yüksek ihbar | Mavi işaretçi: Saha ekibi | "
        "Yeşil ev simgesi: Aktif stok deposu | Yeşil çizgi: Dijkstra ana güvenli rota | "
        "Kesikli kırmızı çizgi: Kapalı yol segmenti | Renkli çember: Simülasyon etki alanı."
    )

# Aktif simülasyon detay tabloları
if active_sim is not None:
    with st.container(border=True):
        st.subheader(
            f"Simülasyon senaryosu detayları — {active_sim.title}",
            icon=":material/analytics:",
        )

        sim_incidents_df = pd.DataFrame(
            [
                {
                    "Kod": inc.sim_id,
                    "Başlık": inc.title,
                    "Konum": inc.location,
                    "Aciliyet": inc.severity,
                    "Öncelik": inc.priority_level,
                    "Risk puanı": inc.risk_score,
                    "Etkilenen kişi": inc.affected_people,
                }
                for inc in active_sim.incidents
            ]
        )
        st.dataframe(
            sim_incidents_df,
            hide_index=True,
            width="stretch",
            alt=(
                f"{active_sim.disaster_type} simülasyonu kapsamında üretilen "
                f"{len(active_sim.incidents)} sentetik ihbarın aciliyet, risk puanı ve etkilenen kişi tablosu."
            ),
        )

        zone_df = pd.DataFrame(
            [
                {
                    "Bölge kodu": zone.zone_id,
                    "Etki alanı": zone.name,
                    "Konum": zone.location,
                    "Risk seviyesi": zone.risk_level,
                    "Yarıçap (m)": zone.radius_meters,
                    "Özet": zone.summary,
                }
                for zone in active_sim.impact_zones
            ]
        )
        st.dataframe(
            zone_df,
            hide_index=True,
            width="stretch",
            alt=(
                f"{active_sim.disaster_type} simülasyonuna ait "
                f"{len(active_sim.impact_zones)} coğrafi etki alanının yarıçap ve risk seviyesi özeti."
            ),
        )

        for note in active_sim.safety_notes:
            st.info(note, icon=":material/verified_user:")

# Şeffaflık ve sınırlamalar paneli (FAZ 06–11 deseniyle uyumlu)
show_limitations = st.toggle(
    "Harita ve simülasyon sınırlamalarını göster",
    value=False,
    key="show_simulation_limitations",
)
if show_limitations:
    st.warning(
        "\n".join(f"- {item}" for item in SIMULATION_LIMITATIONS),
        title="Harita ve simülasyon sınırlamaları (FAZ 12)",
        icon=":material/info:",
    )
