"""AFETNET rota hesaplama ajanı (FAZ 09).

NetworkX tabanlı örnek yol ağı grafı üzerinde Dijkstra algoritmasıyla
kapalı yolları dışlayarak en kısa veya en güvenli alternatif rotayı
ve tahmini varış süresini hesaplar.
"""

from __future__ import annotations

from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from itertools import islice
import json
from pathlib import Path
from typing import Any

import networkx as nx

from src.agents.team_coordinator import (
    _haversine_km,
    _parse_city_district,
    _resolve_incident_coords,
)

DEFAULT_ROAD_NETWORK_PATH = (
    Path(__file__).resolve().parents[2] / "data" / "sample_road_network.json"
)

ROAD_STATUSES: tuple[str, ...] = ("Açık", "Riskli", "Kapalı")
OPTIMIZATION_MODES: tuple[str, ...] = ("Güvenli Rota", "En Kısa Süre", "En Kısa Mesafe")

DEFAULT_HUB_NODE_IDS: tuple[str, ...] = ("IZM-BAYRAKLI", "IZM-BORNOVA", "IZM-KONAK")

ROUTE_AGENT_LIMITATIONS: tuple[str, ...] = (
    "Örnek yol ağı grafı: Düğüm, mesafe, süre ve yol kapanma bilgileri İzmir ilçelerini temsil eden statik simülasyon grafından okunur; gerçek zamanlı trafik, GPS veya Karayolları/AFAD canlı yol verisi yoktur.",
    "Deterministik ağırlık modeli: Dijkstra algoritması yalnızca tanımlı süre, mesafe ve risk cezası ağırlıklarıyla çalışır; anlık artçı sarsıntı, yangın rüzgâr yönü değişimi veya araç tonaj kısıtları otomatik güncellenmez.",
    "İnsan onayı zorunluluğu: Önerilen ana ve alternatif rotalar yalnızca karar destek amaçlıdır; yetkili insan onayı ve saha teyidi olmadan sevkiyat güzergâhı kesinleştirilmez.",
)


@dataclass(frozen=True)
class RoadNode:
    """Örnek yol ağı üzerindeki ilçe/lojistik düğümü."""

    node_id: str
    name: str
    district: str
    location: str
    latitude: float
    longitude: float
    node_type: str = "İlçe Merkezi"


@dataclass(frozen=True)
class RoadSegment:
    """İki düğüm arasındaki örnek yol bağlantısı ve kenar ağırlıkları."""

    edge_id: str
    source: str
    target: str
    road_name: str
    distance_km: float
    travel_minutes: float
    road_type: str
    status: str
    risk_penalty_minutes: float = 0.0
    closure_reason: str = ""


@dataclass(frozen=True)
class RouteStep:
    """Hesaplanan rota üzerindeki tek bir yol segmenti adımı."""

    edge_id: str
    road_name: str
    from_node_id: str
    from_name: str
    to_node_id: str
    to_name: str
    distance_km: float
    estimated_minutes: float
    road_type: str
    status: str
    risk_penalty_minutes: float


@dataclass(frozen=True)
class RouteOption:
    """Dijkstra ile hesaplanmış tek bir rota seçeneği (ana veya alternatif)."""

    rank: int
    label: str
    node_ids: tuple[str, ...]
    node_names: tuple[str, ...]
    steps: tuple[RouteStep, ...]
    total_distance_km: float
    total_minutes: float
    effective_cost: float
    risk_segment_count: int


@dataclass(frozen=True)
class RoutePlan:
    """Rota hesaplama ajanının bir başlangıç–hedef çifti için çıktısı."""

    origin_node_id: str
    origin_name: str
    destination_node_id: str
    destination_name: str
    incident_title: str
    disaster_type: str
    optimization_mode: str
    reachable: bool
    primary_route: RouteOption | None
    alternative_routes: tuple[RouteOption, ...]
    excluded_edges: tuple[RoadSegment, ...]
    excluded_nodes: tuple[str, ...]
    summary_rationale: str
    warnings: tuple[str, ...]
    limitations: tuple[str, ...]
    requires_human_approval: bool = True


def load_road_network(
    dataset_path: Path | str | None = None,
) -> tuple[tuple[RoadNode, ...], tuple[RoadSegment, ...]]:
    """Örnek yol ağı JSON veri setini okur ve düğüm/kenar tutarlılığını doğrular."""
    path = Path(dataset_path) if dataset_path is not None else DEFAULT_ROAD_NETWORK_PATH
    if not path.exists():
        raise FileNotFoundError(f"Örnek yol ağı veri seti bulunamadı: {path}")

    raw_data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw_data, dict):
        raise ValueError("Yol ağı veri seti 'nodes' ve 'edges' alanlarını içeren bir JSON nesnesi olmalıdır.")

    raw_nodes = raw_data.get("nodes")
    raw_edges = raw_data.get("edges")
    if not isinstance(raw_nodes, list) or not raw_nodes:
        raise ValueError("Yol ağı veri setinde boş olmayan bir 'nodes' listesi bulunmalıdır.")
    if not isinstance(raw_edges, list) or not raw_edges:
        raise ValueError("Yol ağı veri setinde boş olmayan bir 'edges' listesi bulunmalıdır.")

    required_node_fields = {
        "node_id",
        "name",
        "district",
        "location",
        "latitude",
        "longitude",
    }
    nodes: list[RoadNode] = []
    seen_node_ids: set[str] = set()

    for idx, item in enumerate(raw_nodes):
        if not isinstance(item, dict):
            raise ValueError(f"Düğüm kaydı #{idx + 1} sözlük biçiminde olmalıdır.")
        missing = required_node_fields - set(item.keys())
        if missing:
            raise ValueError(f"Düğüm kaydı #{idx + 1} eksik alan içeriyor: {sorted(missing)}")

        node_id = str(item["node_id"]).strip()
        if not node_id or node_id in seen_node_ids:
            raise ValueError(f"Geçersiz veya tekrarlı düğüm kimliği: {node_id!r}")
        seen_node_ids.add(node_id)

        nodes.append(
            RoadNode(
                node_id=node_id,
                name=str(item["name"]).strip(),
                district=str(item["district"]).strip(),
                location=str(item["location"]).strip(),
                latitude=float(item["latitude"]),
                longitude=float(item["longitude"]),
                node_type=str(item.get("node_type", "İlçe Merkezi")).strip() or "İlçe Merkezi",
            )
        )

    required_edge_fields = {
        "edge_id",
        "source",
        "target",
        "road_name",
        "distance_km",
        "travel_minutes",
        "road_type",
        "status",
    }
    segments: list[RoadSegment] = []
    seen_edge_ids: set[str] = set()

    for idx, item in enumerate(raw_edges):
        if not isinstance(item, dict):
            raise ValueError(f"Yol kenarı #{idx + 1} sözlük biçiminde olmalıdır.")
        missing = required_edge_fields - set(item.keys())
        if missing:
            raise ValueError(f"Yol kenarı #{idx + 1} eksik alan içeriyor: {sorted(missing)}")

        edge_id = str(item["edge_id"]).strip()
        if not edge_id or edge_id in seen_edge_ids:
            raise ValueError(f"Geçersiz veya tekrarlı yol kenarı kimliği: {edge_id!r}")
        seen_edge_ids.add(edge_id)

        source = str(item["source"]).strip()
        target = str(item["target"]).strip()
        if source not in seen_node_ids or target not in seen_node_ids:
            raise ValueError(
                f"Yol kenarı ({edge_id}) tanımsız düğüme işaret ediyor: {source!r} -> {target!r}"
            )
        if source == target:
            raise ValueError(f"Yol kenarı ({edge_id}) kendi kendine döngü içeremez: {source!r}")

        distance_km = float(item["distance_km"])
        travel_minutes = float(item["travel_minutes"])
        if distance_km <= 0 or travel_minutes <= 0:
            raise ValueError(f"Yol mesafesi ve süresi pozitif olmalıdır ({edge_id}).")

        status = str(item["status"]).strip()
        if status not in ROAD_STATUSES:
            raise ValueError(
                f"Geçersiz yol durumu ({edge_id}): {status!r}. Beklenen: {ROAD_STATUSES}"
            )

        risk_penalty = float(item.get("risk_penalty_minutes", 0.0))
        if risk_penalty < 0:
            raise ValueError(f"Risk cezası negatif olamaz ({edge_id}).")

        segments.append(
            RoadSegment(
                edge_id=edge_id,
                source=source,
                target=target,
                road_name=str(item["road_name"]).strip(),
                distance_km=distance_km,
                travel_minutes=travel_minutes,
                road_type=str(item["road_type"]).strip(),
                status=status,
                risk_penalty_minutes=risk_penalty,
                closure_reason=str(item.get("closure_reason", "")).strip(),
            )
        )

    return tuple(nodes), tuple(segments)


def _compute_edge_weight(segment: RoadSegment, optimization_mode: str) -> float:
    """Seçilen optimizasyon moduna göre Dijkstra kenar ağırlığını döndürür."""
    if optimization_mode not in OPTIMIZATION_MODES:
        raise ValueError(
            f"Geçersiz optimizasyon modu: {optimization_mode!r}. Beklenen: {OPTIMIZATION_MODES}"
        )

    risk_penalty = segment.risk_penalty_minutes if segment.status == "Riskli" else 0.0
    if optimization_mode == "Güvenli Rota":
        # Güvenli rota modunda riskli yollara yüksek ceza uygulanır.
        return round(segment.travel_minutes + (risk_penalty * 2.0), 3)
    if optimization_mode == "En Kısa Süre":
        return round(segment.travel_minutes + (risk_penalty * 0.5), 3)
    # En Kısa Mesafe
    return round(segment.distance_km + (risk_penalty * 0.1), 3)


def build_road_graph(
    nodes: Sequence[RoadNode],
    segments: Sequence[RoadSegment],
    *,
    closed_edge_ids: Collection[str] = (),
    closed_node_ids: Collection[str] = (),
    include_default_closed: bool = True,
    optimization_mode: str = "Güvenli Rota",
) -> tuple[nx.Graph, tuple[RoadSegment, ...], tuple[str, ...]]:
    """Kapalı yolları ve düğümleri dışlayarak ağırlıklı NetworkX yol ağı grafını oluşturur."""
    if optimization_mode not in OPTIMIZATION_MODES:
        raise ValueError(
            f"Geçersiz optimizasyon modu: {optimization_mode!r}. Beklenen: {OPTIMIZATION_MODES}"
        )

    closed_edges_set = {str(eid).strip() for eid in closed_edge_ids if str(eid).strip()}
    closed_nodes_set = {str(nid).strip() for nid in closed_node_ids if str(nid).strip()}

    graph: nx.Graph = nx.Graph()
    excluded_nodes: list[str] = []

    for node in nodes:
        if node.node_id in closed_nodes_set:
            excluded_nodes.append(node.node_id)
            continue
        graph.add_node(
            node.node_id,
            name=node.name,
            district=node.district,
            location=node.location,
            latitude=node.latitude,
            longitude=node.longitude,
            node_type=node.node_type,
        )

    excluded_edges: list[RoadSegment] = []
    for seg in segments:
        is_closed_edge = seg.edge_id in closed_edges_set or (
            include_default_closed and seg.status == "Kapalı"
        )
        touches_closed_node = (
            seg.source in closed_nodes_set or seg.target in closed_nodes_set
        )
        if is_closed_edge or touches_closed_node:
            excluded_edges.append(seg)
            continue

        weight = _compute_edge_weight(seg, optimization_mode)
        effective_minutes = seg.travel_minutes + (
            seg.risk_penalty_minutes if seg.status == "Riskli" else 0.0
        )
        graph.add_edge(
            seg.source,
            seg.target,
            edge_id=seg.edge_id,
            road_name=seg.road_name,
            distance_km=seg.distance_km,
            travel_minutes=seg.travel_minutes,
            estimated_minutes=effective_minutes,
            road_type=seg.road_type,
            status=seg.status,
            risk_penalty_minutes=seg.risk_penalty_minutes,
            weight=weight,
        )

    return graph, tuple(excluded_edges), tuple(excluded_nodes)


def _normalize_text(text: str) -> str:
    """Türkçe karakterleri koruyarak konum karşılaştırması için küçük harfe çevirir."""
    return (
        str(text)
        .replace("İ", "i")
        .replace("I", "ı")
        .strip()
        .lower()
    )


def resolve_location_to_node(
    location: str,
    nodes: Sequence[RoadNode],
    *,
    coords: tuple[float, float] | None = None,
) -> RoadNode | None:
    """Konum metnini (veya koordinatı) yol ağındaki en uygun düğümle eşleştirir."""
    if not nodes:
        return None

    normalized_loc = _normalize_text(location)
    _, district = _parse_city_district(location)

    # 1. Doğrudan node_id eşleşmesi
    for node in nodes:
        if _normalize_text(node.node_id) == normalized_loc:
            return node

    # 2. İlçe adı eşleşmesi
    if district:
        for node in nodes:
            node_district = _normalize_text(node.district)
            if district == node_district or district in node_district or node_district in district:
                return node

    # 3. Metin içinde ilçe veya düğüm adı geçişi
    if normalized_loc:
        for node in nodes:
            node_district = _normalize_text(node.district)
            node_name = _normalize_text(node.name)
            if node_district and (node_district in normalized_loc or normalized_loc in node_name):
                return node

    # 4. Koordinat yakınlığı yedeği
    if coords is not None:
        return min(
            nodes,
            key=lambda n: _haversine_km(coords[0], coords[1], n.latitude, n.longitude),
        )

    return None


def _build_route_option(
    graph: nx.Graph,
    node_lookup: Mapping[str, RoadNode],
    path: Sequence[str],
    *,
    rank: int,
    label: str,
) -> RouteOption:
    """Düğüm listesinden ayrıntılı RouteOption nesnesi oluşturur."""
    steps: list[RouteStep] = []
    total_distance = 0.0
    total_minutes = 0.0
    effective_cost = 0.0
    risk_count = 0

    for u, v in zip(path[:-1], path[1:]):
        edge = graph[u][v]
        est_minutes = float(edge["estimated_minutes"])
        dist_km = float(edge["distance_km"])
        weight = float(edge["weight"])
        status = str(edge["status"])
        if status == "Riskli":
            risk_count += 1

        total_distance += dist_km
        total_minutes += est_minutes
        effective_cost += weight

        steps.append(
            RouteStep(
                edge_id=str(edge["edge_id"]),
                road_name=str(edge["road_name"]),
                from_node_id=u,
                from_name=node_lookup[u].name,
                to_node_id=v,
                to_name=node_lookup[v].name,
                distance_km=round(dist_km, 2),
                estimated_minutes=round(est_minutes, 1),
                road_type=str(edge["road_type"]),
                status=status,
                risk_penalty_minutes=float(edge["risk_penalty_minutes"]),
            )
        )

    return RouteOption(
        rank=rank,
        label=label,
        node_ids=tuple(path),
        node_names=tuple(node_lookup[nid].name for nid in path),
        steps=tuple(steps),
        total_distance_km=round(total_distance, 2),
        total_minutes=round(total_minutes, 1),
        effective_cost=round(effective_cost, 2),
        risk_segment_count=risk_count,
    )


def calculate_route(
    origin_node_id: str,
    destination_node_id: str,
    *,
    nodes: Sequence[RoadNode] | None = None,
    segments: Sequence[RoadSegment] | None = None,
    closed_edge_ids: Collection[str] = (),
    closed_node_ids: Collection[str] = (),
    include_default_closed: bool = True,
    optimization_mode: str = "Güvenli Rota",
    max_alternatives: int = 2,
    incident_title: str = "",
    disaster_type: str = "",
) -> RoutePlan:
    """Kapalı yolları dışlayarak Dijkstra algoritmasıyla ana ve alternatif rotaları hesaplar."""
    if max_alternatives < 0:
        raise ValueError("Alternatif rota sayısı (max_alternatives) negatif olamaz.")

    if nodes is None or segments is None:
        loaded_nodes, loaded_segments = load_road_network()
        road_nodes = tuple(nodes) if nodes is not None else loaded_nodes
        road_segments = tuple(segments) if segments is not None else loaded_segments
    else:
        road_nodes = tuple(nodes)
        road_segments = tuple(segments)

    if not road_nodes or not road_segments:
        raise ValueError("Rota hesabı için en az bir düğüm ve yol bağlantısı gereklidir.")

    node_lookup = {n.node_id: n for n in road_nodes}
    if origin_node_id not in node_lookup:
        raise ValueError(f"Başlangıç düğümü yol ağında bulunamadı: {origin_node_id!r}")
    if destination_node_id not in node_lookup:
        raise ValueError(f"Hedef düğüm yol ağında bulunamadı: {destination_node_id!r}")

    origin_node = node_lookup[origin_node_id]
    dest_node = node_lookup[destination_node_id]

    graph, excluded_edges, excluded_nodes = build_road_graph(
        road_nodes,
        road_segments,
        closed_edge_ids=closed_edge_ids,
        closed_node_ids=closed_node_ids,
        include_default_closed=include_default_closed,
        optimization_mode=optimization_mode,
    )

    warnings: list[str] = []
    if excluded_edges:
        closed_desc = ", ".join(f"{e.edge_id} ({e.road_name})" for e in excluded_edges[:4])
        suffix = f" ve {len(excluded_edges) - 4} yol daha" if len(excluded_edges) > 4 else ""
        warnings.append(
            f"{len(excluded_edges)} kapalı/devre dışı yol segmenti Dijkstra hesabından dışlandı: {closed_desc}{suffix}."
        )

    if origin_node_id in excluded_nodes or destination_node_id in excluded_nodes:
        warnings.append(
            "Başlangıç veya hedef düğüm kapalı/erişilemez olarak işaretlendiği için rota oluşturulamadı."
        )
        return RoutePlan(
            origin_node_id=origin_node.node_id,
            origin_name=origin_node.name,
            destination_node_id=dest_node.node_id,
            destination_name=dest_node.name,
            incident_title=incident_title,
            disaster_type=disaster_type,
            optimization_mode=optimization_mode,
            reachable=False,
            primary_route=None,
            alternative_routes=(),
            excluded_edges=excluded_edges,
            excluded_nodes=excluded_nodes,
            summary_rationale=(
                f"{origin_node.name} → {dest_node.name} hattında başlangıç veya hedef nokta kapalı "
                "düğüm listesinde yer aldığı için geçerli karayolu rotası üretilemedi."
            ),
            warnings=tuple(warnings),
            limitations=ROUTE_AGENT_LIMITATIONS,
            requires_human_approval=True,
        )

    if origin_node_id == destination_node_id:
        same_route = RouteOption(
            rank=1,
            label="Aynı bölge (Yerel erişim)",
            node_ids=(origin_node_id,),
            node_names=(origin_node.name,),
            steps=(),
            total_distance_km=0.0,
            total_minutes=0.0,
            effective_cost=0.0,
            risk_segment_count=0,
        )
        warnings.append(
            "Başlangıç ve hedef aynı bölge düğümünde; ekip/kaynak zaten hedef ilçede konumlanıyor."
        )
        return RoutePlan(
            origin_node_id=origin_node.node_id,
            origin_name=origin_node.name,
            destination_node_id=dest_node.node_id,
            destination_name=dest_node.name,
            incident_title=incident_title,
            disaster_type=disaster_type,
            optimization_mode=optimization_mode,
            reachable=True,
            primary_route=same_route,
            alternative_routes=(),
            excluded_edges=excluded_edges,
            excluded_nodes=excluded_nodes,
            summary_rationale=(
                f"Başlangıç ({origin_node.name}) ve hedef ({dest_node.name}) aynı düğümde olduğundan "
                "ilçeler arası ek karayolu geçişi gerekmemektedir (0.0 km, 0.0 dk)."
            ),
            warnings=tuple(warnings),
            limitations=ROUTE_AGENT_LIMITATIONS,
            requires_human_approval=True,
        )

    try:
        primary_path = nx.dijkstra_path(
            graph,
            source=origin_node_id,
            target=destination_node_id,
            weight="weight",
        )
    except nx.NetworkXNoPath:
        warnings.append(
            "Kapalı yollar dışlandıktan sonra başlangıç ile hedef arasında açık karayolu bağlantısı kalmadı; "
            "hava desteği veya yol açma ekibi önceliklendirilmelidir."
        )
        return RoutePlan(
            origin_node_id=origin_node.node_id,
            origin_name=origin_node.name,
            destination_node_id=dest_node.node_id,
            destination_name=dest_node.name,
            incident_title=incident_title,
            disaster_type=disaster_type,
            optimization_mode=optimization_mode,
            reachable=False,
            primary_route=None,
            alternative_routes=(),
            excluded_edges=excluded_edges,
            excluded_nodes=excluded_nodes,
            summary_rationale=(
                f"{origin_node.name} → {dest_node.name} güzergâhında kapalı yollar ({len(excluded_edges)} segment) "
                "dışlandığında açık karayolu rotası bulunamadı."
            ),
            warnings=tuple(warnings),
            limitations=ROUTE_AGENT_LIMITATIONS,
            requires_human_approval=True,
        )

    primary_option = _build_route_option(
        graph,
        node_lookup,
        primary_path,
        rank=1,
        label=f"Önerilen Ana Rota ({optimization_mode})",
    )

    alternatives: list[RouteOption] = []
    if max_alternatives > 0:
        path_gen = nx.shortest_simple_paths(
            graph,
            source=origin_node_id,
            target=destination_node_id,
            weight="weight",
        )
        seen_paths = {tuple(primary_path)}
        for candidate_path in islice(path_gen, max_alternatives + 4):
            path_tuple = tuple(candidate_path)
            if path_tuple in seen_paths:
                continue
            seen_paths.add(path_tuple)
            alt_rank = len(alternatives) + 2
            alternatives.append(
                _build_route_option(
                    graph,
                    node_lookup,
                    path_tuple,
                    rank=alt_rank,
                    label=f"Alternatif Rota #{alt_rank - 1}",
                )
            )
            if len(alternatives) >= max_alternatives:
                break

    if primary_option.risk_segment_count > 0:
        warnings.append(
            f"Önerilen ana rota {primary_option.risk_segment_count} adet 'Riskli' yol segmenti içeriyor; "
            "saha geçişi öncesi güncel yol durumu teyit edilmelidir."
        )

    route_chain = " → ".join(primary_option.node_names)
    alt_note = (
        f" Ayrıca {len(alternatives)} adet alternatif güzergâh hesaplandı."
        if alternatives
        else " Ek alternatif karayolu güzergâhı bulunmadı."
    )
    summary_rationale = (
        f"{origin_node.name} → {dest_node.name} için '{optimization_mode}' modunda Dijkstra algoritmasıyla "
        f"{len(excluded_edges)} kapalı yol dışlanarak en uygun rota belirlendi: {route_chain}. "
        f"Toplam mesafe {primary_option.total_distance_km:.1f} km, tahmini varış süresi ~{primary_option.total_minutes:.0f} dk."
        f"{alt_note}"
    )

    return RoutePlan(
        origin_node_id=origin_node.node_id,
        origin_name=origin_node.name,
        destination_node_id=dest_node.node_id,
        destination_name=dest_node.name,
        incident_title=incident_title,
        disaster_type=disaster_type,
        optimization_mode=optimization_mode,
        reachable=True,
        primary_route=primary_option,
        alternative_routes=tuple(alternatives),
        excluded_edges=excluded_edges,
        excluded_nodes=excluded_nodes,
        summary_rationale=summary_rationale,
        warnings=tuple(warnings),
        limitations=ROUTE_AGENT_LIMITATIONS,
        requires_human_approval=True,
    )


def plan_route_for_incident(
    incident: Mapping[str, Any],
    *,
    origin_node_id: str | None = None,
    origin_location: str | None = None,
    nodes: Sequence[RoadNode] | None = None,
    segments: Sequence[RoadSegment] | None = None,
    closed_edge_ids: Collection[str] = (),
    closed_node_ids: Collection[str] = (),
    include_default_closed: bool = True,
    optimization_mode: str = "Güvenli Rota",
    max_alternatives: int = 2,
) -> RoutePlan:
    """Bir afet ihbarı için başlangıç ve hedef düğümlerini eşleştirip rota planı üretir."""
    if nodes is None or segments is None:
        loaded_nodes, loaded_segments = load_road_network()
        road_nodes = tuple(nodes) if nodes is not None else loaded_nodes
        road_segments = tuple(segments) if segments is not None else loaded_segments
    else:
        road_nodes = tuple(nodes)
        road_segments = tuple(segments)

    incident_location = str(incident.get("location", "")).strip()
    incident_title = str(incident.get("title", "")).strip()
    disaster_type = str(incident.get("disaster_type", "")).strip()
    incident_coords = _resolve_incident_coords(incident)

    dest_node = resolve_location_to_node(incident_location, road_nodes, coords=incident_coords)
    if dest_node is None:
        dest_node = road_nodes[0]

    resolved_origin: RoadNode | None = None
    if origin_node_id:
        resolved_origin = next((n for n in road_nodes if n.node_id == origin_node_id), None)
        if resolved_origin is None:
            raise ValueError(f"Başlangıç düğümü yol ağında bulunamadı: {origin_node_id!r}")
    elif origin_location:
        resolved_origin = resolve_location_to_node(origin_location, road_nodes)

    if resolved_origin is None:
        # Varsayılan olarak hedef düğümden farklı en yakın ana lojistik/ekip merkezini seç.
        hub_candidates = [
            n for n in road_nodes if n.node_id in DEFAULT_HUB_NODE_IDS and n.node_id != dest_node.node_id
        ]
        if not hub_candidates:
            hub_candidates = [n for n in road_nodes if n.node_id != dest_node.node_id]
        if hub_candidates:
            resolved_origin = min(
                hub_candidates,
                key=lambda n: _haversine_km(
                    n.latitude, n.longitude, dest_node.latitude, dest_node.longitude
                ),
            )
        else:
            resolved_origin = dest_node

    return calculate_route(
        origin_node_id=resolved_origin.node_id,
        destination_node_id=dest_node.node_id,
        nodes=road_nodes,
        segments=road_segments,
        closed_edge_ids=closed_edge_ids,
        closed_node_ids=closed_node_ids,
        include_default_closed=include_default_closed,
        optimization_mode=optimization_mode,
        max_alternatives=max_alternatives,
        incident_title=incident_title,
        disaster_type=disaster_type,
    )
