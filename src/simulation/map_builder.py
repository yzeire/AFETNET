"""AFETNET Folium harita oluşturucu (FAZ 12).

İhbar noktalarını, saha ekiplerini, stok depolarını, örnek yol ağını ve
aktif simülasyon katmanlarını Folium haritası üzerinde görselleştirir.
"""

from __future__ import annotations

from collections.abc import Collection, Mapping, Sequence
import html
from typing import Any

import folium

from src.agents.resource_manager import ResourceDepot, load_resource_depots
from src.agents.route_planner import (
    RoadNode,
    RoadSegment,
    RoutePlan,
    load_road_network,
)
from src.agents.team_coordinator import (
    FieldTeam,
    _resolve_incident_coords,
    load_field_teams,
)
from src.simulation.scenarios import DisasterSimulationResult

IZMIR_CENTER: tuple[float, float] = (38.4237, 27.1428)

MAP_LAYER_OPTIONS: tuple[str, ...] = (
    "İhbar noktaları",
    "Saha ekipleri",
    "Stok depoları",
    "Güvenli rotalar",
)

SEVERITY_COLORS: dict[str, str] = {
    "Kritik": "red",
    "Yüksek": "orange",
    "Orta": "cadetblue",
    "Düşük": "green",
}

ROAD_STATUS_COLORS: dict[str, str] = {
    "Açık": "#16a34a",
    "Riskli": "#f59e0b",
    "Kapalı": "#dc2626",
}


def build_operations_map(
    *,
    incidents: Sequence[Mapping[str, Any]] = (),
    teams: Sequence[FieldTeam] | None = None,
    depots: Sequence[ResourceDepot] | None = None,
    road_nodes: Sequence[RoadNode] | None = None,
    road_segments: Sequence[RoadSegment] | None = None,
    simulation: DisasterSimulationResult | None = None,
    highlighted_route: RoutePlan | None = None,
    active_layers: Collection[str] = MAP_LAYER_OPTIONS,
) -> folium.Map:
    """Seçili katmanlara göre AFETNET Folium operasyon haritasını oluşturur."""
    center = (
        (simulation.epicenter_lat, simulation.epicenter_lon)
        if simulation is not None
        else IZMIR_CENTER
    )
    fmap = folium.Map(
        location=center,
        zoom_start=11,
        tiles="OpenStreetMap",
        control_scale=True,
    )
    enabled = set(active_layers)

    # 1. İhbar noktaları + aktif simülasyon katmanı
    if "İhbar noktaları" in enabled:
        incident_group = folium.FeatureGroup(name="İhbar noktaları", show=True)
        for inc in incidents:
            coords = _resolve_incident_coords(inc)
            if coords is None:
                continue
            lat, lon = coords
            severity = str(inc.get("severity", "Orta")).strip()
            color = SEVERITY_COLORS.get(severity, "cadetblue")
            safe_id = html.escape(str(inc.get("id", "-")))
            safe_title = html.escape(str(inc.get("title", "İhbar")))
            safe_type = html.escape(str(inc.get("disaster_type", "-")))
            safe_severity = html.escape(severity)
            safe_location = html.escape(str(inc.get("location", "-")))
            safe_affected = html.escape(str(inc.get("affected_people", 0)))
            popup_html = (
                f"<b>#{safe_id} · {safe_title}</b><br>"
                f"Tür: {safe_type}<br>"
                f"Aciliyet: {safe_severity}<br>"
                f"Konum: {safe_location}<br>"
                f"Etkilenen: {safe_affected} kişi"
            )
            folium.Marker(
                location=(lat, lon),
                popup=folium.Popup(popup_html, max_width=280),
                tooltip=f"{safe_type} – {safe_title}",
                icon=folium.Icon(color=color, icon="exclamation-sign"),
            ).add_to(incident_group)

        if simulation is not None:
            # Simülasyon etki çemberi
            sim_color = (
                "#dc2626"
                if simulation.disaster_type == "Yangın"
                else ("#2563eb" if simulation.disaster_type == "Sel" else "#ea580c")
            )
            folium.Circle(
                location=(simulation.epicenter_lat, simulation.epicenter_lon),
                radius=simulation.impact_radius_km * 1000.0,
                color=sim_color,
                fill=True,
                fill_opacity=0.12,
                tooltip=f"{simulation.scenario_title} ({simulation.impact_radius_km:.1f} km etki alanı)",
            ).add_to(incident_group)

            for pt in simulation.simulated_incidents:
                popup_html = (
                    f"<b>[SİMÜLASYON] {pt.title}</b><br>"
                    f"Kod: {pt.code} · Tür: {pt.disaster_type}<br>"
                    f"Aciliyet: {pt.severity} · Etkilenen: ~{pt.affected_people} kişi<br>"
                    f"{pt.description}"
                )
                folium.CircleMarker(
                    location=(pt.latitude, pt.longitude),
                    radius=10,
                    color=sim_color,
                    fill=True,
                    fill_color=sim_color,
                    fill_opacity=0.65,
                    popup=folium.Popup(popup_html, max_width=280),
                    tooltip=f"Simülasyon: {pt.title}",
                ).add_to(incident_group)

        incident_group.add_to(fmap)

    # 2. Saha ekipleri katmanı
    if "Saha ekipleri" in enabled:
        field_teams = tuple(teams) if teams is not None else load_field_teams()
        team_group = folium.FeatureGroup(name="Saha ekipleri", show=True)
        for team in field_teams:
            t_color = "green" if team.status == "Müsait" else ("orange" if team.status == "Hazırlıkta" else "gray")
            popup_html = (
                f"<b>{team.name} ({team.team_id})</b><br>"
                f"Uzmanlık: {team.team_type}<br>"
                f"Durum: {team.status}<br>"
                f"Kapasite: {team.capacity_people} kişi · Çıkış: ~{team.response_minutes} dk"
            )
            folium.Marker(
                location=(team.latitude, team.longitude),
                popup=folium.Popup(popup_html, max_width=260),
                tooltip=f"Ekip: {team.team_id} ({team.team_type} · {team.status})",
                icon=folium.Icon(color=t_color, icon="user"),
            ).add_to(team_group)
        team_group.add_to(fmap)

    # 3. Stok depoları katmanı
    if "Stok depoları" in enabled:
        resource_depots = tuple(depots) if depots is not None else load_resource_depots()
        depot_group = folium.FeatureGroup(name="Stok depoları", show=True)
        for depot in resource_depots:
            d_color = "blue" if depot.status == "Aktif" else ("orange" if depot.status == "Sınırlı" else "darkred")
            popup_html = (
                f"<b>{depot.name} ({depot.depot_id})</b><br>"
                f"Durum: {depot.status} · Hazırlık: {depot.dispatch_minutes} dk<br>"
                f"Su: {depot.stock.get('su', 0)} L · Gıda: {depot.stock.get('gida', 0)} Paket<br>"
                f"İlaç: {depot.stock.get('ilac', 0)} Kit · Battaniye: {depot.stock.get('battaniye', 0)} Adet"
            )
            folium.Marker(
                location=(depot.latitude, depot.longitude),
                popup=folium.Popup(popup_html, max_width=280),
                tooltip=f"Depo: {depot.depot_id} ({depot.status})",
                icon=folium.Icon(color=d_color, icon="home"),
            ).add_to(depot_group)
        depot_group.add_to(fmap)

    # 4. Yol ağı ve güvenli rotalar katmanı
    if "Güvenli rotalar" in enabled:
        if road_nodes is None or road_segments is None:
            loaded_nodes, loaded_segments = load_road_network()
            nodes_seq = tuple(road_nodes) if road_nodes is not None else loaded_nodes
            segments_seq = tuple(road_segments) if road_segments is not None else loaded_segments
        else:
            nodes_seq = tuple(road_nodes)
            segments_seq = tuple(road_segments)

        node_by_id = {n.node_id: n for n in nodes_seq}
        sim_closed = set(simulation.closed_edge_ids) if simulation is not None else set()
        route_group = folium.FeatureGroup(name="Güvenli rotalar", show=True)

        for seg in segments_seq:
            src_node = node_by_id.get(seg.source)
            dst_node = node_by_id.get(seg.target)
            if src_node is None or dst_node is None:
                continue
            effective_status = "Kapalı" if seg.edge_id in sim_closed else seg.status
            line_color = ROAD_STATUS_COLORS.get(effective_status, "#64748b")
            dash = "6, 6" if effective_status == "Kapalı" else None
            folium.PolyLine(
                locations=[
                    (src_node.latitude, src_node.longitude),
                    (dst_node.latitude, dst_node.longitude),
                ],
                color=line_color,
                weight=3,
                opacity=0.65,
                dash_array=dash,
                tooltip=f"{seg.edge_id} · {seg.road_name} ({effective_status} · {seg.distance_km:.1f} km)",
            ).add_to(route_group)

        if (
            highlighted_route is not None
            and highlighted_route.reachable
            and highlighted_route.primary_route is not None
        ):
            coords_chain = [
                (node_by_id[nid].latitude, node_by_id[nid].longitude)
                for nid in highlighted_route.primary_route.node_ids
                if nid in node_by_id
            ]
            if len(coords_chain) >= 2:
                folium.PolyLine(
                    locations=coords_chain,
                    color="#1d4ed8",
                    weight=6,
                    opacity=0.95,
                    tooltip=(
                        f"Önerilen güvenli rota: {' → '.join(highlighted_route.primary_route.node_names)} "
                        f"(~{highlighted_route.primary_route.total_minutes:.0f} dk)"
                    ),
                ).add_to(route_group)

        route_group.add_to(fmap)

    folium.LayerControl(collapsed=True).add_to(fmap)
    return fmap


def render_map_html(fmap: folium.Map) -> str:
    """Folium haritasını Streamlit `st.iframe` ile gömülebilir HTML string olarak döndürür."""
    return str(fmap.get_root().render())
