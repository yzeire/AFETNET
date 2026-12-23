"""AFETNET Folium harita oluşturucu (FAZ 12).

İhbar noktaları, saha ekipleri, stok depoları, Dijkstra güvenli/alternatif
rotalar, kapalı yol segmentleri ve simülasyon etki alanlarını tek bir
Folium haritasında katmanlı olarak görselleştirir.
"""

from __future__ import annotations

from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
import html
from typing import Any

import folium

from src.agents import FieldTeam, ResourceDepot, RoadNode, RoadSegment, RoutePlan
from src.agents.team_coordinator import _resolve_incident_coords
from src.simulation.scenarios import ImpactZone

IZMIR_CENTER: tuple[float, float] = (38.435, 27.142)
DEFAULT_MAP_ZOOM = 10

MAP_LAYER_OPTIONS: tuple[str, ...] = (
    "İhbar noktaları",
    "Saha ekipleri",
    "Stok depoları",
    "Güvenli rotalar",
    "Etki alanları",
)

_SEVERITY_COLORS: dict[str, str] = {
    "Kritik": "red",
    "Yüksek": "orange",
    "Orta": "cadetblue",
    "Düşük": "green",
}

_DISASTER_ICONS: dict[str, str] = {
    "Deprem": "exclamation-sign",
    "Sel": "tint",
    "Yangın": "fire",
}

_DEPOT_STATUS_COLORS: dict[str, str] = {
    "Aktif": "darkgreen",
    "Sınırlı": "orange",
    "Kapalı": "gray",
}

_TEAM_STATUS_COLORS: dict[str, str] = {
    "Müsait": "blue",
    "Hazırlıkta": "darkblue",
    "Görevde": "purple",
}


@dataclass(frozen=True)
class MapRenderStats:
    """Harita üzerine çizilen katman ve öğe sayıları özeti."""

    incident_marker_count: int
    team_marker_count: int
    depot_marker_count: int
    route_segment_count: int
    closed_road_count: int
    impact_zone_count: int
    active_layers: tuple[str, ...]


def resolve_incident_coordinates(incident: Mapping[str, Any]) -> tuple[float, float]:
    """İhbarın enlem/boylam bilgisini çözer; eksikse ilçe koordinatına veya İzmir merkezine döner."""
    coords = _resolve_incident_coords(incident)
    if coords is not None:
        return coords
    return IZMIR_CENTER


def _esc(value: Any) -> str:
    """Popup ve tooltip metinlerini XSS riskine karşı HTML kaçışından geçirir."""
    return html.escape(str(value if value is not None else "—"), quote=True)


def build_operations_map(
    *,
    incidents: Sequence[Mapping[str, Any]] = (),
    teams: Sequence[FieldTeam] = (),
    depots: Sequence[ResourceDepot] = (),
    road_nodes: Sequence[RoadNode] = (),
    road_segments: Sequence[RoadSegment] = (),
    route_plan: RoutePlan | None = None,
    impact_zones: Sequence[ImpactZone] = (),
    extra_closed_edge_ids: Collection[str] = (),
    active_layers: Collection[str] | None = None,
    center: tuple[float, float] | None = None,
    zoom_start: int = DEFAULT_MAP_ZOOM,
) -> tuple[folium.Map, MapRenderStats]:
    """Katmanlı AFETNET operasyon Folium haritasını ve çizim istatistiklerini üretir."""
    selected_layers = (
        tuple(layer for layer in MAP_LAYER_OPTIONS if layer in set(active_layers))
        if active_layers is not None
        else MAP_LAYER_OPTIONS
    )
    layer_set = set(selected_layers)

    resolved_center = center if center is not None else IZMIR_CENTER
    fmap = folium.Map(
        location=[resolved_center[0], resolved_center[1]],
        zoom_start=zoom_start,
        tiles="OpenStreetMap",
        control_scale=True,
    )

    incident_count = 0
    team_count = 0
    depot_count = 0
    route_seg_count = 0
    closed_road_count = 0
    zone_count = 0

    # 1. Etki alanları (altta görünmesi için önce çizilir)
    if "Etki alanları" in layer_set and impact_zones:
        zone_group = folium.FeatureGroup(name="Etki alanları", show=True)
        for zone in impact_zones:
            popup_html = (
                f"<div style='min-width:200px;font-family:sans-serif;font-size:12px;'>"
                f"<strong>{_esc(zone.name)}</strong><br>"
                f"Konum: {_esc(zone.location)}<br>"
                f"Risk seviyesi: <strong>{_esc(zone.risk_level)}</strong><br>"
                f"Yarıçap: {zone.radius_meters} m<br>"
                f"<span>{_esc(zone.summary)}</span>"
                f"</div>"
            )
            folium.Circle(
                location=[zone.latitude, zone.longitude],
                radius=zone.radius_meters,
                color=zone.color,
                fill=True,
                fill_color=zone.color,
                fill_opacity=0.22,
                weight=2,
                tooltip=f"Etki alanı: {_esc(zone.name)} ({_esc(zone.risk_level)})",
                popup=folium.Popup(popup_html, max_width=280),
            ).add_to(zone_group)
            zone_count += 1
        zone_group.add_to(fmap)

    # 2. Güvenli rotalar ve kapalı yol segmentleri
    if "Güvenli rotalar" in layer_set and road_nodes:
        route_group = folium.FeatureGroup(name="Güvenli rotalar ve kapalı yollar", show=True)
        node_lookup = {node.node_id: node for node in road_nodes}
        closed_id_set = {str(eid).strip() for eid in extra_closed_edge_ids}
        if route_plan is not None:
            closed_id_set.update(edge.edge_id for edge in route_plan.excluded_edges)

        for seg in road_segments:
            is_closed = seg.status == "Kapalı" or seg.edge_id in closed_id_set
            if not is_closed:
                continue
            src_node = node_lookup.get(seg.source)
            dst_node = node_lookup.get(seg.target)
            if src_node is None or dst_node is None:
                continue
            reason = seg.closure_reason or "Simülasyon senaryosu nedeniyle kapalı segment."
            popup_html = (
                f"<div style='min-width:200px;font-family:sans-serif;font-size:12px;'>"
                f"<strong>Kapalı Yol: {_esc(seg.road_name)}</strong><br>"
                f"Segment: {_esc(seg.edge_id)} ({seg.distance_km:.1f} km)<br>"
                f"Gerekçe: {_esc(reason)}"
                f"</div>"
            )
            folium.PolyLine(
                locations=[
                    [src_node.latitude, src_node.longitude],
                    [dst_node.latitude, dst_node.longitude],
                ],
                color="#b91c1c",
                weight=4,
                opacity=0.85,
                dash_array="8 6",
                tooltip=f"Kapalı yol: {_esc(seg.road_name)} ({_esc(seg.edge_id)})",
                popup=folium.Popup(popup_html, max_width=280),
            ).add_to(route_group)
            closed_road_count += 1

        if route_plan is not None and route_plan.reachable and route_plan.primary_route is not None:
            # Alternatif rota (varsa kesikli mavi)
            if route_plan.alternative_routes:
                alt = route_plan.alternative_routes[0]
                alt_coords = [
                    [node_lookup[nid].latitude, node_lookup[nid].longitude]
                    for nid in alt.node_ids
                    if nid in node_lookup
                ]
                if len(alt_coords) >= 2:
                    folium.PolyLine(
                        locations=alt_coords,
                        color="#2563eb",
                        weight=4,
                        opacity=0.65,
                        dash_array="6 6",
                        tooltip=(
                            f"Alternatif rota: {alt.total_distance_km:.1f} km, "
                            f"~{alt.total_minutes:.0f} dk"
                        ),
                    ).add_to(route_group)

            # Ana güvenli rota (kalın yeşil)
            for step in route_plan.primary_route.steps:
                src_node = node_lookup.get(step.from_node_id)
                dst_node = node_lookup.get(step.to_node_id)
                if src_node is None or dst_node is None:
                    continue
                popup_html = (
                    f"<div style='min-width:200px;font-family:sans-serif;font-size:12px;'>"
                    f"<strong>Güvenli Rota Adımı: {_esc(step.road_name)}</strong><br>"
                    f"Güzergâh: {_esc(step.from_name)} → {_esc(step.to_name)}<br>"
                    f"Mesafe: {step.distance_km:.1f} km | Süre: ~{step.estimated_minutes:.0f} dk<br>"
                    f"Durum: {_esc(step.status)}"
                    f"</div>"
                )
                folium.PolyLine(
                    locations=[
                        [src_node.latitude, src_node.longitude],
                        [dst_node.latitude, dst_node.longitude],
                    ],
                    color="#059669",
                    weight=6,
                    opacity=0.92,
                    tooltip=(
                        f"Ana rota: {_esc(step.road_name)} "
                        f"({step.distance_km:.1f} km, ~{step.estimated_minutes:.0f} dk)"
                    ),
                    popup=folium.Popup(popup_html, max_width=280),
                ).add_to(route_group)
                route_seg_count += 1

        route_group.add_to(fmap)

    # 3. Stok depoları
    if "Stok depoları" in layer_set and depots:
        depot_group = folium.FeatureGroup(name="Stok depoları", show=True)
        for depot in depots:
            marker_color = _DEPOT_STATUS_COLORS.get(depot.status, "gray")
            popup_html = (
                f"<div style='min-width:210px;font-family:sans-serif;font-size:12px;'>"
                f"<strong>{_esc(depot.name)}</strong> ({_esc(depot.depot_id)})<br>"
                f"Konum: {_esc(depot.location)}<br>"
                f"Durum: <strong>{_esc(depot.status)}</strong> | Çıkış: {depot.dispatch_minutes} dk<br>"
                f"Stok — Su: {depot.stock.get('su', 0)} L | Gıda: {depot.stock.get('gida', 0)} | "
                f"İlaç: {depot.stock.get('ilac', 0)} | Battaniye: {depot.stock.get('battaniye', 0)}"
                f"</div>"
            )
            folium.Marker(
                location=[depot.latitude, depot.longitude],
                tooltip=f"Depo: {_esc(depot.name)} ({_esc(depot.status)})",
                popup=folium.Popup(popup_html, max_width=290),
                icon=folium.Icon(color=marker_color, icon="home", prefix="glyphicon"),
            ).add_to(depot_group)
            depot_count += 1
        depot_group.add_to(fmap)

    # 4. Saha ekipleri
    if "Saha ekipleri" in layer_set and teams:
        team_group = folium.FeatureGroup(name="Saha ekipleri", show=True)
        for idx, team in enumerate(teams):
            # Aynı ilçe merkezinde üst üste binmeyi azaltmak için çok küçük deterministik kaydırma
            lat_offset = ((idx % 3) - 1) * 0.0022
            lon_offset = (((idx // 3) % 3) - 1) * 0.0022
            marker_color = _TEAM_STATUS_COLORS.get(team.status, "blue")
            popup_html = (
                f"<div style='min-width:210px;font-family:sans-serif;font-size:12px;'>"
                f"<strong>{_esc(team.name)}</strong> ({_esc(team.team_id)})<br>"
                f"Uzmanlık: {_esc(team.team_type)}<br>"
                f"Üs: {_esc(team.base_location)}<br>"
                f"Durum: <strong>{_esc(team.status)}</strong> | "
                f"Personel: {team.personnel_count} | Kapasite: {team.capacity_people} kişi"
                f"</div>"
            )
            folium.Marker(
                location=[team.latitude + lat_offset, team.longitude + lon_offset],
                tooltip=f"Ekip: {_esc(team.name)} ({_esc(team.team_type)} — {_esc(team.status)})",
                popup=folium.Popup(popup_html, max_width=290),
                icon=folium.Icon(color=marker_color, icon="user", prefix="glyphicon"),
            ).add_to(team_group)
            team_count += 1
        team_group.add_to(fmap)

    # 5. İhbar noktaları (en üstte görünür)
    if "İhbar noktaları" in layer_set and incidents:
        incident_group = folium.FeatureGroup(name="İhbar noktaları", show=True)
        for idx, inc in enumerate(incidents):
            lat, lon = resolve_incident_coordinates(inc)
            # Birden fazla ihbar aynı ilçe merkezindeyse hafif deterministik kaydırma
            if inc.get("latitude") is None or inc.get("longitude") is None:
                lat += ((idx % 3) - 1) * 0.003
                lon += (((idx // 3) % 3) - 1) * 0.003
            severity = str(inc.get("severity", "Orta"))
            disaster_type = str(inc.get("disaster_type", "Deprem"))
            marker_color = _SEVERITY_COLORS.get(severity, "cadetblue")
            marker_icon = _DISASTER_ICONS.get(disaster_type, "info-sign")
            risk_val = inc.get("risk_score")
            risk_text = f"{float(risk_val):.1f}/100" if risk_val is not None else "—"
            source_tag = "Simülasyon Senaryosu" if inc.get("is_simulation") else "Veritabanı Kaydı"

            popup_html = (
                f"<div style='min-width:220px;font-family:sans-serif;font-size:12px;'>"
                f"<strong>{_esc(inc.get('title', 'İhbar'))}</strong><br>"
                f"Kaynak: {_esc(source_tag)}<br>"
                f"Tür: {_esc(disaster_type)} | Aciliyet: <strong>{_esc(severity)}</strong><br>"
                f"Risk Puanı: {_esc(risk_text)} | Etkilenen: {_esc(inc.get('affected_people', 0))} kişi<br>"
                f"Konum: {_esc(inc.get('location', '—'))}<br>"
                f"Durum: {_esc(inc.get('status', 'Yeni'))}"
                f"</div>"
            )
            folium.Marker(
                location=[lat, lon],
                tooltip=(
                    f"[{_esc(disaster_type)} / {_esc(severity)}] "
                    f"{_esc(inc.get('title', 'İhbar'))} ({_esc(inc.get('location', '—'))})"
                ),
                popup=folium.Popup(popup_html, max_width=300),
                icon=folium.Icon(color=marker_color, icon=marker_icon, prefix="glyphicon"),
            ).add_to(incident_group)
            incident_count += 1
        incident_group.add_to(fmap)

    folium.LayerControl(collapsed=True).add_to(fmap)

    stats = MapRenderStats(
        incident_marker_count=incident_count,
        team_marker_count=team_count,
        depot_marker_count=depot_count,
        route_segment_count=route_seg_count,
        closed_road_count=closed_road_count,
        impact_zone_count=zone_count,
        active_layers=selected_layers,
    )
    return fmap, stats


def render_map_html(fmap: folium.Map) -> str:
    """Folium haritasını `st.iframe` ile gömülebilir bağımsız HTML dizesine dönüştürür."""
    return str(fmap.get_root().render())
