"""İhbar sistemi ekranı – ihbar ekleme, listeleme, detay, YZ sınıflandırma ve risk özeti (FAZ 03, 05, 06)."""

import pandas as pd
import streamlit as st

from src.db import (
    INCIDENT_SEVERITIES,
    INCIDENT_STATUSES,
    INCIDENT_TYPES,
    check_db_connection,
    create_incident,
    get_incident_by_id,
    get_incidents_schema,
    list_incidents,
    recalculate_all_risk_scores,
    update_incident_status,
)
from src.db import database as db_module
from src.models import (
    assess_incident_record,
    calculate_incident_risk,
    combine_incident_text,
    predict_incident_type,
)
from src.models.streamlit_cache import get_cached_classifier

st.caption(
    "Deprem, sel ve yangın kategorilerinde örnek afet ihbarı kayıt, detay inceleme, "
    "Scikit-learn afet türü sınıflandırması ve açıklanabilir risk puanı özeti alanı."
)

recalculate_all_risk_scores(only_missing=True)
db_connected, total_incidents = check_db_connection()
classifier_model = get_cached_classifier()
eval_summary = classifier_model.evaluation

with st.container(horizontal=True, vertical_alignment="center"):
    if db_connected:
        st.badge("SQLite bağlantısı aktif", icon=":material/database:", color="green")
    else:
        st.badge("SQLite bağlantısı başarısız", icon=":material/error:", color="red")
    st.badge("Tablo: incidents", icon=":material/table_chart:", color="blue")
    st.badge(f"Kayıt sayısı: {total_incidents}", icon=":material/summarize:", color="gray")
    st.badge(
        f"YZ sınıflandırıcı aktif (Doğruluk: %{eval_summary.accuracy * 100:.1f})",
        icon=":material/neurology:",
        color="green",
    )
    st.badge("Açıklanabilir risk puanı aktif (FAZ 06)", icon=":material/shield_with_heart:", color="orange")

tab_ops, tab_ai, tab_schema = st.tabs(
    [
        "İhbar formu ve liste",
        "YZ metin sınıflandırma (FAZ 05)",
        "Veritabanı şeması (SQLite)",
    ]
)

with tab_ops:
    form_col, list_col = st.columns([1, 1.35])

    with form_col.container(border=True, height="stretch"):
        st.subheader("Yeni ihbar ekle", icon=":material/edit:")
        st.caption("Güvenli örnek/simülasyon ihbarlarını SQLite veritabanına kaydedin; YZ tür tahmini ve risk puanını görün.")

        with st.form("incident_create_form", clear_on_submit=True):
            title = st.text_input(
                "İhbar başlığı",
                placeholder="Örn. Bornova merkezde yapısal hasar ihbarı",
                max_chars=160,
                key="incident_title",
            )
            disaster_type = st.segmented_control(
                "Afet türü",
                options=list(INCIDENT_TYPES),
                default=INCIDENT_TYPES[0],
                key="incident_disaster_type",
            )
            use_ai_type = st.checkbox(
                "Afet türünü ihbar metninden YZ modeliyle otomatik ata (FAZ 05)",
                value=False,
                key="incident_use_ai_type",
            )
            location = st.text_input(
                "Konum / ilçe",
                placeholder="Örn. İzmir / Bornova",
                max_chars=120,
                key="incident_location",
            )
            num_col, sev_col = st.columns(2)
            with num_col:
                affected_people = st.number_input(
                    "Etkilenen kişi tahmini",
                    min_value=0,
                    value=0,
                    step=1,
                    key="incident_affected_people",
                )
            with sev_col:
                severity = st.selectbox(
                    "Ön aciliyet seviyesi",
                    options=list(INCIDENT_SEVERITIES),
                    index=1,
                    key="incident_severity",
                )
            description = st.text_area(
                "İhbar açıklaması",
                placeholder="Olay özeti, erişim durumu ve gözlemlenen riskler...",
                height=110,
                max_chars=1000,
                key="incident_description",
            )
            submitted = st.form_submit_button(
                "İhbarı kaydet",
                icon=":material/save:",
                type="primary",
                width="stretch",
            )

        if submitted:
            try:
                manual_type = disaster_type or INCIDENT_TYPES[0]
                combined_input = combine_incident_text(title, description)
                ai_prediction = None
                if title.strip() and description.strip():
                    try:
                        ai_prediction = predict_incident_type(combined_input, model=classifier_model)
                    except ValueError:
                        ai_prediction = None

                final_type = (
                    ai_prediction.predicted_type
                    if (use_ai_type and ai_prediction is not None)
                    else manual_type
                )

                risk_preview = None
                if title.strip() and description.strip() and int(affected_people) >= 0:
                    risk_preview = calculate_incident_risk(
                        disaster_type=final_type,
                        severity=severity,
                        affected_people=int(affected_people),
                        title=title,
                        description=description,
                    )

                new_id = create_incident(
                    title=title,
                    disaster_type=final_type,
                    location=location,
                    affected_people=int(affected_people),
                    severity=severity,
                    description=description,
                    risk_score=risk_preview.risk_score if risk_preview is not None else None,
                )
                if ai_prediction is not None and risk_preview is not None:
                    st.success(
                        f"İhbar #{new_id} SQLite veritabanına kaydedildi. "
                        f"Kayıt türü: {final_type} • YZ tahmini: {ai_prediction.predicted_type} "
                        f"(%{ai_prediction.confidence * 100:.0f} güven) • "
                        f"Risk puanı: {risk_preview.risk_score:.1f}/100 ({risk_preview.priority_level}).",
                        icon=":material/check_circle:",
                    )
                    if not use_ai_type and ai_prediction.predicted_type != manual_type:
                        st.warning(
                            f"Seçilen afet türü ({manual_type}) ile YZ metin sınıflandırma tahmini "
                            f"({ai_prediction.predicted_type}, %{ai_prediction.confidence * 100:.0f} güven) "
                            "farklıdır. İhbar detayından kaydı gözden geçirebilirsiniz.",
                            title="YZ sınıflandırma uyum uyarısı",
                            icon=":material/neurology:",
                        )
                else:
                    st.success(
                        f"İhbar #{new_id} SQLite veritabanına kaydedildi.",
                        icon=":material/check_circle:",
                    )
            except ValueError as exc:
                st.error(str(exc), icon=":material/error:")

    with list_col.container(border=True, height="stretch"):
        st.subheader("Kayıtlı ihbarlar (SQLite)", icon=":material/table_chart:")

        filter_col1, filter_col2 = st.columns([1.4, 1])
        with filter_col1:
            selected_type = st.segmented_control(
                "Afet türüne göre filtrele",
                options=["Tümü", *INCIDENT_TYPES],
                default="Tümü",
                key="incident_list_filter",
            )
        with filter_col2:
            selected_severity = st.selectbox(
                "Aciliyet filtresi",
                options=["Tümü", *INCIDENT_SEVERITIES],
                index=0,
                key="incident_severity_filter",
            )

        type_arg = None if selected_type in (None, "Tümü") else selected_type
        severity_arg = None if selected_severity == "Tümü" else selected_severity
        incidents = list_incidents(disaster_type=type_arg, severity=severity_arg)

        if not incidents:
            st.info(
                "Seçili filtrelere uygun kayıtlı ihbar bulunamadı. "
                "Sol taraftaki formu kullanarak yeni bir örnek ihbar ekleyebilirsiniz.",
                title="Kayıt bulunamadı",
                icon=":material/info:",
            )
        else:
            df = pd.DataFrame(incidents)
            display_columns = [
                "id",
                "title",
                "disaster_type",
                "location",
                "affected_people",
                "severity",
                "risk_score",
                "status",
                "created_at",
            ]
            st.dataframe(
                df[display_columns],
                alt="SQLite veritabanındaki kayıtlı afet ihbarları ve hesaplanan risk puanları tablosu",
                hide_index=True,
                column_config={
                    "id": st.column_config.NumberColumn("ID", format="#%d"),
                    "title": "Başlık",
                    "disaster_type": "Afet türü",
                    "location": "Konum",
                    "affected_people": st.column_config.NumberColumn("Etkilenen kişi", format="%d"),
                    "severity": "Aciliyet",
                    "risk_score": st.column_config.NumberColumn("Risk puanı", format="%.1f / 100"),
                    "status": "Durum",
                    "created_at": "Oluşturulma (UTC)",
                },
            )

            st.subheader("İhbar detayı ve durum güncelleme", icon=":material/manage_search:")
            incident_labels = {
                row["id"]: f"#{row['id']} – {row['title']} ({row['disaster_type']})"
                for row in incidents
            }
            selected_id = st.selectbox(
                "Detayını incelemek için ihbar seçin",
                options=list(incident_labels.keys()),
                format_func=lambda item_id: incident_labels[item_id],
                key="selected_incident_id",
            )

            detail = get_incident_by_id(selected_id) if selected_id is not None else None
            if detail is not None:
                try:
                    detail_pred = predict_incident_type(
                        combine_incident_text(detail["title"], detail["description"]),
                        model=classifier_model,
                    )
                except ValueError:
                    detail_pred = None
                detail_risk = assess_incident_record(detail)
                is_match = detail_pred is not None and detail_pred.predicted_type == detail["disaster_type"]
                alignment_text = "Kayıt türüyle uyumlu" if is_match else "Tür incelemesi önerilir"
                risk_badge_color = (
                    "red"
                    if detail_risk.priority_code == "P1"
                    else "orange"
                    if detail_risk.priority_code == "P2"
                    else "blue"
                )

                with st.container(border=True):
                    with st.container(horizontal=True, vertical_alignment="center"):
                        st.badge(detail["disaster_type"], color="red")
                        st.badge(f"Aciliyet: {detail['severity']}", color="orange")
                        st.badge(f"Durum: {detail['status']}", color="blue")
                        st.badge(
                            f"Risk: {detail_risk.risk_score:.1f}/100 ({detail_risk.priority_level})",
                            icon=":material/analytics:",
                            color=risk_badge_color,
                        )
                        if detail_pred is not None:
                            st.badge(
                                f"YZ tahmini: {detail_pred.predicted_type} (%{detail_pred.confidence * 100:.0f}) • {alignment_text}",
                                icon=":material/neurology:",
                                color="green" if is_match else "orange",
                            )
                        else:
                            st.badge(
                                "YZ tahmini: Anlamlı metin yetersiz",
                                icon=":material/neurology:",
                                color="gray",
                            )
                    st.markdown(f"**{detail['title']}**")
                    st.caption(
                        f"Konum: {detail['location']} • "
                        f"Etkilenen kişi tahmini: {detail['affected_people']} • "
                        f"Kayıt: {detail['created_at']}"
                    )
                    st.markdown(detail["description"])
                    factor_parts = " • ".join(
                        f"{factor.factor_label}: +{factor.score:.1f}/{factor.max_score:.0f}"
                        for factor in detail_risk.factors
                    )
                    st.caption(f"Açıklanabilir risk kırılımı (FAZ 06): {factor_parts}")
                    if detail_pred is not None and detail_pred.top_terms:
                        st.caption(
                            f"YZ sınıflandırmasında öne çıkan terimler: `{', '.join(detail_pred.top_terms)}`"
                        )

                    status_col, btn_col = st.columns([2, 1], vertical_alignment="bottom")
                    with status_col:
                        new_status = st.selectbox(
                            "İhbar durumu",
                            options=list(INCIDENT_STATUSES),
                            index=list(INCIDENT_STATUSES).index(detail["status"]),
                            key=f"status_select_{detail['id']}",
                        )
                    with btn_col:
                        if st.button(
                            "Durumu güncelle",
                            key=f"update_status_{detail['id']}",
                            icon=":material/sync:",
                            width="stretch",
                        ):
                            if update_incident_status(detail["id"], new_status):
                                st.rerun()

with tab_ai:
    ai_input_col, ai_result_col = st.columns([1.05, 1.25])

    default_sample_text = (
        "Şiddetli sarsıntı sonrası beş katlı binanın taşıyıcı kolonlarında çatlak oluştu, "
        "enkaz riski nedeniyle arama kurtarma ekibi yönlendirilmeli."
    )

    with ai_input_col.container(border=True, height="stretch"):
        st.subheader("Canlı ihbar metni sınıflandırma testi", icon=":material/neurology:")
        st.caption(
            "Serbest bir ihbar metni girerek TF-IDF + LogisticRegression modelinin ön işleme çıktısını "
            "ve afet türü olasılık dağılımını test edin."
        )
        with st.form("ai_text_classifier_form"):
            sample_text = st.text_area(
                "Sınıflandırılacak örnek ihbar metni",
                value=default_sample_text,
                height=140,
                max_chars=1000,
                key="ai_classify_text_input",
            )
            classify_submitted = st.form_submit_button(
                "Metni sınıflandır",
                icon=":material/psychology:",
                type="primary",
                width="stretch",
            )

        st.caption(
            f"Model eğitim özeti: {eval_summary.total_samples} güvenli simülasyon metni "
            f"({eval_summary.train_size} eğitim / {eval_summary.test_size} test) • "
            f"Test doğruluğu: %{eval_summary.accuracy * 100:.1f} • "
            f"Makro F1: %{eval_summary.macro_f1 * 100:.1f}"
        )

    with ai_result_col.container(border=True, height="stretch"):
        st.subheader("Sınıflandırma çıktısı ve sınıf olasılıkları", icon=":material/analytics:")
        active_text = sample_text if classify_submitted else st.session_state.get(
            "ai_classify_text_input", default_sample_text
        )
        try:
            live_pred = predict_incident_type(active_text, model=classifier_model)
            with st.container(horizontal=True, vertical_alignment="center"):
                st.badge(
                    f"Tahmin edilen tür: {live_pred.predicted_type}",
                    icon=":material/check_circle:",
                    color="green",
                )
                st.badge(
                    f"Model güveni: %{live_pred.confidence * 100:.1f}",
                    icon=":material/percent:",
                    color="blue",
                )

            if live_pred.top_terms:
                st.markdown(f"**Etkili anahtar terimler:** `{', '.join(live_pred.top_terms)}`")
            st.caption(f"Ön işlenmiş metin: `{live_pred.preprocessed_text}`")

            prob_df = pd.DataFrame(
                [
                    {"Afet türü": dtype, "Olasılık (%)": round(prob * 100, 1)}
                    for dtype, prob in live_pred.probabilities.items()
                ]
            )
            st.echarts_chart(
                {
                    "tooltip": {"trigger": "axis"},
                    "grid": {"left": "4%", "right": "6%", "bottom": "4%", "top": 20, "containLabel": True},
                    "dataset": {"source": prob_df},
                    "xAxis": {"type": "value", "max": 100},
                    "yAxis": {"type": "category"},
                    "series": [
                        {
                            "type": "bar",
                            "name": "Olasılık (%)",
                            "encode": {"x": "Olasılık (%)", "y": "Afet türü"},
                            "label": {"show": True, "position": "right"},
                        }
                    ],
                },
                height=210,
                key="ai_live_probabilities_chart",
                alt=(
                    f"İhbar metni için sınıf olasılık dağılımı; en yüksek olasılık "
                    f"%{live_pred.confidence * 100:.1f} ile {live_pred.predicted_type} sınıfında"
                ),
            )
        except ValueError as exc:
            st.error(str(exc), icon=":material/error:")

with tab_schema:
    with st.container(border=True):
        st.subheader("`incidents` tablosu şeması", icon=":material/schema:")
        st.caption(f"Veritabanı dosya yolu: `{db_module.DEFAULT_DB_PATH}`")
        schema_rows = get_incidents_schema()
        st.dataframe(
            pd.DataFrame(schema_rows),
            alt="SQLite incidents tablosu sütun ve kısıtlama şeması",
            hide_index=True,
        )
