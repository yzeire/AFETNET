"""Yönetim paneli ekranı – canlı KPI metrikleri, dağılım grafikleri, YZ sınıflandırma ve öncelikli ihbar listesi (FAZ 04–05)."""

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
from src.models import classify_incidents_batch
from src.models.streamlit_cache import get_cached_classifier

st.caption(
    "SQLite veritabanındaki afet ihbarlarının canlı KPI özeti, tür/aciliyet dağılımları, "
    "Scikit-learn afet türü sınıflandırma uyumu ve öncelikli müdahale listesi."
)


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
classifier_model = get_cached_classifier()
eval_metrics = classifier_model.evaluation
classified_priority = (
    classify_incidents_batch(priority_incidents, model=classifier_model)
    if priority_incidents
    else []
)
matched_type_count = sum(1 for row in classified_priority if row["is_type_match"])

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
    st.badge(
        f"YZ model doğruluk: %{eval_metrics.accuracy * 100:.1f} • F1: %{eval_metrics.macro_f1 * 100:.1f}",
        icon=":material/neurology:",
        color="green",
    )
    if classified_priority:
        st.badge(
            f"YZ tür uyumu: {matched_type_count}/{len(classified_priority)}",
            icon=":material/fact_check:",
            color="green" if matched_type_count == len(classified_priority) else "orange",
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
        st.badge("FAZ 05 YZ tür sınıflandırması entegre", icon=":material/neurology:", color="green")

    if not classified_priority:
        st.info(
            "Seçili filtrelere uyan ihbar kaydı bulunamadı. Filtreleri sıfırlayabilir veya "
            "İhbar sistemi ekranından yeni kayıt oluşturabilirsiniz.",
            title="Öncelikli listede gösterilecek kayıt yok",
            icon=":material/info:",
        )
    else:
        priority_df = pd.DataFrame(classified_priority)
        priority_df.insert(0, "priority_rank", range(1, len(priority_df) + 1))
        priority_df["prediction_confidence_pct"] = (priority_df["prediction_confidence"] * 100).round(1)
        priority_df["type_alignment"] = priority_df["is_type_match"].map(
            lambda matched: "Uyumlu" if matched else "İnceleme önerilir"
        )
        display_cols = [
            "priority_rank",
            "id",
            "severity",
            "disaster_type",
            "predicted_disaster_type",
            "prediction_confidence_pct",
            "type_alignment",
            "title",
            "location",
            "affected_people",
            "status",
            "created_at",
        ]
        st.dataframe(
            priority_df[display_cols],
            alt=(
                "Aciliyet kademesi ve etkilenen kişi sayısına göre sıralanmış, "
                "yapay zekâ afet türü tahmini ve güven yüzdesi içeren öncelikli ihbar tablosu"
            ),
            hide_index=True,
            column_config={
                "priority_rank": st.column_config.NumberColumn("Öncelik", format="%d."),
                "id": st.column_config.NumberColumn("İhbar ID", format="#%d"),
                "severity": "Aciliyet",
                "disaster_type": "Kayıtlı tür",
                "predicted_disaster_type": "YZ tahmini",
                "prediction_confidence_pct": st.column_config.NumberColumn("YZ güven (%)", format="%.1f%%"),
                "type_alignment": "Tür uyumu",
                "title": st.column_config.TextColumn("Başlık", pinned=True),
                "location": "Konum",
                "affected_people": st.column_config.NumberColumn("Etkilenen kişi", format="%d"),
                "status": "Durum",
                "created_at": "Oluşturulma (UTC)",
            },
        )

if st.toggle(
    "YZ sınıflandırma model performansını ve sınıf metriklerini göster (FAZ 05)",
    value=False,
    key="show_ai_classifier_panel",
):
    with st.container(border=True):
        st.subheader(
            "İhbar sınıflandırma yapay zekâsı değerlendirme özeti (FAZ 05)",
            icon=":material/neurology:",
        )
        st.caption(
            "TF-IDF (kelime + karakter n-gram) ve LogisticRegression pipeline'ının "
            "`data/sample_incident_texts.csv` güvenli simülasyon veri seti üzerindeki katmanlı test sonuçları."
        )
        with st.grid(4):
            st.metric(
                "Test doğruluğu (Accuracy)",
                f"%{eval_metrics.accuracy * 100:.1f}",
                border=True,
                height="stretch",
            )
            st.metric(
                "Makro F1 skoru",
                f"%{eval_metrics.macro_f1 * 100:.1f}",
                border=True,
                height="stretch",
            )
            st.metric(
                "Ağırlıklı F1 skoru",
                f"%{eval_metrics.weighted_f1 * 100:.1f}",
                border=True,
                height="stretch",
            )
            st.metric(
                "Eğitim / test örneği",
                f"{eval_metrics.train_size} / {eval_metrics.test_size}",
                border=True,
                height="stretch",
            )

        metrics_col, cm_col = st.columns(2)
        with metrics_col:
            st.markdown("**Sınıf bazlı Precision / Recall / F1 metrikleri**")
            class_metrics_df = pd.DataFrame(eval_metrics.per_class_metrics)
            class_metrics_df["precision"] = (class_metrics_df["precision"] * 100).round(1)
            class_metrics_df["recall"] = (class_metrics_df["recall"] * 100).round(1)
            class_metrics_df["f1_score"] = (class_metrics_df["f1_score"] * 100).round(1)
            st.dataframe(
                class_metrics_df,
                alt="Deprem, Sel ve Yangın sınıfları için precision, recall, F1 yüzdesi ve test destek sayısı tablosu",
                hide_index=True,
                column_config={
                    "disaster_type": "Afet türü",
                    "precision": st.column_config.NumberColumn("Kesinlik (%)", format="%.1f%%"),
                    "recall": st.column_config.NumberColumn("Duyarlılık (%)", format="%.1f%%"),
                    "f1_score": st.column_config.NumberColumn("F1 skoru (%)", format="%.1f%%"),
                    "support": st.column_config.NumberColumn("Test örneği", format="%d"),
                },
            )
        with cm_col:
            st.markdown("**Karışıklık matrisi (Gerçek × Tahmin)**")
            cm_rows = []
            for label, row_counts in zip(eval_metrics.labels, eval_metrics.confusion_matrix):
                entry = {"Gerçek tür": label}
                for pred_label, count_val in zip(eval_metrics.labels, row_counts):
                    entry[f"Tahmin: {pred_label}"] = count_val
                cm_rows.append(entry)
            st.dataframe(
                pd.DataFrame(cm_rows),
                alt="Test veri setindeki gerçek afet türleri ile modelin tahmin ettiği afet türlerini karşılaştıran karışıklık matrisi",
                hide_index=True,
            )

with st.expander("Açıklanabilir risk analizi yol haritası (FAZ 06 – onay bekliyor)", icon=":material/policy:"):
    st.caption(
        "FAZ 05 kapsamında Scikit-learn tabanlı ihbar metni sınıflandırma modeli aktif hale getirilmiştir. "
        "Bir sonraki aşama olan FAZ 06'da (kullanıcı onayı sonrası) her faktörün ağırlığını ve model "
        "sınırlamalarını şeffaf biçimde gösteren açıklanabilir risk puanlaması eklenecektir."
    )
