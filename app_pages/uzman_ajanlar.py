"""Uzman ajanlar ve çoklu ajan koordinasyonu ekranı (FAZ 07–11 tamamlandı)."""

import pandas as pd
import streamlit as st

from src.agents import (
    AUDIT_AGENT_LIMITATIONS,
    COORDINATOR_AGENT_LIMITATIONS,
    FORECAST_AGENT_LIMITATIONS,
    FORECAST_HORIZON_OPTIONS,
    OPTIMIZATION_MODES,
    RESOURCE_AGENT_LIMITATIONS,
    ROUTE_AGENT_LIMITATIONS,
    TEAM_AGENT_LIMITATIONS,
    calculate_route,
    create_coordination_workflow,
    forecast_demand_and_trends,
    plan_resources_for_incident,
    recommend_team_for_incident,
    run_full_incident_audit,
)
from src.db import list_priority_incidents, seed_sample_incidents, update_incident_status
from src.models.streamlit_cache import (
    get_cached_field_teams as _get_cached_field_teams,
    get_cached_resource_depots as _get_cached_resource_depots,
    get_cached_road_network as _get_cached_road_network,
)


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
        "Kısa vadeli ihtiyaç/yoğunluk eğilimini tahmin eder ve diğer ajan çıktılarındaki çelişkileri denetler.",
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
        "Tahmin ajanı (FAZ 10)",
        "Denetim ajanı (FAZ 10)",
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

elif active_agent_view == "Tahmin ajanı (FAZ 10)":
    st.subheader("İhtiyaç ve yoğunluk eğilimi tahmin ajanı (FAZ 10)", icon=":material/query_stats:")
    st.caption(
        "Kayıtlı ihbarlar üzerinden seçilen tahmin ufku (6–48 saat) boyunca yoğunluk eğilimini, "
        "bölgesel sıcak noktaları ve kümülatif kaynak ihtiyacını simüle edin."
    )

    teams = _get_cached_field_teams()
    depots = _get_cached_resource_depots()

    if not incidents:
        st.info(
            "Kısa vadeli ihtiyaç ve yoğunluk tahmini üretebilmek için veritabanında en az bir ihbar bulunmalıdır. "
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
        horizon_hours = st.segmented_control(
            "Tahmin ufku (saat)",
            options=list(FORECAST_HORIZON_OPTIONS),
            default=24,
            key="forecast_agent_horizon_hours",
        )
        if horizon_hours is None:
            horizon_hours = 24

        forecast = forecast_demand_and_trends(
            incidents,
            horizon_hours=int(horizon_hours),
            depots=depots,
            teams=teams,
        )

        fc_kpis = st.columns(4)
        fc_kpis[0].metric(
            "Genel eğilim yönü",
            forecast.overall_trend_direction,
            delta=f"{forecast.analyzed_incident_count} ihbar analiz edildi",
            delta_color="off",
            border=True,
            height="stretch",
        )
        fc_kpis[1].metric(
            "Tepe yoğunluk penceresi",
            forecast.peak_window_label,
            delta=f"Ort. indeks {forecast.overall_intensity_index:.1f} / 100",
            delta_color="off",
            border=True,
            height="stretch",
        )
        fc_kpis[2].metric(
            "Öngörülen tepe kişi yükü",
            f"{forecast.projected_peak_affected_people} kişi",
            delta=f"Mevcut {forecast.total_current_affected_people} kişi",
            delta_color="off",
            border=True,
            height="stretch",
        )
        fc_kpis[3].metric(
            "Ekip kapasite yükü",
            f"%{forecast.team_capacity_utilization_pct:.1f}",
            delta="Takviye değerlendir" if forecast.team_capacity_utilization_pct >= 85 else "Kapasite içi",
            delta_color="off",
            border=True,
            height="stretch",
        )

        if any(rf.projected_shortfall > 0 for rf in forecast.resource_forecasts):
            st.warning(
                forecast.summary_rationale,
                title=f"{forecast.horizon_hours} saatlik eğilim özeti (stok riski)",
                icon=":material/trending_up:",
            )
        else:
            st.info(
                forecast.summary_rationale,
                title=f"{forecast.horizon_hours} saatlik eğilim özeti",
                icon=":material/query_stats:",
            )

        if forecast.warnings:
            st.warning(
                "\n".join(f"- {warn}" for warn in forecast.warnings),
                title="Erken uyarı ve hazırlık bildirimleri",
                icon=":material/warning:",
            )

        if forecast.time_buckets:
            buckets_df = pd.DataFrame(
                [
                    {
                        "window_label": b.window_label,
                        "intensity_index": b.intensity_index,
                        "projected_affected_people": b.projected_affected_people,
                        "projected_incident_load": b.projected_incident_load,
                        "intensity_level": b.intensity_level,
                    }
                    for b in forecast.time_buckets
                ]
            )
            st.markdown("**Zaman dilimi bazında yoğunluk eğilimi**")
            st.echarts_chart(
                {
                    "legend": {},
                    "tooltip": {"trigger": "axis"},
                    "dataset": {"source": buckets_df},
                    "xAxis": {"type": "category"},
                    "yAxis": [
                        {"type": "value", "name": "Yoğunluk (0-100)", "max": 100},
                        {"type": "value", "name": "Tahmini kişi"},
                    ],
                    "series": [
                        {
                            "type": "bar",
                            "name": "Yoğunluk indeksi",
                            "yAxisIndex": 0,
                            "encode": {"x": "window_label", "y": "intensity_index"},
                        },
                        {
                            "type": "line",
                            "name": "Öngörülen kişi yükü",
                            "yAxisIndex": 1,
                            "smooth": True,
                            "encode": {"x": "window_label", "y": "projected_affected_people"},
                        },
                    ],
                },
                alt=(
                    f"{forecast.horizon_hours} saatlik zaman dilimlerinde öngörülen operasyon yoğunluk indeksi "
                    f"ve kişi yükü eğilimi, tepe pencere {forecast.peak_window_label}"
                ),
            )

        res_fc_df = pd.DataFrame(
            [
                {
                    "label": rf.label,
                    "unit": rf.unit,
                    "projected_total_need": rf.projected_total_need,
                    "current_available_stock": rf.current_available_stock,
                    "projected_shortfall": rf.projected_shortfall,
                    "projected_coverage_pct": rf.projected_coverage_pct,
                    "estimated_depletion_hours": (
                        f"~{rf.estimated_depletion_hours:.1f} saat"
                        if rf.estimated_depletion_hours is not None
                        else f">{forecast.horizon_hours} saat"
                    ),
                    "risk_status": rf.risk_status,
                }
                for rf in forecast.resource_forecasts
            ]
        )
        st.markdown("**Kümülatif kaynak ihtiyacı ve stok dayanım tahmini**")
        st.dataframe(
            res_fc_df,
            alt="Tahmin dönemi boyunca su, gıda, ilaç ve battaniye toplam ihtiyacı, mevcut stok ve dayanım süresi tablosu",
            hide_index=True,
            column_config={
                "label": st.column_config.TextColumn("Kaynak"),
                "unit": st.column_config.TextColumn("Birim"),
                "projected_total_need": st.column_config.NumberColumn("Tahmini toplam ihtiyaç", format="%d"),
                "current_available_stock": st.column_config.NumberColumn("Kullanılabilir stok", format="%d"),
                "projected_shortfall": st.column_config.NumberColumn("Öngörülen açık", format="%d"),
                "projected_coverage_pct": st.column_config.ProgressColumn(
                    "Karşılama (%)",
                    min_value=0,
                    max_value=100,
                    format="%.1f",
                ),
                "estimated_depletion_hours": st.column_config.TextColumn("Stok dayanım süresi"),
                "risk_status": st.column_config.TextColumn("Stok durumu"),
            },
        )

        detail_cols = st.columns(2)
        with detail_cols[0]:
            trend_df = pd.DataFrame(
                [
                    {
                        "disaster_type": dt.disaster_type,
                        "current_incident_count": dt.current_incident_count,
                        "current_affected_people": dt.current_affected_people,
                        "projected_peak_load": dt.projected_peak_load,
                        "trend_direction": dt.trend_direction,
                    }
                    for dt in forecast.disaster_trends
                ]
            )
            st.markdown("**Afet türüne göre eğilim**")
            st.dataframe(
                trend_df,
                alt="Deprem, sel ve yangın türleri için ihbar sayısı, tepe yük ve eğilim yönü tablosu",
                hide_index=True,
                column_config={
                    "disaster_type": st.column_config.TextColumn("Afet türü"),
                    "current_incident_count": st.column_config.NumberColumn("İhbar", format="%d"),
                    "current_affected_people": st.column_config.NumberColumn("Kişi", format="%d"),
                    "projected_peak_load": st.column_config.NumberColumn("Tepe yük", format="%.2f"),
                    "trend_direction": st.column_config.TextColumn("Eğilim"),
                },
            )

        with detail_cols[1]:
            hotspot_df = pd.DataFrame(
                [
                    {
                        "district": hs.district,
                        "incident_count": hs.incident_count,
                        "affected_people": hs.affected_people,
                        "avg_risk_score": hs.avg_risk_score,
                        "projected_intensity_score": hs.projected_intensity_score,
                        "priority_note": hs.priority_note,
                    }
                    for hs in forecast.hotspot_districts
                ]
            )
            st.markdown("**Öncelikli sıcak nokta bölgeleri**")
            st.dataframe(
                hotspot_df,
                alt="İlçe bazında ihbar yoğunluğu, ortalama risk puanı ve öncelikli takip notu tablosu",
                hide_index=True,
                column_config={
                    "district": st.column_config.TextColumn("İlçe / bölge"),
                    "incident_count": st.column_config.NumberColumn("İhbar", format="%d"),
                    "affected_people": st.column_config.NumberColumn("Kişi", format="%d"),
                    "avg_risk_score": st.column_config.NumberColumn("Ort. risk", format="%.1f"),
                    "projected_intensity_score": st.column_config.ProgressColumn(
                        "Yoğunluk",
                        min_value=0,
                        max_value=100,
                        format="%.1f",
                    ),
                    "priority_note": st.column_config.TextColumn("Takip notu"),
                },
            )

    show_forecast_limits = st.toggle(
        "Tahmin ajanı varsayımlarını ve sınırlamalarını göster",
        value=False,
        key="show_forecast_agent_limitations",
    )
    if show_forecast_limits:
        st.warning(
            "\n".join(f"- {item}" for item in FORECAST_AGENT_LIMITATIONS),
            title="Tahmin ajanı sınırlamaları",
            icon=":material/info:",
        )

else:
    st.subheader("Tutarlılık ve güvenlik denetim ajanı (FAZ 10)", icon=":material/fact_check:")
    st.caption(
        "Seçili ihbar için ekip (FAZ 07), kaynak (FAZ 08), rota (FAZ 09) ve tahmin (FAZ 10) "
        "çıktılarını çapraz kontrol ederek çelişkileri, stok/ulaşım risklerini ve insan onayı kapısını denetleyin."
    )

    teams = _get_cached_field_teams()
    depots = _get_cached_resource_depots()
    road_nodes, road_segments = _get_cached_road_network()

    if not incidents:
        st.info(
            "Çapraz denetim çalıştırabilmek için veritabanında en az bir ihbar bulunmalıdır. "
            "İsterseniz güvenli simülasyon ihbarlarını tek tıkla yükleyebilirsiniz.",
            title="Henüz kayıtlı ihbar yok",
            icon=":material/info:",
        )
        if st.button(
            "Örnek simülasyon ihbarlarını yükle",
            key="audit_agents_seed_incidents_btn",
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
        audit_ctrl_cols = st.columns([3, 1, 2], vertical_alignment="bottom")
        selected_audit_label = audit_ctrl_cols[0].selectbox(
            "Denetlenecek ihbarı seçin",
            options=list(incident_options.keys()),
            key="audit_agent_incident_select",
        )
        audit_support_days = audit_ctrl_cols[1].segmented_control(
            "Destek süresi (gün)",
            options=[1, 3, 5, 7],
            default=3,
            key="audit_agent_support_days",
        )
        if audit_support_days is None:
            audit_support_days = 3

        audit_opt_mode = audit_ctrl_cols[2].segmented_control(
            "Rota modu",
            options=list(OPTIMIZATION_MODES),
            default="Güvenli Rota",
            key="audit_agent_route_mode",
        )
        if audit_opt_mode is None:
            audit_opt_mode = "Güvenli Rota"

        node_name_by_id = {n.node_id: n.district for n in road_nodes}
        selectable_audit_edges = {
            f"{seg.edge_id} · {seg.road_name} ({node_name_by_id[seg.source]} ↔ {node_name_by_id[seg.target]})": seg.edge_id
            for seg in road_segments
            if seg.status != "Kapalı"
        }
        audit_closed_labels = st.multiselect(
            "Denetim senaryosu için ek kapalı yollar (çelişki testi için isteğe bağlı)",
            options=list(selectable_audit_edges.keys()),
            default=[],
            key="audit_agent_closed_edges",
        )
        audit_closed_ids = [selectable_audit_edges[label] for label in audit_closed_labels]

        selected_incident = incident_options[selected_audit_label]
        audit_report, team_rec, resource_plan, route_plan, _ = run_full_incident_audit(
            selected_incident,
            all_incidents=incidents,
            support_days=int(audit_support_days),
            horizon_hours=24,
            optimization_mode=str(audit_opt_mode),
            closed_edge_ids=audit_closed_ids,
            teams=teams,
            depots=depots,
            nodes=road_nodes,
            segments=road_segments,
        )

        aud_kpis = st.columns(4)
        aud_kpis[0].metric(
            "Denetim sonucu",
            audit_report.overall_status,
            delta=f"{len(audit_report.audited_agents)} ajan denetlendi",
            delta_color="off",
            border=True,
            height="stretch",
        )
        aud_kpis[1].metric(
            "Tutarlılık puanı",
            f"{audit_report.consistency_score:.1f} / 100",
            delta=f"{audit_report.passed_count} kontrol uygun",
            delta_color="off",
            border=True,
            height="stretch",
        )
        aud_kpis[2].metric(
            "Kritik çelişki",
            str(audit_report.critical_count),
            delta=f"{audit_report.warning_count} uyarı · {audit_report.info_count} bilgi",
            delta_color="off",
            border=True,
            height="stretch",
        )
        aud_kpis[3].metric(
            "İnsan onayı kapısı",
            "Zorunlu" if audit_report.requires_human_approval else "İhlal",
            delta="Otomatik sevk kapalı",
            delta_color="off",
            border=True,
            height="stretch",
        )

        if audit_report.overall_status == "Revizyon Gerekli":
            st.error(
                audit_report.summary_rationale,
                title=f"Revizyon gerekli – {audit_report.incident_title}",
                icon=":material/error:",
            )
        elif audit_report.overall_status == "Koşullu / Uyarı Var":
            st.warning(
                audit_report.summary_rationale,
                title=f"Koşullu onay / uyarı var – {audit_report.incident_title}",
                icon=":material/warning:",
            )
        else:
            st.success(
                audit_report.summary_rationale,
                title=f"İnsan onayına hazır – {audit_report.incident_title}",
                icon=":material/verified:",
            )

        cross_summary_df = pd.DataFrame(
            [
                {
                    "agent": "Ekip Koordinasyon (FAZ 07)",
                    "summary": (
                        f"{team_rec.primary_team.team.name} ({team_rec.primary_team.team.status}, "
                        f"ETA ~{team_rec.primary_team.estimated_eta_minutes} dk)"
                        if team_rec.primary_team is not None
                        else "Uygun ekip bulunamadı"
                    ),
                },
                {
                    "agent": "Kaynak Yönetim (FAZ 08)",
                    "summary": (
                        f"%{resource_plan.overall_coverage_pct:.1f} karşılama · "
                        f"{len(resource_plan.shortage_items)} eksik kalem · "
                        f"{len(resource_plan.allocations)} depo tahsisi"
                    ),
                },
                {
                    "agent": "Rota Hesaplama (FAZ 09)",
                    "summary": (
                        f"Açık rota: ~{route_plan.primary_route.total_minutes:.0f} dk "
                        f"({route_plan.primary_route.total_distance_km:.1f} km, "
                        f"{route_plan.primary_route.risk_segment_count} riskli segment)"
                        if route_plan.reachable and route_plan.primary_route is not None
                        else f"Ulaşılamıyor ({len(route_plan.excluded_edges)} kapalı yol)"
                    ),
                },
            ]
        )
        st.markdown("**Denetlenen ajan çıktıları özeti**")
        st.dataframe(
            cross_summary_df,
            alt="Seçili ihbar için ekip, kaynak ve rota ajanlarının denetlenen temel çıktıları",
            hide_index=True,
            column_config={
                "agent": st.column_config.TextColumn("Uzman ajan"),
                "summary": st.column_config.TextColumn("Üretilen çıktı özeti"),
            },
        )

        findings_df = pd.DataFrame(
            [
                {
                    "check_code": f.check_code,
                    "severity": f.severity,
                    "category": f.category,
                    "related_agents": ", ".join(f.related_agents),
                    "title": f.title,
                    "detail": f.detail,
                    "recommended_action": f.recommended_action,
                }
                for f in audit_report.findings
            ]
        )
        st.markdown("**Çapraz tutarlılık denetim bulguları**")
        st.dataframe(
            findings_df,
            alt="Ekip, kaynak, rota ve tahmin çıktıları arasındaki çapraz denetim kontrolleri, önem derecesi ve önerilen aksiyonlar",
            hide_index=True,
            column_config={
                "check_code": st.column_config.TextColumn("Kontrol"),
                "severity": st.column_config.TextColumn("Önem"),
                "category": st.column_config.TextColumn("Kategori"),
                "related_agents": st.column_config.TextColumn("İlgili ajanlar"),
                "title": st.column_config.TextColumn("Bulgu"),
                "detail": st.column_config.TextColumn("Açıklama"),
                "recommended_action": st.column_config.TextColumn("Önerilen aksiyon"),
            },
        )

    show_audit_limits = st.toggle(
        "Denetim ajanı kapsamını ve sınırlamalarını göster",
        value=False,
        key="show_audit_agent_limitations",
    )
    if show_audit_limits:
        st.warning(
            "\n".join(f"- {item}" for item in AUDIT_AGENT_LIMITATIONS),
            title="Denetim ajanı sınırlamaları",
            icon=":material/info:",
        )

st.divider()
st.subheader("LangGraph koordinasyon ve insan onay akışı (FAZ 11)", icon=":material/approval:")
st.caption(
    "Beş uzman ajanı (Ekip, Kaynak, Rota, Tahmin, Denetim) LangGraph StateGraph iş akışında "
    "birleştirerek operasyon taslağı oluşturun ve yetkili insan onay kapısından geçirin."
)

lg_teams = _get_cached_field_teams()
lg_depots = _get_cached_resource_depots()
lg_nodes, lg_segments = _get_cached_road_network()

if "langgraph_coordinator_runner" not in st.session_state:
    st.session_state["langgraph_coordinator_runner"] = create_coordination_workflow(
        teams=lg_teams,
        depots=lg_depots,
        nodes=lg_nodes,
        segments=lg_segments,
    )

lg_runner = st.session_state["langgraph_coordinator_runner"]
lg_result = st.session_state.get("langgraph_workflow_result")

with st.container(border=True):
    step_cols = st.columns(3)
    if lg_result is None:
        step_badges = [
            ("Bekliyor", "gray", ":material/hourglass_empty:"),
            ("Bekliyor", "gray", ":material/hourglass_empty:"),
            ("Onay kapısı hazır", "blue", ":material/verified_user:"),
        ]
    else:
        audit_st = lg_result.draft_plan.audit_status
        audit_badge_color = (
            "red"
            if audit_st == "Revizyon Gerekli"
            else ("orange" if audit_st == "Koşullu / Uyarı Var" else "green")
        )
        if lg_result.workflow_status == "Onaylandı":
            gate_badge = ("Onaylandı", "green", ":material/check_circle:")
        elif lg_result.workflow_status == "Reddedildi":
            gate_badge = ("Reddedildi", "red", ":material/cancel:")
        elif lg_result.draft_plan.revision_count > 0:
            gate_badge = (
                f"Revizyon #{lg_result.draft_plan.revision_count} · Onay bekliyor",
                "orange",
                ":material/edit_note:",
            )
        else:
            gate_badge = ("İnsan onayı bekliyor", "orange", ":material/pending_actions:")

        step_badges = [
            (
                f"Tamamlandı (Tur #{lg_result.draft_plan.revision_count})",
                "green",
                ":material/check_circle:",
            ),
            (audit_st, audit_badge_color, ":material/fact_check:"),
            gate_badge,
        ]

    approval_steps = [
        ("1. Taslak plan üretimi", "Uzman ajanların çıktıları ortak operasyon taslağında birleştirilir."),
        ("2. Tutarlılık denetimi", "Denetim ajanı ekip, kaynak, rota ve tahmin çelişkilerini kontrol eder."),
        ("3. Yetkili insan onayı", "Karar verici planı onaylamadan hiçbir aksiyon uygulanmaz."),
    ]
    for col, (step_name, step_detail), (b_label, b_color, b_icon) in zip(
        step_cols, approval_steps, step_badges
    ):
        with col.container(border=True, height="stretch"):
            st.badge(b_label, icon=b_icon, color=b_color)
            st.markdown(f"**{step_name}**")
            st.caption(step_detail)

    st.space("small")

    if not incidents:
        st.info(
            "LangGraph çoklu ajan koordinasyon akışını başlatmak için en az bir ihbar kaydı gerekir. "
            "Yukarıdaki bölümden örnek simülasyon ihbarlarını yükleyebilirsiniz.",
            title="Koordinasyon için kayıtlı ihbar bekleniyor",
            icon=":material/info:",
        )
    else:
        lg_incident_options = {
            f"#{inc['id']} · [{inc['severity']}] {inc['disaster_type']} – {inc['title']} ({inc['location']})": inc
            for inc in incidents
        }
        lg_ctrl_cols = st.columns([3, 1, 1, 2], vertical_alignment="bottom")
        lg_selected_label = lg_ctrl_cols[0].selectbox(
            "Koordinasyon planı üretilecek ihbarı seçin",
            options=list(lg_incident_options.keys()),
            key="lg_incident_select",
        )
        lg_support_days = lg_ctrl_cols[1].segmented_control(
            "Destek (gün)",
            options=[1, 3, 5, 7],
            default=3,
            key="lg_support_days",
        )
        if lg_support_days is None:
            lg_support_days = 3

        lg_horizon_hours = lg_ctrl_cols[2].segmented_control(
            "Ufuk (saat)",
            options=list(FORECAST_HORIZON_OPTIONS),
            default=24,
            key="lg_horizon_hours",
        )
        if lg_horizon_hours is None:
            lg_horizon_hours = 24

        lg_route_mode = lg_ctrl_cols[3].segmented_control(
            "Rota modu",
            options=list(OPTIMIZATION_MODES),
            default="Güvenli Rota",
            key="lg_route_mode",
        )
        if lg_route_mode is None:
            lg_route_mode = "Güvenli Rota"

        lg_node_name_by_id = {n.node_id: n.district for n in lg_nodes}
        lg_selectable_edges = {
            f"{seg.edge_id} · {seg.road_name} ({lg_node_name_by_id[seg.source]} ↔ {lg_node_name_by_id[seg.target]})": seg.edge_id
            for seg in lg_segments
            if seg.status != "Kapalı"
        }
        lg_closed_labels = st.multiselect(
            "Koordinasyon senaryosu için ek kapalı yollar (isteğe bağlı)",
            options=list(lg_selectable_edges.keys()),
            default=[],
            key="lg_closed_edges",
        )
        lg_closed_ids = [lg_selectable_edges[label] for label in lg_closed_labels]

        with st.container(horizontal=True):
            start_clicked = st.button(
                "Operasyon planı oluştur (LangGraph)",
                key="lg_start_workflow_btn",
                icon=":material/play_arrow:",
                type="primary",
            )
            reset_clicked = st.button(
                "Akışı sıfırla",
                key="lg_reset_workflow_btn",
                icon=":material/restart_alt:",
                disabled=lg_result is None,
            )

        if start_clicked:
            selected_lg_incident = lg_incident_options[lg_selected_label]
            try:
                lg_result = lg_runner.start_workflow(
                    selected_lg_incident,
                    all_incidents=incidents,
                    support_days=int(lg_support_days),
                    horizon_hours=int(lg_horizon_hours),
                    optimization_mode=str(lg_route_mode),
                    closed_edge_ids=lg_closed_ids,
                )
                st.session_state["langgraph_workflow_result"] = lg_result
                st.rerun()
            except ValueError as exc:
                st.error(str(exc), icon=":material/error:")

        if reset_clicked:
            st.session_state.pop("langgraph_workflow_result", None)
            st.rerun()

        if lg_result is not None:
            draft = lg_result.draft_plan
            st.divider()

            lg_kpis = st.columns(4)
            lg_kpis[0].metric(
                "Akış durumu",
                lg_result.workflow_status,
                delta=f"Revizyon #{draft.revision_count} · {lg_result.thread_id}",
                delta_color="off",
                border=True,
                height="stretch",
            )
            lg_kpis[1].metric(
                "Denetim tutarlılığı",
                f"{draft.audit_consistency_score:.1f} / 100",
                delta=draft.audit_status,
                delta_color="off",
                border=True,
                height="stretch",
            )
            lg_kpis[2].metric(
                "Kaynak karşılama",
                f"%{draft.resource_coverage_pct:.1f}",
                delta=f"{draft.resource_shortage_count} eksik · {draft.support_days} gün",
                delta_color="off",
                border=True,
                height="stretch",
            )
            lg_kpis[3].metric(
                "Rota süresi",
                f"~{draft.route_minutes:.0f} dk" if draft.route_reachable and draft.route_minutes is not None else "Ulaşılamıyor",
                delta=draft.optimization_mode,
                delta_color="off",
                border=True,
                height="stretch",
            )

            if lg_result.workflow_status == "Onaylandı":
                st.success(
                    (
                        f"Operasyon planı onaylandı. {draft.executive_summary} "
                        f"Onaylayan: {lg_result.final_decision.reviewer_name} "
                        f"({lg_result.final_decision.decided_at})."
                        if lg_result.final_decision is not None
                        else f"Operasyon planı onaylandı. {draft.executive_summary}"
                    ),
                    title=f"Operasyon planı onaylandı – {draft.incident_title}",
                    icon=":material/check_circle:",
                )
            elif lg_result.workflow_status == "Reddedildi":
                st.error(
                    (
                        f"Plan {lg_result.final_decision.reviewer_name} tarafından reddedildi. "
                        f"Not: {lg_result.final_decision.note or 'Ek not belirtilmedi.'}"
                        if lg_result.final_decision is not None
                        else "Operasyon planı reddedildi."
                    ),
                    title=f"Operasyon planı reddedildi – {draft.incident_title}",
                    icon=":material/cancel:",
                )
            elif draft.audit_critical_count > 0 or draft.audit_warning_count > 0:
                st.warning(
                    draft.executive_summary,
                    title=f"İnsan onayı bekleniyor (Denetim uyarısı var) – {draft.incident_title}",
                    icon=":material/pending_actions:",
                )
            else:
                st.info(
                    draft.executive_summary,
                    title=f"İnsan onayı bekleniyor – {draft.incident_title}",
                    icon=":material/pending_actions:",
                )

            plan_summary_df = pd.DataFrame(
                [
                    {"module": "Ekip Koordinasyon (FAZ 07)", "output": draft.primary_team_summary},
                    {"module": "Destek Ekipleri (FAZ 07)", "output": draft.support_teams_summary},
                    {"module": "Kaynak Yönetim (FAZ 08)", "output": draft.resource_summary},
                    {"module": "Rota Hesaplama (FAZ 09)", "output": draft.route_summary},
                    {
                        "module": "Tahmin Ajanı (FAZ 10)",
                        "output": f"{draft.forecast_trend_direction} · Tepe pencere: {draft.forecast_peak_window}",
                    },
                    {
                        "module": "Denetim Ajanı (FAZ 10)",
                        "output": f"{draft.audit_status} ({draft.audit_consistency_score:.1f}/100) · {draft.audit_summary}",
                    },
                ]
            )
            st.markdown("**Birleştirilmiş operasyon taslağı (5 uzman ajan çıktısı)**")
            st.dataframe(
                plan_summary_df,
                alt="LangGraph koordinasyon akışında birleştirilen ekip, kaynak, rota, tahmin ve denetim çıktıları tablosu",
                hide_index=True,
                column_config={
                    "module": st.column_config.TextColumn("Ajan / katman"),
                    "output": st.column_config.TextColumn("Önerilen operasyon çıktısı"),
                },
            )

            if lg_result.awaiting_human_approval:
                with st.container(border=True):
                    st.markdown("**Yetkili insan onay kapısı (LangGraph `interrupt` bekleme noktası)**")
                    st.caption(
                        "Planı onaylayabilir, yukarıdaki parametreleri değiştirip revizyon isteyebilir "
                        "veya planı reddedebilirsiniz. Revizyon istendiğinde LangGraph akışı uzman ajanları "
                        "güncel parametrelerle yeniden çalıştırır."
                    )
                    gate_cols = st.columns([2, 3])
                    reviewer_name = gate_cols[0].text_input(
                        "Yetkili karar verici adı",
                        value="AFETNET Operasyon Koordinatörü",
                        key="lg_reviewer_name",
                    )
                    decision_note = gate_cols[1].text_input(
                        "Karar veya revizyon gerekçesi",
                        placeholder="Örn. Destek süresi 5 güne çıkarılarak yeniden planlansın veya onaylandı.",
                        key="lg_decision_note",
                    )
                    sync_db_status = st.checkbox(
                        "Plan onaylandığında ihbar durumunu SQLite veritabanında 'Onaylandı' olarak güncelle",
                        value=True,
                        key="lg_sync_db_status",
                    )

                    with st.container(horizontal=True):
                        approve_btn = st.button(
                            "Planı onayla",
                            key="lg_approve_btn",
                            icon=":material/check_circle:",
                            type="primary",
                        )
                        revise_btn = st.button(
                            "Revizyon iste",
                            key="lg_revise_btn",
                            icon=":material/edit_note:",
                        )
                        reject_btn = st.button(
                            "Planı reddet",
                            key="lg_reject_btn",
                            icon=":material/cancel:",
                        )

                    if approve_btn:
                        try:
                            updated_res = lg_runner.submit_human_decision(
                                lg_result.thread_id,
                                decision="Onayla",
                                reviewer_name=reviewer_name,
                                note=decision_note,
                            )
                            if sync_db_status and draft.incident_id is not None:
                                update_incident_status(draft.incident_id, "Onaylandı")
                            st.session_state["langgraph_workflow_result"] = updated_res
                            st.rerun()
                        except ValueError as exc:
                            st.error(str(exc), icon=":material/error:")

                    if revise_btn:
                        try:
                            updated_res = lg_runner.submit_human_decision(
                                lg_result.thread_id,
                                decision="Revizyon İste",
                                reviewer_name=reviewer_name,
                                note=decision_note,
                                support_days=int(lg_support_days),
                                horizon_hours=int(lg_horizon_hours),
                                optimization_mode=str(lg_route_mode),
                                closed_edge_ids=lg_closed_ids,
                            )
                            st.session_state["langgraph_workflow_result"] = updated_res
                            st.rerun()
                        except ValueError as exc:
                            st.error(str(exc), icon=":material/error:")

                    if reject_btn:
                        try:
                            updated_res = lg_runner.submit_human_decision(
                                lg_result.thread_id,
                                decision="Reddet",
                                reviewer_name=reviewer_name,
                                note=decision_note,
                            )
                            st.session_state["langgraph_workflow_result"] = updated_res
                            st.rerun()
                        except ValueError as exc:
                            st.error(str(exc), icon=":material/error:")

            trace_df = pd.DataFrame(
                [
                    {
                        "step_order": item.step_order,
                        "node_name": item.node_name,
                        "agent_label": item.agent_label,
                        "status": item.status,
                        "summary": item.summary,
                    }
                    for item in lg_result.execution_trace
                ]
            )
            st.markdown("**LangGraph düğüm yürütme izi**")
            st.dataframe(
                trace_df,
                alt="LangGraph koordinasyon grafındaki düğümlerin çalışma sırası, durumu ve özet çıktıları",
                hide_index=True,
                column_config={
                    "step_order": st.column_config.NumberColumn("Adım", format="%d"),
                    "node_name": st.column_config.TextColumn("Düğüm"),
                    "agent_label": st.column_config.TextColumn("Ajan / aşama"),
                    "status": st.column_config.TextColumn("Durum"),
                    "summary": st.column_config.TextColumn("Özet"),
                },
            )

            if lg_result.decision_history:
                history_df = pd.DataFrame(
                    [
                        {
                            "revision_round": rec.revision_round,
                            "decision": rec.decision,
                            "reviewer_name": rec.reviewer_name,
                            "note": rec.note or "—",
                            "decided_at": rec.decided_at,
                        }
                        for rec in lg_result.decision_history
                    ]
                )
                st.markdown("**İnsan onay ve revizyon karar geçmişi**")
                st.dataframe(
                    history_df,
                    alt="Yetkili karar vericinin bu koordinasyon oturumunda verdiği onay, revizyon ve ret kararları",
                    hide_index=True,
                    column_config={
                        "revision_round": st.column_config.NumberColumn("Tur", format="%d"),
                        "decision": st.column_config.TextColumn("Karar"),
                        "reviewer_name": st.column_config.TextColumn("Yetkili"),
                        "note": st.column_config.TextColumn("Not"),
                        "decided_at": st.column_config.TextColumn("Zaman (UTC)"),
                    },
                )

show_langgraph_limits = st.toggle(
    "LangGraph akış şemasını ve koordinatör sınırlamalarını göster",
    value=False,
    key="show_langgraph_coordinator_limitations",
)
if show_langgraph_limits:
    st.code(lg_runner.get_graph_mermaid(), language="mermaid")
    st.warning(
        "\n".join(f"- {item}" for item in COORDINATOR_AGENT_LIMITATIONS),
        title="LangGraph koordinasyon ajanı sınırlamaları",
        icon=":material/info:",
    )
