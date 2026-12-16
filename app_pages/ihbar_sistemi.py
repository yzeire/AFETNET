"""İhbar sistemi ekranı – ihbar ekleme, listeleme, detay ve SQLite kalıcılığı (FAZ 03)."""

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
    update_incident_status,
)
from src.db import database as db_module

st.caption("Deprem, sel ve yangın kategorilerinde örnek afet ihbarı kayıt, detay inceleme ve takip alanı.")

db_connected, total_incidents = check_db_connection()

with st.container(horizontal=True, vertical_alignment="center"):
    if db_connected:
        st.badge("SQLite bağlantısı aktif", icon=":material/database:", color="green")
    else:
        st.badge("SQLite bağlantısı başarısız", icon=":material/error:", color="red")
    st.badge("Tablo: incidents", icon=":material/table_chart:", color="blue")
    st.badge(f"Kayıt sayısı: {total_incidents}", icon=":material/summarize:", color="gray")

tab_ops, tab_schema = st.tabs(["İhbar formu ve liste", "Veritabanı şeması (SQLite)"])

with tab_ops:
    form_col, list_col = st.columns([1, 1.35])

    with form_col.container(border=True, height="stretch"):
        st.subheader("Yeni ihbar ekle", icon=":material/edit:")
        st.caption("Güvenli örnek/simülasyon ihbarlarını SQLite veritabanına kaydedin.")

        with st.form("incident_create_form", clear_on_submit=True):
            title = st.text_input(
                "İhbar başlığı",
                placeholder="Örn. Bornova merkezde yapısal hasar ihbarı",
                key="incident_title",
            )
            disaster_type = st.segmented_control(
                "Afet türü",
                options=list(INCIDENT_TYPES),
                default=INCIDENT_TYPES[0],
                key="incident_disaster_type",
            )
            location = st.text_input(
                "Konum / ilçe",
                placeholder="Örn. İzmir / Bornova",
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
                new_id = create_incident(
                    title=title,
                    disaster_type=disaster_type or INCIDENT_TYPES[0],
                    location=location,
                    affected_people=int(affected_people),
                    severity=severity,
                    description=description,
                )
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
                "status",
                "created_at",
            ]
            st.dataframe(
                df[display_columns],
                alt="SQLite veritabanındaki kayıtlı afet ihbarları tablosu",
                hide_index=True,
                column_config={
                    "id": st.column_config.NumberColumn("ID", format="#%d"),
                    "title": "Başlık",
                    "disaster_type": "Afet türü",
                    "location": "Konum",
                    "affected_people": st.column_config.NumberColumn("Etkilenen kişi", format="%d"),
                    "severity": "Aciliyet",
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
                with st.container(border=True):
                    with st.container(horizontal=True, vertical_alignment="center"):
                        st.badge(detail["disaster_type"], color="red")
                        st.badge(f"Aciliyet: {detail['severity']}", color="orange")
                        st.badge(f"Durum: {detail['status']}", color="blue")
                    st.markdown(f"**{detail['title']}**")
                    st.caption(
                        f"Konum: {detail['location']} • "
                        f"Etkilenen kişi tahmini: {detail['affected_people']} • "
                        f"Kayıt: {detail['created_at']}"
                    )
                    st.write(detail["description"])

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
