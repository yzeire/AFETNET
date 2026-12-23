"""Uzman ajanlar ve çoklu ajan koordinasyonu ekranı (FAZ 07 aktif, FAZ 08–11 planlandı)."""

import pandas as pd
import streamlit as st

from src.agents import (
    TEAM_AGENT_LIMITATIONS,
    FieldTeam,
    load_field_teams,
    recommend_team_for_incident,
)
from src.db import list_priority_incidents, seed_sample_incidents


@st.cache_data(ttl=300)
def _get_cached_field_teams() -> tuple[FieldTeam, ...]:
    """Örnek saha ekipleri veri setini önbellekleyerek döndürür."""
    return load_field_teams()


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
        "Planlandı (FAZ 08)",
        "blue",
        ":material/pending:",
        ":material/inventory_2:",
        "Su, gıda, ilaç ve battaniye stoklarını karşılaştırıp eksikleri raporlar.",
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
st.subheader("Ekip koordinasyon ajanı (FAZ 07)", icon=":material/groups:")
st.caption(
    "Kayıtlı bir afet ihbarı seçerek uzmanlık, müsaitlik, kapasite ve konum yakınlığına göre "
    "gerekçeli saha ekibi önerisi oluşturun."
)

teams = _get_cached_field_teams()
incidents = list_priority_incidents()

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
