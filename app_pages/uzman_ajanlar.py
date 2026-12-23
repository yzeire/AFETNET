"""Uzman ajanlar ve çoklu ajan koordinasyonu ekranı (FAZ 07–11 aktif)."""

import pandas as pd
import streamlit as st

from src.agents import (
    AUDIT_AGENT_LIMITATIONS,
    COORDINATOR_GRAPH_LIMITATIONS,
    FORECAST_AGENT_LIMITATIONS,
    FORECAST_HORIZONS,
    OPTIMIZATION_MODES,
    RESOURCE_AGENT_LIMITATIONS,
    ROUTE_AGENT_LIMITATIONS,
    TEAM_AGENT_LIMITATIONS,
    FieldTeam,
    ResourceDepot,
    RoadNode,
    RoadSegment,
    apply_human_approval_decision,
    audit_agent_outputs,
    calculate_route,
    forecast_disaster_needs,
    load_field_teams,
    load_resource_depots,
    load_road_network,
    plan_resources_for_incident,
    plan_route_for_incident,
    recommend_team_for_incident,
    run_coordinated_operation_plan,
)
from src.db import list_priority_incidents, seed_sample_incidents, update_incident_status


@st.cache_data(ttl=300)
def _get_cached_field_teams() -> tuple[FieldTeam, ...]:
    """Örnek saha ekipleri veri setini önbellekleyerek döndürür."""
    return load_field_teams()


@st.cache_data(ttl=300)
def _get_cached_resource_depots() -> tuple[ResourceDepot, ...]:
    """Örnek depo ve stok veri setini önbellekleyerek döndürür."""
    return load_resource_depots()


@st.cache_data(ttl=300)
def _get_cached_road_network() -> tuple[tuple[RoadNode, ...], tuple[RoadSegment, ...]]:
    """Örnek İzmir yol ağı düğüm ve kenar veri setini önbellekleyerek döndürür."""
    return load_road_network()


st.caption("Uzman karar destek ajanlarının önerileri ve yetkili insan onayına sunulan operasyon planı.")

st.warning(
    "Ajanların ürettiği hiçbir ekip, kaynak veya rota planı otomatik olarak saha kararına dönüşmez. "
    "Tüm öneriler yetkili insan onayı olmadan 'uygulandı' durumuna geçmez.",
    title="İnsan onayı zorunluluğu",
    icon=":material/verified_user:",
)

agent_specs = [
    (
        "Ekip koordinasyon ajanı",
        "Tamamlandı (FAZ 07)",
        "green",
        ":material/check_circle:",
        ":material/groups:",
        "İhbar türü, aciliyet, etkilenen kişi kapasitesi ve konuma göre uygun saha ekibini gerekçesiyle önerir.",
    ),
    (
        "Kaynak yönetim ajanı",
        "Tamamlandı (FAZ 08)",
        "green",
        ":material/check_circle:",
        ":material/inventory_2:",
        "Su, gıda, ilaç ve battaniye stoklarını ihbar ihtiyaçlarıyla karşılaştırıp tahsis ve eksikleri raporlar.",
    ),
    (
        "Rota hesaplama ajanı",
        "Tamamlandı (FAZ 09)",
        "green",
        ":material/check_circle:",
        ":material/route:",
        "NetworkX yol ağı üzerinde Dijkstra algoritmasıyla kapalı yolları dışlayarak ana ve alternatif rota hesaplar.",
    ),
    (
        "Tahmin ve denetim ajanları",
        "Tamamlandı (FAZ 10)",
        "green",
        ":material/check_circle:",
        ":material/query_stats:",
        "Kısa vadeli (6–48 saat) ihtiyaç eğilimini tahmin eder ve diğer ajan çıktılarındaki çelişkileri denetler.",
    ),
]

for row_start in range(0, len(agent_specs), 2):
    cols = st.columns(2)
    for col, (name, badge_label, badge_color, badge_icon, icon, desc) in zip(
        cols, agent_specs[row_start : row_start + 2]
    ):
        with col.container(border=True, height="stretch"):
            st.badge(badge_label, icon=badge_icon, color=badge_color)
            st.markdown(f"**{icon} {name}**")
            st.caption(desc)

st.divider()

active_agent_view = st.segmented_control(
    "İncelenecek aktif uzman ajanı seçin",
    options=[
        "Ekip koordinasyon (FAZ 07)",
        "Kaynak yönetim (FAZ 08)",
        "Rota hesaplama (FAZ 09)",
        "Tahmin ve denetim (FAZ 10)",
    ],
    default="Ekip koordinasyon (FAZ 07)",
    key="active_expert_agent_view",
)
if active_agent_view is None:
    active_agent_view = "Ekip koordinasyon (FAZ 07)"

incidents = list_priority_incidents()

if active_agent_view == "Ekip koordinasyon (FAZ 07)":
    st.subheader("Ekip koordinasyon ajanı (FAZ 07)", icon=":material/groups:")
    st.caption(
        "Kayıtlı bir afet ihbarı seçerek uzmanlık, müsaitlik, kapasite ve konum yakınlığına göre "
        "gerekçeli saha ekibi önerisi oluşturun."
    )

    teams = _get_cached_field_teams()

    if not incidents:
        st.info(
            "Ekip önerisi üretebilmek için veritabanında en az bir ihbar bulunmalıdır. "
            "İsterseniz güvenli simülasyon ihbarlarını tek tıkla yükleyebilirsiniz.",
            title="Henüz kayıtlı ihbar yok",
            icon=":material/info:",
        )
        if st.button(
            "Örnek simülasyon ihbarlarını yükle",
            key="agents_seed_incidents_btn",
            icon=":material/add_circle:",
            type="primary",
        ):
            inserted = seed_sample_incidents()
            st.success(f"{inserted} adet örnek simülasyon ihbarı yüklendi.")
            st.rerun()
    else:
        incident_options = {
            f"#{inc['id']} · [{inc['severity']}] {inc['disaster_type']} – {inc['title']} ({inc['location']})": inc
            for inc in incidents
        }
        selected_label = st.selectbox(
            "Ekip önerisi üretilecek ihbarı seçin",
            options=list(incident_options.keys()),
            key="team_agent_incident_select",
        )
        selected_incident = incident_options[selected_label]
        recommendation = recommend_team_for_incident(selected_incident, teams=teams)
        primary = recommendation.primary_team

        if primary is not None:
            kpi_cols = st.columns(4)
            kpi_cols[0].metric(
                "Önerilen ana ekip",
                primary.team.team_id,
                delta=primary.team.team_type,
                delta_color="off",
                border=True,
                height="stretch",
            )
            kpi_cols[1].metric(
                "Uygunluk puanı",
                f"{primary.match_score:.1f} / 100",
                delta=f"{recommendation.priority_code} · Risk {recommendation.risk_score:.1f}",
                delta_color="off",
                border=True,
                height="stretch",
            )
            kpi_cols[2].metric(
                "Tahmini varış (ETA)",
                f"~{primary.estimated_eta_minutes} dk",
                delta=primary.location_relation,
                delta_color="off",
                border=True,
                height="stretch",
            )
            kpi_cols[3].metric(
                "Kapasite karşılama",
                f"%{primary.capacity_coverage_pct:.0f}",
                delta=f"{primary.team.capacity_people} / {recommendation.affected_people} kişi",
                delta_color="off",
                border=True,
                height="stretch",
            )

            st.info(
                recommendation.summary_rationale,
                title=f"Öneri gerekçesi – {primary.team.name}",
                icon=":material/psychology:",
            )

            if primary.warnings:
                st.warning(
                    "\n".join(f"- {warn}" for warn in primary.warnings),
                    title="Dikkat edilmesi gereken noktalar",
                    icon=":material/warning:",
                )

            if recommendation.support_teams:
                st.markdown("**Önerilen destek ekipleri**")
                support_cols = st.columns(len(recommendation.support_teams))
                for col, sup in zip(support_cols, recommendation.support_teams):
                    with col.container(border=True, height="stretch"):
                        st.badge(
                            f"{sup.team.team_type} · {sup.team.status}",
                            icon=":material/support:",
                            color="orange",
                        )
                        st.markdown(f"**{sup.team.name}** (`{sup.team.team_id}`)")
                        st.caption(
                            f"Konum: {sup.team.base_location} · Kapasite: {sup.team.capacity_people} kişi · "
                            f"Tahmini varış: ~{sup.estimated_eta_minutes} dk"
                        )
                        st.caption(sup.rationale)

            candidate_rows = [
                {
                    "team_id": c.team.team_id,
                    "name": c.team.name,
                    "team_type": c.team.team_type,
                    "status": c.team.status,
                    "base_location": c.team.base_location,
                    "match_score": c.match_score,
                    "specialty_score": c.specialty_score,
                    "availability_score": c.availability_score,
                    "capacity_score": c.capacity_score,
                    "proximity_score": c.proximity_score,
                    "capacity_people": c.team.capacity_people,
                    "estimated_eta_minutes": c.estimated_eta_minutes,
                }
                for c in recommendation.ranked_candidates
            ]
            candidate_df = pd.DataFrame(candidate_rows)

            st.markdown("**Tüm aday ekiplerin şeffaf puan kırılımı**")
            st.dataframe(
                candidate_df,
                alt="Seçili ihbar için aday saha ekiplerinin uzmanlık, müsaitlik, kapasite ve yakınlık puan tablosu",
                hide_index=True,
                column_config={
                    "team_id": st.column_config.TextColumn("Kod"),
                    "name": st.column_config.TextColumn("Ekip adı"),
                    "team_type": st.column_config.TextColumn("Uzmanlık"),
                    "status": st.column_config.TextColumn("Durum"),
                    "base_location": st.column_config.TextColumn("Konum"),
                    "match_score": st.column_config.ProgressColumn(
                        "Toplam puan",
                        min_value=0,
                        max_value=100,
                        format="%.1f",
                    ),
                    "specialty_score": st.column_config.NumberColumn("Uzmanlık (35)", format="%.1f"),
                    "availability_score": st.column_config.NumberColumn("Müsaitlik (25)", format="%.1f"),
                    "capacity_score": st.column_config.NumberColumn("Kapasite (20)", format="%.1f"),
                    "proximity_score": st.column_config.NumberColumn("Yakınlık (20)", format="%.1f"),
                    "capacity_people": st.column_config.NumberColumn("Kapasite (kişi)", format="%d"),
                    "estimated_eta_minutes": st.column_config.NumberColumn("Tahmini ETA (dk)", format="%d"),
                },
            )

    show_team_roster = st.toggle(
        "Örnek saha ekipleri veri setini ve ajan sınırlamalarını göster",
        value=False,
        key="show_field_teams_roster",
    )
    if show_team_roster:
        roster_df = pd.DataFrame(
            [
                {
                    "team_id": t.team_id,
                    "name": t.name,
                    "team_type": t.team_type,
                    "supported_disasters": ", ".join(t.supported_disasters),
                    "base_location": t.base_location,
                    "personnel_count": t.personnel_count,
                    "capacity_people": t.capacity_people,
                    "status": t.status,
                    "response_minutes": t.response_minutes,
                }
                for t in teams
            ]
        )
        st.dataframe(
            roster_df,
            alt="AFETNET simülasyon saha ekipleri veri seti",
            hide_index=True,
            column_config={
                "team_id": st.column_config.TextColumn("Kod"),
                "name": st.column_config.TextColumn("Ekip adı"),
                "team_type": st.column_config.TextColumn("Ekip türü"),
                "supported_disasters": st.column_config.TextColumn("Desteklenen afetler"),
                "base_location": st.column_config.TextColumn("Merkez konum"),
                "personnel_count": st.column_config.NumberColumn("Personel", format="%d"),
                "capacity_people": st.column_config.NumberColumn("Kapasite (kişi)", format="%d"),
                "status": st.column_config.TextColumn("Durum"),
                "response_minutes": st.column_config.NumberColumn("Çıkış süresi (dk)", format="%d"),
            },
        )
        st.warning(
            "\n".join(f"- {item}" for item in TEAM_AGENT_LIMITATIONS),
            title="Ekip koordinasyon ajanı sınırlamaları",
            icon=":material/info:",
        )

elif active_agent_view == "Kaynak yönetim (FAZ 08)":
    st.subheader("Kaynak yönetim ajanı (FAZ 08)", icon=":material/inventory_2:")
    st.caption(
        "Kayıtlı bir afet ihbarı ve destek süresi seçerek su, gıda, ilaç ve battaniye ihtiyacını "
        "mevcut depo stoklarıyla karşılaştırın, eksik kaynakları ve tahsis önerisini inceleyin."
    )

    depots = _get_cached_resource_depots()

    if not incidents:
        st.info(
            "Kaynak tahsis planı üretebilmek için veritabanında en az bir ihbar bulunmalıdır. "
            "İsterseniz güvenli simülasyon ihbarlarını tek tıkla yükleyebilirsiniz.",
            title="Henüz kayıtlı ihbar yok",
            icon=":material/info:",
        )
        if st.button(
            "Örnek simülasyon ihbarlarını yükle",
            key="resource_agents_seed_incidents_btn",
            icon=":material/add_circle:",
            type="primary",
        ):
            inserted = seed_sample_incidents()
            st.success(f"{inserted} adet örnek simülasyon ihbarı yüklendi.")
            st.rerun()
    else:
        incident_options = {
            f"#{inc['id']} · [{inc['severity']}] {inc['disaster_type']} – {inc['title']} ({inc['location']})": inc
            for inc in incidents
        }
        control_cols = st.columns([3, 1], vertical_alignment="bottom")
        selected_res_label = control_cols[0].selectbox(
            "Kaynak planı üretilecek ihbarı seçin",
            options=list(incident_options.keys()),
            key="resource_agent_incident_select",
        )
        support_days = control_cols[1].segmented_control(
            "Destek süresi (gün)",
            options=[1, 3, 5, 7],
            default=3,
            key="resource_agent_support_days",
        )
        if support_days is None:
            support_days = 3

        selected_incident = incident_options[selected_res_label]
        plan = plan_resources_for_incident(
            selected_incident,
            depots=depots,
            support_days=int(support_days),
        )

        water_need = next(item for item in plan.resource_needs if item.resource_key == "su")
        unique_depot_ids = list(dict.fromkeys(a.depot_id for a in plan.allocations))

        res_kpis = st.columns(4)
        res_kpis[0].metric(
            "Genel stok karşılama",
            f"%{plan.overall_coverage_pct:.1f}",
            delta="Eksik kaynak var" if plan.has_shortage else "Tam karşılanabilir",
            delta_color="off",
            border=True,
            height="stretch",
        )
        res_kpis[1].metric(
            "İçme suyu ihtiyacı",
            f"{water_need.required_quantity} {water_need.unit}",
            delta=f"{plan.affected_people} kişi · {plan.support_days} gün",
            delta_color="off",
            border=True,
            height="stretch",
        )
        res_kpis[2].metric(
            "Eksik kaynak kalemi",
            str(len(plan.shortage_items)),
            delta=f"{plan.priority_code} · Risk {plan.risk_score:.1f}",
            delta_color="off",
            border=True,
            height="stretch",
        )
        res_kpis[3].metric(
            "Tahsis edilen depo",
            str(len(unique_depot_ids)),
            delta=", ".join(unique_depot_ids) if unique_depot_ids else "Aktif depo yok",
            delta_color="off",
            border=True,
            height="stretch",
        )

        if plan.has_shortage:
            st.warning(
                plan.summary_rationale,
                title=f"Eksik kaynak tespit edildi – {plan.incident_title}",
                icon=":material/warning:",
            )
        else:
            st.info(
                plan.summary_rationale,
                title=f"Kaynak tahsis önerisi – {plan.incident_title}",
                icon=":material/inventory_2:",
            )

        if plan.warnings:
            st.warning(
                "\n".join(f"- {warn}" for warn in plan.warnings),
                title="Stok ve lojistik uyarıları",
                icon=":material/info:",
            )

        needs_df = pd.DataFrame(
            [
                {
                    "label": item.label,
                    "unit": item.unit,
                    "required_quantity": item.required_quantity,
                    "available_stock": item.available_stock,
                    "allocated_quantity": item.allocated_quantity,
                    "shortfall_quantity": item.shortfall_quantity,
                    "coverage_pct": item.coverage_pct,
                    "status": item.status,
                    "calculation_note": item.calculation_note,
                }
                for item in plan.resource_needs
            ]
        )
        st.markdown("**Kaynak ihtiyacı ve stok karşılaştırma tablosu**")
        st.dataframe(
            needs_df,
            alt="Seçili ihbar için su, gıda, ilaç ve battaniye ihtiyacı, mevcut stok, tahsis ve eksik miktar tablosu",
            hide_index=True,
            column_config={
                "label": st.column_config.TextColumn("Kaynak"),
                "unit": st.column_config.TextColumn("Birim"),
                "required_quantity": st.column_config.NumberColumn("İhtiyaç", format="%d"),
                "available_stock": st.column_config.NumberColumn("Kullanılabilir stok", format="%d"),
                "allocated_quantity": st.column_config.NumberColumn("Önerilen tahsis", format="%d"),
                "shortfall_quantity": st.column_config.NumberColumn("Eksik miktar", format="%d"),
                "coverage_pct": st.column_config.ProgressColumn(
                    "Karşılama (%)",
                    min_value=0,
                    max_value=100,
                    format="%.1f",
                ),
                "status": st.column_config.TextColumn("Durum"),
                "calculation_note": st.column_config.TextColumn("Hesaplama gerekçesi"),
            },
        )

        if plan.allocations:
            alloc_df = pd.DataFrame(
                [
                    {
                        "depot_id": a.depot_id,
                        "depot_name": a.depot_name,
                        "depot_location": a.depot_location,
                        "depot_status": a.depot_status,
                        "resource_label": a.resource_label,
                        "allocated_quantity": a.allocated_quantity,
                        "unit": a.unit,
                        "remaining_depot_stock": a.remaining_depot_stock,
                        "estimated_dispatch_minutes": a.estimated_dispatch_minutes,
                    }
                    for a in plan.allocations
                ]
            )
            st.markdown("**Depo bazlı tahsis planı**")
            st.dataframe(
                alloc_df,
                alt="Seçili ihbar için depolardan önerilen kaynak tahsis kalemleri ve kalan stok tablosu",
                hide_index=True,
                column_config={
                    "depot_id": st.column_config.TextColumn("Depo kodu"),
                    "depot_name": st.column_config.TextColumn("Depo adı"),
                    "depot_location": st.column_config.TextColumn("Konum"),
                    "depot_status": st.column_config.TextColumn("Durum"),
                    "resource_label": st.column_config.TextColumn("Kaynak"),
                    "allocated_quantity": st.column_config.NumberColumn("Tahsis", format="%d"),
                    "unit": st.column_config.TextColumn("Birim"),
                    "remaining_depot_stock": st.column_config.NumberColumn("Kalan depo stoku", format="%d"),
                    "estimated_dispatch_minutes": st.column_config.NumberColumn("Tahmini çıkış (dk)", format="%d"),
                },
            )

    show_depot_inventory = st.toggle(
        "Örnek depo envanterini ve kaynak ajanı sınırlamalarını göster",
        value=False,
        key="show_resource_depots_inventory",
    )
    if show_depot_inventory:
        depot_df = pd.DataFrame(
            [
                {
                    "depot_id": d.depot_id,
                    "name": d.name,
                    "location": d.location,
                    "status": d.status,
                    "dispatch_minutes": d.dispatch_minutes,
                    "su": d.stock["su"],
                    "gida": d.stock["gida"],
                    "ilac": d.stock["ilac"],
                    "battaniye": d.stock["battaniye"],
                    "notes": d.notes,
                }
                for d in depots
            ]
        )
        st.dataframe(
            depot_df,
            alt="AFETNET simülasyon afet lojistik depoları ve güncel örnek stok tablosu",
            hide_index=True,
            column_config={
                "depot_id": st.column_config.TextColumn("Kod"),
                "name": st.column_config.TextColumn("Depo adı"),
                "location": st.column_config.TextColumn("Konum"),
                "status": st.column_config.TextColumn("Durum"),
                "dispatch_minutes": st.column_config.NumberColumn("Hazırlık (dk)", format="%d"),
                "su": st.column_config.NumberColumn("Su (L)", format="%d"),
                "gida": st.column_config.NumberColumn("Gıda (Paket)", format="%d"),
                "ilac": st.column_config.NumberColumn("İlaç (Kit)", format="%d"),
                "battaniye": st.column_config.NumberColumn("Battaniye (Adet)", format="%d"),
                "notes": st.column_config.TextColumn("Not"),
            },
        )
        st.warning(
            "\n".join(f"- {item}" for item in RESOURCE_AGENT_LIMITATIONS),
            title="Kaynak yönetim ajanı sınırlamaları",
            icon=":material/info:",
        )

elif active_agent_view == "Rota hesaplama (FAZ 09)":
    st.subheader("Rota hesaplama ajanı (FAZ 09)", icon=":material/route:")
    st.caption(
        "Örnek İzmir yol ağı grafı üzerinde başlangıç ve hedef noktası seçin, ek kapalı yollar belirleyin ve "
        "Dijkstra algoritmasıyla hesaplanan ana/alternatif rotaları tahmini süreleriyle inceleyin."
    )

    road_nodes, road_segments = _get_cached_road_network()
    node_label_map = {
        f"{node.name} ({node.district} · {node.node_id})": node.node_id
        for node in road_nodes
    }
    node_labels = list(node_label_map.keys())
    default_dest_idx = next(
        (idx for idx, label in enumerate(node_labels) if "IZM-KONAK" in label),
        min(1, len(node_labels) - 1),
    )

    route_ctrl_cols = st.columns([2, 2, 2], vertical_alignment="bottom")
    origin_label = route_ctrl_cols[0].selectbox(
        "Başlangıç noktası (ekip / depo)",
        options=node_labels,
        index=0,
        key="route_agent_origin_select",
    )
    destination_label = route_ctrl_cols[1].selectbox(
        "Hedef noktası (ihbar bölgesi)",
        options=node_labels,
        index=default_dest_idx,
        key="route_agent_destination_select",
    )
    opt_mode = route_ctrl_cols[2].segmented_control(
        "Rota optimizasyon modu",
        options=list(OPTIMIZATION_MODES),
        default="Güvenli Rota",
        key="route_agent_mode_select",
    )
    if opt_mode is None:
        opt_mode = "Güvenli Rota"

    node_name_by_id = {n.node_id: n.district for n in road_nodes}
    selectable_edges = {
        f"{seg.edge_id} · {seg.road_name} ({node_name_by_id[seg.source]} ↔ {node_name_by_id[seg.target]} · {seg.status})": seg.edge_id
        for seg in road_segments
        if seg.status != "Kapalı"
    }
    extra_closed_labels = st.multiselect(
        "Simülasyon için ek kapalı yollar seçin (varsayılan kapalı yollar otomatik dışlanır)",
        options=list(selectable_edges.keys()),
        default=[],
        key="route_agent_extra_closed_edges",
    )
    extra_closed_ids = [selectable_edges[label] for label in extra_closed_labels]

    route_plan = calculate_route(
        origin_node_id=node_label_map[origin_label],
        destination_node_id=node_label_map[destination_label],
        nodes=road_nodes,
        segments=road_segments,
        closed_edge_ids=extra_closed_ids,
        optimization_mode=str(opt_mode),
        max_alternatives=2,
    )

    primary_route = route_plan.primary_route
    route_kpis = st.columns(4)
    route_kpis[0].metric(
        "Tahmini varış süresi",
        f"~{primary_route.total_minutes:.0f} dk" if primary_route is not None else "Ulaşılamıyor",
        delta=route_plan.optimization_mode,
        delta_color="off",
        border=True,
        height="stretch",
    )
    route_kpis[1].metric(
        "Toplam mesafe",
        f"{primary_route.total_distance_km:.1f} km" if primary_route is not None else "—",
        delta=f"{len(primary_route.steps)} yol segmenti" if primary_route is not None else "Açık rota yok",
        delta_color="off",
        border=True,
        height="stretch",
    )
    route_kpis[2].metric(
        "Dışlanan kapalı yol",
        str(len(route_plan.excluded_edges)),
        delta="Dijkstra hesabından çıkarıldı",
        delta_color="off",
        border=True,
        height="stretch",
    )
    route_kpis[3].metric(
        "Alternatif rota sayısı",
        str(len(route_plan.alternative_routes)),
        delta="Yedek güzergâh hazır" if route_plan.alternative_routes else "Tek güzergâh / yok",
        delta_color="off",
        border=True,
        height="stretch",
    )

    if route_plan.reachable and primary_route is not None:
        st.info(
            route_plan.summary_rationale,
            title=f"Önerilen rota – {route_plan.origin_name} → {route_plan.destination_name}",
            icon=":material/route:",
        )
    else:
        st.error(
            route_plan.summary_rationale,
            title=f"Açık karayolu rotası bulunamadı – {route_plan.origin_name} → {route_plan.destination_name}",
            icon=":material/block:",
        )

    if route_plan.warnings:
        st.warning(
            "\n".join(f"- {warn}" for warn in route_plan.warnings),
            title="Yol ağı ve güvenlik uyarıları",
            icon=":material/warning:",
        )

    if primary_route is not None and primary_route.steps:
        steps_df = pd.DataFrame(
            [
                {
                    "step_no": idx + 1,
                    "edge_id": step.edge_id,
                    "from_name": step.from_name,
                    "to_name": step.to_name,
                    "road_name": step.road_name,
                    "road_type": step.road_type,
                    "status": step.status,
                    "distance_km": step.distance_km,
                    "estimated_minutes": step.estimated_minutes,
                }
                for idx, step in enumerate(primary_route.steps)
            ]
        )
        st.markdown("**Önerilen ana rota adım dökümü**")
        st.dataframe(
            steps_df,
            alt="Önerilen ana rotanın başlangıçtan hedefe yol segmenti, mesafe, durum ve tahmini süre adımları",
            hide_index=True,
            column_config={
                "step_no": st.column_config.NumberColumn("Adım", format="%d"),
                "edge_id": st.column_config.TextColumn("Yol kodu"),
                "from_name": st.column_config.TextColumn("Çıkış noktası"),
                "to_name": st.column_config.TextColumn("Varış noktası"),
                "road_name": st.column_config.TextColumn("Güzergâh / yol adı"),
                "road_type": st.column_config.TextColumn("Yol sınıfı"),
                "status": st.column_config.TextColumn("Durum"),
                "distance_km": st.column_config.NumberColumn("Mesafe (km)", format="%.1f"),
                "estimated_minutes": st.column_config.NumberColumn("Tahmini süre (dk)", format="%.1f"),
            },
        )

    if primary_route is not None:
        all_options = (primary_route, *route_plan.alternative_routes)
        options_df = pd.DataFrame(
            [
                {
                    "rank": opt.rank,
                    "label": opt.label,
                    "route_chain": " → ".join(opt.node_names),
                    "total_distance_km": opt.total_distance_km,
                    "total_minutes": opt.total_minutes,
                    "risk_segment_count": opt.risk_segment_count,
                    "effective_cost": opt.effective_cost,
                }
                for opt in all_options
            ]
        )
        st.markdown("**Ana ve alternatif rota karşılaştırması**")
        st.dataframe(
            options_df,
            alt="Dijkstra algoritmasıyla üretilen ana ve alternatif rotaların mesafe, tahmini süre ve riskli segment karşılaştırması",
            hide_index=True,
            column_config={
                "rank": st.column_config.NumberColumn("Sıra", format="%d"),
                "label": st.column_config.TextColumn("Rota tipi"),
                "route_chain": st.column_config.TextColumn("Güzergâh düğümleri"),
                "total_distance_km": st.column_config.NumberColumn("Toplam mesafe (km)", format="%.1f"),
                "total_minutes": st.column_config.NumberColumn("Tahmini süre (dk)", format="%.1f"),
                "risk_segment_count": st.column_config.NumberColumn("Riskli segment", format="%d"),
                "effective_cost": st.column_config.NumberColumn("Dijkstra ağırlığı", format="%.1f"),
            },
        )

    show_road_network = st.toggle(
        "Örnek yol ağı grafını ve rota ajanı sınırlamalarını göster",
        value=False,
        key="show_road_network_details",
    )
    if show_road_network:
        edges_df = pd.DataFrame(
            [
                {
                    "edge_id": seg.edge_id,
                    "road_name": seg.road_name,
                    "source": node_name_by_id[seg.source],
                    "target": node_name_by_id[seg.target],
                    "road_type": seg.road_type,
                    "status": "Kapalı (Simülasyon)" if seg.edge_id in extra_closed_ids else seg.status,
                    "distance_km": seg.distance_km,
                    "travel_minutes": seg.travel_minutes,
                    "risk_penalty_minutes": seg.risk_penalty_minutes,
                    "closure_reason": seg.closure_reason,
                }
                for seg in road_segments
            ]
        )
        st.dataframe(
            edges_df,
            alt="AFETNET örnek İzmir yol ağı kenarları, mesafe, süre, durum ve kapanma gerekçeleri",
            hide_index=True,
            column_config={
                "edge_id": st.column_config.TextColumn("Kod"),
                "road_name": st.column_config.TextColumn("Yol adı"),
                "source": st.column_config.TextColumn("Başlangıç"),
                "target": st.column_config.TextColumn("Bitiş"),
                "road_type": st.column_config.TextColumn("Sınıf"),
                "status": st.column_config.TextColumn("Durum"),
                "distance_km": st.column_config.NumberColumn("Mesafe (km)", format="%.1f"),
                "travel_minutes": st.column_config.NumberColumn("Temel süre (dk)", format="%.1f"),
                "risk_penalty_minutes": st.column_config.NumberColumn("Risk cezası (dk)", format="%.1f"),
                "closure_reason": st.column_config.TextColumn("Açıklama"),
            },
        )
        st.warning(
            "\n".join(f"- {item}" for item in ROUTE_AGENT_LIMITATIONS),
            title="Rota hesaplama ajanı sınırlamaları",
            icon=":material/info:",
        )

else:
    st.subheader("Tahmin ve denetim ajanları (FAZ 10)", icon=":material/query_stats:")
    st.caption(
        "Aktif ihbarlara göre kısa vadeli (6–48 saat) ihtiyaç/yoğunluk tahmini üretin ve "
        "seçili ihbar için ekip, kaynak ve rota çıktılarının çapraz tutarlılığını denetleyin."
    )

    if not incidents:
        st.info(
            "Tahmin ve denetim analizi için veritabanında en az bir ihbar bulunmalıdır. "
            "İsterseniz güvenli simülasyon ihbarlarını tek tıkla yükleyebilirsiniz.",
            title="Henüz kayıtlı ihbar yok",
            icon=":material/info:",
        )
        if st.button(
            "Örnek simülasyon ihbarlarını yükle",
            key="forecast_agents_seed_incidents_btn",
            icon=":material/add_circle:",
            type="primary",
        ):
            inserted = seed_sample_incidents()
            st.success(f"{inserted} adet örnek simülasyon ihbarı yüklendi.")
            st.rerun()
    else:
        ctrl_cols = st.columns([3, 1], vertical_alignment="bottom")
        incident_options = {
            f"#{inc['id']} · [{inc['severity']}] {inc['disaster_type']} – {inc['title']} ({inc['location']})": inc
            for inc in incidents
        }
        selected_audit_label = ctrl_cols[0].selectbox(
            "Çapraz denetim yapılacak ihbarı seçin",
            options=list(incident_options.keys()),
            key="audit_agent_incident_select",
        )
        horizon_hours = ctrl_cols[1].segmented_control(
            "Tahmin ufku (saat)",
            options=list(FORECAST_HORIZONS),
            default=24,
            key="forecast_agent_horizon_select",
        )
        if horizon_hours is None:
            horizon_hours = 24

        forecast_report = forecast_disaster_needs(incidents, horizon_hours=int(horizon_hours))
        selected_incident = incident_options[selected_audit_label]
        teams = _get_cached_field_teams()
        depots = _get_cached_resource_depots()
        road_nodes, road_segments = _get_cached_road_network()

        team_rec = recommend_team_for_incident(selected_incident, teams=teams)
        res_plan = plan_resources_for_incident(selected_incident, depots=depots, support_days=3)
        origin_loc = (
            team_rec.primary_team.team.base_location
            if team_rec.primary_team is not None
            else None
        )
        route_plan = plan_route_for_incident(
            selected_incident,
            origin_location=origin_loc,
            nodes=road_nodes,
            segments=road_segments,
        )
        audit_report = audit_agent_outputs(
            selected_incident,
            team_recommendation=team_rec,
            resource_plan=res_plan,
            route_plan=route_plan,
            forecast_report=forecast_report,
        )

        final_point = forecast_report.timeline[-1]
        fa_kpis = st.columns(4)
        fa_kpis[0].metric(
            f"+{forecast_report.horizon_hours}s yoğunluk",
            forecast_report.overall_intensity,
            delta=f"Eğilim: {forecast_report.trend_direction}",
            delta_color="off",
            border=True,
            height="stretch",
        )
        fa_kpis[1].metric(
            "Öngörülen kişi yükü",
            f"{final_point.projected_affected_people} kişi",
            delta=f"~{final_point.projected_incidents:.1f} ihbar",
            delta_color="off",
            border=True,
            height="stretch",
        )
        fa_kpis[2].metric(
            "Denetim durumu",
            audit_report.status,
            delta=f"{audit_report.critical_count} kritik · {audit_report.warning_count} uyarı",
            delta_color="off",
            border=True,
            height="stretch",
        )
        fa_kpis[3].metric(
            "Tutarlılık puanı",
            f"{audit_report.consistency_score:.1f} / 100",
            delta="İnsan onayı zorunlu",
            delta_color="off",
            border=True,
            height="stretch",
        )

        st.info(
            forecast_report.summary_rationale,
            title=f"Kısa vadeli ihtiyaç tahmini (+{forecast_report.horizon_hours} saat)",
            icon=":material/trending_up:",
        )

        timeline_df = pd.DataFrame(
            [
                {
                    "label": pt.label,
                    "projected_incidents": pt.projected_incidents,
                    "projected_affected_people": pt.projected_affected_people,
                    "projected_water_liters": pt.projected_water_liters,
                    "projected_food_packs": pt.projected_food_packs,
                    "projected_medical_kits": pt.projected_medical_kits,
                    "projected_blankets": pt.projected_blankets,
                    "intensity_level": pt.intensity_level,
                }
                for pt in forecast_report.timeline
            ]
        )
        st.markdown("**Zaman ufkuna göre öngörülen yoğunluk ve kaynak ihtiyacı**")
        st.dataframe(
            timeline_df,
            alt="6 ila 48 saatlik zaman ufkunda öngörülen ihbar, kişi ve temel yardım ihtiyacı tablosu",
            hide_index=True,
            column_config={
                "label": st.column_config.TextColumn("Ufuk"),
                "projected_incidents": st.column_config.NumberColumn("Öngörülen ihbar", format="%.1f"),
                "projected_affected_people": st.column_config.NumberColumn("Etkilenen kişi", format="%d"),
                "projected_water_liters": st.column_config.NumberColumn("Su (L)", format="%d"),
                "projected_food_packs": st.column_config.NumberColumn("Gıda (Paket)", format="%d"),
                "projected_medical_kits": st.column_config.NumberColumn("İlaç (Kit)", format="%d"),
                "projected_blankets": st.column_config.NumberColumn("Battaniye", format="%d"),
                "intensity_level": st.column_config.TextColumn("Yoğunluk"),
            },
        )

        if audit_report.status == "Kritik Çelişki":
            st.error(
                audit_report.summary_rationale,
                title=f"Denetim bulgusu – {audit_report.incident_title}",
                icon=":material/gpp_bad:",
            )
        elif audit_report.status == "Revizyon Önerilir":
            st.warning(
                audit_report.summary_rationale,
                title=f"Denetim bulgusu – {audit_report.incident_title}",
                icon=":material/fact_check:",
            )
        else:
            st.success(
                audit_report.summary_rationale,
                title=f"Denetim bulgusu – {audit_report.incident_title}",
                icon=":material/verified:",
            )

        findings_df = pd.DataFrame(
            [
                {
                    "code": f.code,
                    "severity": f.severity,
                    "category": f.category,
                    "title": f.title,
                    "detail": f.detail,
                    "recommendation": f.recommendation,
                }
                for f in audit_report.findings
            ]
        )
        st.markdown("**Çapraz denetim bulguları ve öneriler**")
        st.dataframe(
            findings_df,
            alt="Ekip, kaynak, rota ve tahmin ajanları arasındaki denetim bulguları tablosu",
            hide_index=True,
            column_config={
                "code": st.column_config.TextColumn("Kod"),
                "severity": st.column_config.TextColumn("Önem"),
                "category": st.column_config.TextColumn("Kategori"),
                "title": st.column_config.TextColumn("Bulgu"),
                "detail": st.column_config.TextColumn("Açıklama"),
                "recommendation": st.column_config.TextColumn("Önerilen aksiyon"),
            },
        )

        show_fa_limits = st.toggle(
            "Tahmin ve denetim ajanlarının sınırlamalarını göster",
            value=False,
            key="show_forecast_audit_limitations",
        )
        if show_fa_limits:
            st.warning(
                "\n".join(f"- {item}" for item in (*FORECAST_AGENT_LIMITATIONS, *AUDIT_AGENT_LIMITATIONS)),
                title="Tahmin ve denetim ajanları sınırlamaları",
                icon=":material/info:",
            )

st.divider()
st.subheader("LangGraph koordinasyon ve insan onay akışı (FAZ 11)", icon=":material/approval:")
with st.container(border=True):
    step_cols = st.columns(3)
    approval_steps = [
        ("1. Taslak plan üretimi", "LangGraph iş akışı ekip, kaynak, rota ve tahmin ajanlarını sırayla çalıştırır."),
        ("2. Tutarlılık denetimi", "Denetim ajanı ajan çıktıları arasındaki çelişkileri ve riskleri raporlar."),
        ("3. Yetkili insan onayı", "Karar verici planı onaylamadan veya revize etmeden aksiyon uygulanmaz."),
    ]
    for col, (step_name, step_detail) in zip(step_cols, approval_steps):
        with col.container(border=True, height="stretch"):
            st.markdown(f"**{step_name}**")
            st.caption(step_detail)

    st.space("small")
    if not incidents:
        st.caption("LangGraph operasyon planı oluşturmak için önce en az bir ihbar kaydı ekleyin veya örnek verileri yükleyin.")
    else:
        lg_incident_options = {
            f"#{inc['id']} · [{inc['severity']}] {inc['disaster_type']} – {inc['title']} ({inc['location']})": inc
            for inc in incidents
        }
        lg_ctrl_cols = st.columns([3, 1], vertical_alignment="bottom")
        selected_lg_label = lg_ctrl_cols[0].selectbox(
            "LangGraph operasyon planı üretilecek ihbarı seçin",
            options=list(lg_incident_options.keys()),
            key="langgraph_incident_select",
        )
        lg_support_days = lg_ctrl_cols[1].segmented_control(
            "Plan destek süresi (gün)",
            options=[1, 3, 5],
            default=3,
            key="langgraph_support_days",
        )
        if lg_support_days is None:
            lg_support_days = 3

        operator_note = st.text_input(
            "Yetkili karar verici notu (isteğe bağlı)",
            placeholder="Örn: Saha amiri teyidi alındı veya ek su tankeri eklensin",
            key="langgraph_operator_note",
        )

        active_plan = st.session_state.get("langgraph_operation_plan")
        selected_lg_incident = lg_incident_options[selected_lg_label]

        with st.container(horizontal=True):
            if st.button(
                "Operasyon planı oluştur",
                key="langgraph_run_plan_btn",
                icon=":material/play_arrow:",
                type="primary",
            ):
                active_plan = run_coordinated_operation_plan(
                    selected_lg_incident,
                    all_incidents=incidents,
                    teams=_get_cached_field_teams(),
                    depots=_get_cached_resource_depots(),
                    road_nodes=_get_cached_road_network()[0],
                    road_segments=_get_cached_road_network()[1],
                    support_days=int(lg_support_days),
                    forecast_horizon_hours=24,
                    human_decision="Onay Bekliyor",
                    human_note=operator_note,
                )
                st.session_state["langgraph_operation_plan"] = active_plan

            if st.button(
                "Planı onayla",
                key="langgraph_approve_btn",
                icon=":material/check_circle:",
                disabled=active_plan is None,
            ):
                active_plan = apply_human_approval_decision(
                    active_plan,
                    decision="Onaylandı",
                    note=operator_note,
                )
                st.session_state["langgraph_operation_plan"] = active_plan
                if active_plan.incident_id is not None:
                    update_incident_status(active_plan.incident_id, "Onaylandı")

            if st.button(
                "Revizyon iste",
                key="langgraph_revise_btn",
                icon=":material/edit_note:",
                disabled=active_plan is None,
            ):
                active_plan = apply_human_approval_decision(
                    active_plan,
                    decision="Revizyon İstendi",
                    note=operator_note,
                )
                st.session_state["langgraph_operation_plan"] = active_plan
                if active_plan.incident_id is not None:
                    update_incident_status(active_plan.incident_id, "İnceleniyor")

        if active_plan is not None:
            badge_color = (
                "green"
                if active_plan.approval_status == "Onaylandı"
                else "orange"
                if active_plan.approval_status == "Revizyon İstendi"
                else "blue"
            )
            st.badge(
                f"İnsan Onay Durumu: {active_plan.approval_status}",
                icon=":material/verified_user:",
                color=badge_color,
            )
            if active_plan.approval_status == "Onaylandı":
                st.success(
                    active_plan.plan_summary,
                    title=f"Onaylanan operasyon planı – {active_plan.incident_title}",
                    icon=":material/check_circle:",
                )
            elif active_plan.approval_status == "Revizyon İstendi":
                st.warning(
                    active_plan.plan_summary,
                    title=f"Revizyon istenen operasyon planı – {active_plan.incident_title}",
                    icon=":material/edit_note:",
                )
            else:
                st.info(
                    active_plan.plan_summary,
                    title=f"İnsan onayı bekleyen taslak plan – {active_plan.incident_title}",
                    icon=":material/pending_actions:",
                )

            if active_plan.human_note:
                st.caption(f"Yetkili notu: {active_plan.human_note}")

            st.markdown("**LangGraph yürütme izi**")
            for trace_step in active_plan.execution_trace:
                st.markdown(f"- {trace_step}")

            st.caption(" ".join(COORDINATOR_GRAPH_LIMITATIONS))
