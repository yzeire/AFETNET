"""AFETNET Folium harita oluşturucu.

İhbar noktalarını, saha ekiplerini, stok depolarını, örnek yol ağını ve
aktif simülasyon katmanlarını ihbarların gerçek Türkiye il/ilçe koordinatlarıyla
Folium haritası üzerinde görselleştirir.
"""

from __future__ import annotations

from collections.abc import Collection, Mapping, Sequence
import html
import math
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
    load_field_teams,
)
from src.simulation.geocoding import (
    TURKEY_CENTER,
    is_izmir_location,
    resolve_incident_coordinates,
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

DISASTER_ICON_BY_TYPE: dict[str, str] = {
    "Deprem": "warning-sign",
    "Sel": "tint",
    "Yangın": "fire",
}

ROAD_STATUS_COLORS: dict[str, str] = {
    "Açık": "#16a34a",
    "Riskli": "#f59e0b",
    "Kapalı": "#dc2626",
}


def _spread_duplicate_coords(
    resolved_items: list[tuple[Mapping[str, Any], float, float]],
) -> list[tuple[Mapping[str, Any], float, float]]:
    """Aynı koordinata düşen birden fazla ihbarı haritada ayrı seçilebilmesi için hafifçe ayırır."""
    buckets: dict[tuple[float, float], list[int]] = {}
    for idx, (_inc, lat, lon) in enumerate(resolved_items):
        key = (round(lat, 4), round(lon, 4))
        buckets.setdefault(key, []).append(idx)

    adjusted = list(resolved_items)
    for indices in buckets.values():
        if len(indices) <= 1:
            continue
        step = (2.0 * math.pi) / len(indices)
        radius_deg = 0.0022  # ~240 metre
        for pos, idx in enumerate(indices):
            inc, lat, lon = resolved_items[idx]
            angle = pos * step
            adjusted[idx] = (
                inc,
                round(lat + math.sin(angle) * radius_deg, 5),
                round(lon + math.cos(angle) * radius_deg, 5),
            )
    return adjusted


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
    focus_incident: Mapping[str, Any] | None = None,
) -> folium.Map:
    """Seçili katmanlara ve ihbar koordinatlarına göre Folium operasyon haritasını oluşturur."""
    raw_resolved: list[tuple[Mapping[str, Any], float, float]] = []
    for inc in incidents:
        coords = resolve_incident_coordinates(inc)
        if coords is not None:
            raw_resolved.append((inc, coords[0], coords[1]))

    resolved_incidents = _spread_duplicate_coords(raw_resolved)

    focus_coords = (
        resolve_incident_coordinates(focus_incident) if focus_incident is not None else None
    )
    focus_id = focus_incident.get("id") if focus_incident is not None else None

    # Harita merkez ve yakınlaştırma kararı:
    # 1. Aktif simülasyon varsa simülasyon merkezine odaklan
    # 2. Odaklanılacak tekil ihbar seçildiyse o şehre yakınlaş
    # 3. İhbarlar varsa tek şehirse yakınlaş, birden fazla şehirse tümünü sığdır
    # 4. Hiç kayıt yoksa Türkiye genel görünümü
    fit_points: list[tuple[float, float]] = []
    if simulation is not None:
        center = (simulation.epicenter_lat, simulation.epicenter_lon)
        zoom_start = 12
    elif focus_coords is not None:
        center = focus_coords
        zoom_start = 12
    elif resolved_incidents:
        lats = [lat for _inc, lat, _lon in resolved_incidents]
        lons = [lon for _inc, _lat, lon in resolved_incidents]
        center = (sum(lats) / len(lats), sum(lons) / len(lons))
        lat_span = max(lats) - min(lats)
        lon_span = max(lons) - min(lons)
        if len(resolved_incidents) == 1 or (lat_span < 0.25 and lon_span < 0.25):
            zoom_start = 12
        else:
            zoom_start = 7
            fit_points = [(lat, lon) for _inc, lat, lon in resolved_incidents]
    else:
        center = TURKEY_CENTER
        zoom_start = 6

    fmap = folium.Map(
        location=center,
        zoom_start=zoom_start,
        tiles="OpenStreetMap",
        control_scale=True,
    )
    enabled = set(active_layers)

    # 1. İhbar noktaları + aktif simülasyon katmanı
    if "İhbar noktaları" in enabled:
        incident_group = folium.FeatureGroup(name="İhbar noktaları", show=True)
        for inc, lat, lon in resolved_incidents:
            severity = str(inc.get("severity", "Orta")).strip()
            disaster_type = str(inc.get("disaster_type", "-")).strip()
            color = SEVERITY_COLORS.get(severity, "cadetblue")
            icon_name = DISASTER_ICON_BY_TYPE.get(disaster_type, "exclamation-sign")
            safe_id = html.escape(str(inc.get("id", "-")))
            safe_title = html.escape(str(inc.get("title", "İhbar")))
            safe_type = html.escape(disaster_type)
            safe_severity = html.escape(severity)
            safe_location = html.escape(str(inc.get("location", "-")))
            safe_affected = html.escape(str(inc.get("affected_people", 0)))
            popup_html = (
                f"<b>#{safe_id} · {safe_title}</b><br>"
                f"Tür: {safe_type}<br>"
                f"Aciliyet: {safe_severity}<br>"
                f"Konum: {safe_location}<br>"
                f"Koordinat: {lat:.4f}, {lon:.4f}<br>"
                f"Etkilenen: {safe_affected} kişi"
            )
            if focus_id is not None and inc.get("id") == focus_id:
                folium.CircleMarker(
                    location=(lat, lon),
                    radius=18,
                    color="#ef4444",
                    weight=3,
                    fill=True,
                    fill_color="#ef4444",
                    fill_opacity=0.18,
                ).add_to(incident_group)

            folium.Marker(
                location=(lat, lon),
                popup=folium.Popup(popup_html, max_width=280),
                tooltip=f"#{safe_id} · {safe_type} ({safe_location}) – {safe_title}",
                icon=folium.Icon(color=color, icon=icon_name),
            ).add_to(incident_group)

        if simulation is not None:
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
                safe_pt_title = html.escape(pt.title)
                safe_pt_code = html.escape(pt.code)
                safe_pt_loc = html.escape(pt.location)
                safe_pt_desc = html.escape(pt.description)
                popup_html = (
                    f"<b>[SİMÜLASYON] {safe_pt_title}</b><br>"
                    f"Kod: {safe_pt_code} · Tür: {html.escape(pt.disaster_type)}<br>"
                    f"Konum: {safe_pt_loc}<br>"
                    f"Aciliyet: {html.escape(pt.severity)} · Etkilenen: ~{pt.affected_people} kişi<br>"
                    f"{safe_pt_desc}"
                )
                folium.CircleMarker(
                    location=(pt.latitude, pt.longitude),
                    radius=10,
                    color=sim_color,
                    fill=True,
                    fill_color=sim_color,
                    fill_opacity=0.65,
                    popup=folium.Popup(popup_html, max_width=280),
                    tooltip=f"Simülasyon: {safe_pt_title}",
                ).add_to(incident_group)

        incident_group.add_to(fmap)

    # 2. Saha ekipleri katmanı
    if "Saha ekipleri" in enabled:
        field_teams = tuple(teams) if teams is not None else load_field_teams()
        team_group = folium.FeatureGroup(name="Saha ekipleri", show=True)
        for team in field_teams:
            t_color = (
                "green"
                if team.status == "Müsait"
                else ("orange" if team.status == "Hazırlıkta" else "gray")
            )
            popup_html = (
                f"<b>{html.escape(team.name)} ({html.escape(team.team_id)})</b><br>"
                f"Uzmanlık: {html.escape(team.team_type)}<br>"
                f"Durum: {html.escape(team.status)}<br>"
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
            d_color = (
                "blue"
                if depot.status == "Aktif"
                else ("orange" if depot.status == "Sınırlı" else "darkred")
            )
            popup_html = (
                f"<b>{html.escape(depot.name)} ({html.escape(depot.depot_id)})</b><br>"
                f"Durum: {html.escape(depot.status)} · Hazırlık: {depot.dispatch_minutes} dk<br>"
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
            and (
                focus_coords is None
                or is_izmir_location(
                    str(focus_incident.get("location", "")) if focus_incident else None,
                    focus_coords,
                )
            )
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

    if fit_points:
        fmap.fit_bounds(fit_points, padding=(40, 40))

    folium.LayerControl(collapsed=True).add_to(fmap)
    return fmap


def render_map_html(fmap: folium.Map) -> str:
    """Folium haritasını Streamlit `st.iframe` ile gömülebilir HTML string olarak döndürür."""
    return str(fmap.get_root().render())
