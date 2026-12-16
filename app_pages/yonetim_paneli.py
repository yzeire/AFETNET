"""Yönetim paneli ekranı – canlı KPI metrikleri, dağılım grafikleri ve öncelikli ihbar listesi (FAZ 04)."""

import pandas as pd
import streamlit as st

from src.db import (
    INCIDENT_SEVERITIES,
    INCIDENT_TYPES,
    TIME_WINDOWS,
    get_dashboard_summary,
    list_priority_incidents,
    seed_sample_incidents,
)

st.caption("SQLite veritabanındaki afet ihbarlarının canlı KPI özeti, tür/aciliyet dağılımları ve öncelikli müdahale listesi.")


def _reset_dashboard_filters() -> None:
    """Yönetim paneli filtrelerini varsayılan tüm kayıt görünümüne sıfırlar."""
    st.session_state["dashboard_type_filter"] = list(INCIDENT_TYPES)
    st.session_state["dashboard_severity_filter"] = list(INCIDENT_SEVERITIES)
    st.session_state["dashboard_time_filter"] = "Tüm kayıtlar"


with st.container(border=True):
    filter_col1, filter_col2 = st.columns([1, 1.15])
    with filter_col1:
        selected_types = st.pills(
            "Afet türü filtresi",
            options=list(INCIDENT_TYPES),
            selection_mode="multi",
            default=list(INCIDENT_TYPES),
            key="dashboard_type_filter",
        )
    with filter_col2:
        selected_severities = st.pills(
            "Aciliyet filtresi",
            options=list(INCIDENT_SEVERITIES),
            selection_mode="multi",
            default=list(INCIDENT_SEVERITIES),
            key="dashboard_severity_filter",
        )

    time_col, action_col = st.columns([2, 1], vertical_alignment="bottom")
    with time_col:
        raw_time_window = st.segmented_control(
            "Zaman aralığı",
            options=list(TIME_WINDOWS),
            default="Tüm kayıtlar",
            key="dashboard_time_filter",
        )
    with action_col:
        st.button(
            "Filtreleri sıfırla",
            key="reset_dashboard_filters",
            icon=":material/restart_alt:",
            on_click=_reset_dashboard_filters,
            width="stretch",
        )

selected_time = raw_time_window or "Tüm kayıtlar"

summary = get_dashboard_summary(
    disaster_types=selected_types,
    severities=selected_severities,
    time_window=selected_time,
)
priority_incidents = list_priority_incidents(
    disaster_types=selected_types,
    severities=selected_severities,
    time_window=selected_time,
)

if summary["all_incidents_count"] == 0:
    with st.container(border=True):
        st.info(
            "SQLite veritabanında henüz kayıtlı ihbar bulunmuyor. İhbar sistemi ekranından yeni kayıt "
            "ekleyebilir veya yönetim panelini hemen test etmek için güvenli örnek simülasyon verilerini yükleyebilirsiniz.",
            title="Veritabanında henüz ihbar kaydı yok",
            icon=":material/database:",
        )
        with st.container(horizontal=True):
            if st.button(
                "Örnek simülasyon ihbarlarını yükle (6 kayıt)",
                key="seed_sample_incidents_btn",
                icon=":material/dataset:",
                type="primary",
            ):
                seed_sample_incidents()
                st.rerun()
            if st.button(
                "İhbar sistemi ekranına git",
                key="goto_ihbar_empty_btn",
                icon=":material/campaign:",
            ):
                st.switch_page("app_pages/ihbar_sistemi.py")

with st.grid(4):
    st.metric(
        "Toplam ihbar",
        f"{summary['total_incidents']}",
        border=True,
        height="stretch",
        help="Seçili afet türü, aciliyet ve zaman filtrelerine uyan toplam ihbar sayısı.",
    )
    st.metric(
        "Kritik / yüksek aciliyet",
        f"{summary['high_critical_count']}",
        border=True,
        height="stretch",
        help="Öncelikli değerlendirme gerektiren Kritik ve Yüksek aciliyetli ihbarların toplamı.",
    )
    st.metric(
        "Açık ihbar (Yeni / İnceleniyor)",
        f"{summary['open_incidents_count']}",
        border=True,
        height="stretch",
        help="Henüz Planlandı veya Onaylandı aşamasına geçmemiş aktif ihbar sayısı.",
    )
    st.metric(
        "Etkilenen kişi tahmini",
        f"{summary['total_affected_people']}",
        border=True,
        height="stretch",
        help="Filtrelenen ihbarlardaki tahmini etkilenen kişi sayılarının toplamı.",
    )

with st.container(horizontal=True, vertical_alignment="center"):
    st.badge(
        f"Gösterilen: {summary['total_incidents']} / {summary['all_incidents_count']} kayıt",
        icon=":material/filter_alt:",
        color="blue",
    )
    st.badge(
        f"Kritik: {summary['critical_count']}",
        icon=":material/emergency:",
        color="red",
    )
    st.badge(
        f"Yüksek: {summary['high_count']}",
        icon=":material/priority_high:",
        color="orange",
    )
    st.badge(
        f"Orta: {summary['medium_count']}",
        icon=":material/warning:",
        color="violet",
    )
    st.badge(
        f"Düşük: {summary['low_count']}",
        icon=":material/check_circle:",
        color="green",
    )

col1, col2 = st.columns(2)

type_df = pd.DataFrame(summary["by_disaster_type"]).rename(
    columns={
        "disaster_type": "Afet türü",
        "incident_count": "Toplam ihbar",
        "critical_high_count": "Kritik / yüksek",
        "affected_people": "Etkilenen kişi",
    }
)
if summary["total_incidents"] > 0:
    top_type = max(summary["by_disaster_type"], key=lambda item: item["incident_count"])
    type_chart_alt = (
        f"Afet türlerine göre ihbar dağılımı; en yüksek kayıt {top_type['disaster_type']} "
        f"kategorisinde ({top_type['incident_count']} ihbar)"
    )
else:
    type_chart_alt = "Seçili filtrelerde afet türlerine göre kayıtlı ihbar bulunmuyor"

with col1.container(border=True, height="stretch"):
    st.subheader("Afet türü dağılım grafiği", icon=":material/bar_chart:")
    st.caption("Kategorilere göre toplam ihbar sayısı ve kritik/yüksek aciliyetli kayıtların karşılaştırması.")
    st.echarts_chart(
        {
            "legend": {"top": 0},
            "tooltip": {"trigger": "axis"},
            "grid": {"left": "4%", "right": "4%", "bottom": "4%", "top": 42, "containLabel": True},
            "dataset": {"source": type_df[["Afet türü", "Toplam ihbar", "Kritik / yüksek"]]},
            "xAxis": {"type": "category"},
            "yAxis": {"type": "value", "minInterval": 1},
            "series": [
                {
                    "type": "bar",
                    "name": "Toplam ihbar",
                    "encode": {"x": "Afet türü", "y": "Toplam ihbar"},
                    "label": {"show": True, "position": "top"},
                },
                {
                    "type": "bar",
                    "name": "Kritik / yüksek",
                    "encode": {"x": "Afet türü", "y": "Kritik / yüksek"},
                    "label": {"show": True, "position": "top"},
                },
            ],
        },
        height=300,
        key="disaster_type_distribution_chart",
        alt=type_chart_alt,
    )

severity_df = pd.DataFrame(summary["by_severity"]).rename(
    columns={
        "severity": "Aciliyet",
        "incident_count": "İhbar sayısı",
        "affected_people": "Etkilenen kişi",
    }
)
if summary["total_incidents"] > 0:
    severity_chart_alt = (
        f"Aciliyet seviyelerine göre ihbar dağılımı; {summary['critical_count']} kritik ve "
        f"{summary['high_count']} yüksek öncelikli kayıt bulunuyor"
    )
else:
    severity_chart_alt = "Seçili filtrelerde aciliyet seviyelerine göre kayıtlı ihbar bulunmuyor"

with col2.container(border=True, height="stretch"):
    st.subheader("Aciliyet seviyesi dağılımı", icon=":material/stacked_bar_chart:")
    st.caption("Öncelik sırasına göre ihbar sayıları ve kademelerdeki tahmini etkilenen kişi sayıları.")
    st.echarts_chart(
        {
            "tooltip": {"trigger": "axis"},
            "grid": {"left": "4%", "right": "4%", "bottom": "4%", "top": 24, "containLabel": True},
            "dataset": {"source": severity_df[["Aciliyet", "İhbar sayısı", "Etkilenen kişi"]]},
            "xAxis": {"type": "category"},
            "yAxis": {"type": "value", "minInterval": 1},
            "series": [
                {
                    "type": "bar",
                    "name": "İhbar sayısı",
                    "encode": {
                        "x": "Aciliyet",
                        "y": "İhbar sayısı",
                        "tooltip": ["İhbar sayısı", "Etkilenen kişi"],
                    },
                    "label": {"show": True, "position": "top"},
                }
            ],
        },
        height=300,
        key="severity_distribution_chart",
        alt=severity_chart_alt,
    )

with st.container(border=True):
    with st.container(horizontal=True, vertical_alignment="center"):
        st.subheader("Öncelikli ihbar listesi", icon=":material/fact_check:")
        st.badge("Sıralama: Aciliyet → Etkilenen kişi → Zaman", icon=":material/sort:", color="orange")

    if not priority_incidents:
        st.info(
            "Seçili filtrelere uyan ihbar kaydı bulunamadı. Filtreleri sıfırlayabilir veya "
            "İhbar sistemi ekranından yeni kayıt oluşturabilirsiniz.",
            title="Öncelikli listede gösterilecek kayıt yok",
            icon=":material/info:",
        )
    else:
        priority_df = pd.DataFrame(priority_incidents)
        priority_df.insert(0, "priority_rank", range(1, len(priority_df) + 1))
        display_cols = [
            "priority_rank",
            "id",
            "severity",
            "disaster_type",
            "title",
            "location",
            "affected_people",
            "status",
            "created_at",
        ]
        st.dataframe(
            priority_df[display_cols],
            alt="Aciliyet kademesi ve etkilenen kişi sayısına göre sıralanmış öncelikli afet ihbarları tablosu",
            hide_index=True,
            column_config={
                "priority_rank": st.column_config.NumberColumn("Öncelik", format="%d."),
                "id": st.column_config.NumberColumn("İhbar ID", format="#%d"),
                "severity": "Aciliyet",
                "disaster_type": "Afet türü",
                "title": st.column_config.TextColumn("Başlık", pinned=True),
                "location": "Konum",
                "affected_people": st.column_config.NumberColumn("Etkilenen kişi", format="%d"),
                "status": "Durum",
                "created_at": "Oluşturulma (UTC)",
            },
        )

with st.expander("Yapay zekâ sınıflandırma ve açıklanabilir risk analizi yol haritası (FAZ 05–06)", icon=":material/policy:"):
    st.caption(
        "Bu panel FAZ 04 kapsamında SQLite veritabanındaki ön aciliyet seviyesi ve etkilenen kişi "
        "verilerini kullanarak canlı öncelik sıralaması sunar. FAZ 05'te Scikit-learn tabanlı ihbar "
        "metni sınıflandırma modeli, FAZ 06'da ise her faktörün ağırlığını ve model sınırlamalarını "
        "gösteren açıklanabilir risk puanlaması bu ekrana entegre edilecektir."
    )
