"""Uzman ajanlar ve çoklu ajan koordinasyonu ekranı (FAZ 07–08 aktif, FAZ 09–11 planlandı)."""

import pandas as pd
import streamlit as st

from src.agents import (
    RESOURCE_AGENT_LIMITATIONS,
    TEAM_AGENT_LIMITATIONS,
    FieldTeam,
    ResourceDepot,
    load_field_teams,
    load_resource_depots,
    plan_resources_for_incident,
    recommend_team_for_incident,
)
from src.db import list_priority_incidents, seed_sample_incidents


@st.cache_data(ttl=300)
def _get_cached_field_teams() -> tuple[FieldTeam, ...]:
    """Örnek saha ekipleri veri setini önbellekleyerek döndürür."""
    return load_field_teams()


@st.cache_data(ttl=300)
def _get_cached_resource_depots() -> tuple[ResourceDepot, ...]:
    """Örnek depo ve stok veri setini önbellekleyerek döndürür."""
    return load_resource_depots()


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
        "Planlandı (FAZ 09)",
        "blue",
        ":material/pending:",
        ":material/route:",
        "Dijkstra algoritmasıyla kapalı yolları dışlayarak alternatif rota hesaplar.",
    ),
    (
        "Tahmin ve denetim ajanları",
        "Planlandı (FAZ 10)",
        "blue",
        ":material/pending:",
        ":material/query_stats:",
        "İhtiyaç eğilimini tahmin eder ve diğer ajan çıktılarındaki çelişkileri denetler.",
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
    options=["Ekip koordinasyon (FAZ 07)", "Kaynak yönetim (FAZ 08)"],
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

else:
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

st.divider()
st.subheader("LangGraph koordinasyon ve insan onay akışı", icon=":material/approval:")
with st.container(border=True):
    step_cols = st.columns(3)
    approval_steps = [
        ("1. Taslak plan üretimi", "Uzman ajanların çıktıları ortak operasyon taslağında birleştirilir."),
        ("2. Tutarlılık denetimi", "Denetim ajanı ekip, kaynak ve rota çelişkilerini kontrol eder."),
        ("3. Yetkili insan onayı", "Karar verici planı onaylamadan hiçbir aksiyon uygulanmaz."),
    ]
    for col, (step_name, step_detail) in zip(step_cols, approval_steps):
        with col.container(border=True, height="stretch"):
            st.markdown(f"**{step_name}**")
            st.caption(step_detail)

    st.space("small")
    with st.container(horizontal=True):
        st.button(
            "Operasyon planı oluştur (FAZ 11)",
            icon=":material/play_arrow:",
            type="primary",
            disabled=True,
        )
        st.button(
            "Planı onayla",
            icon=":material/check_circle:",
            disabled=True,
        )
        st.button(
            "Revizyon iste",
            icon=":material/edit_note:",
            disabled=True,
        )
