"""İhbar sistemi ekranı – arayüz tasarımı ve SQLite veritabanı bağlantısı (FAZ 02 – FAZ 03 O2)."""

import pandas as pd
import streamlit as st

from src.db import (
    DEFAULT_DB_PATH,
    INCIDENT_SEVERITIES,
    INCIDENT_TYPES,
    check_db_connection,
    get_incidents_schema,
    list_incidents,
)

st.caption("Deprem, sel ve yangın kategorilerinde örnek afet ihbarı kayıt, şema ve takip alanı.")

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
        st.subheader("Yeni ihbar formu", icon=":material/edit:")
        st.caption(
            "Form arayüzü FAZ 02 kapsamında tamamlanmıştır. "
            "Kayıt ekleme ve kalıcılık akışı O3 oturumunda (FAZ 03) aktifleşecektir."
        )
        with st.form("incident_form_preview"):
            st.text_input(
                "İhbar başlığı",
                placeholder="Örn. Bornova merkezde yapısal hasar ihbarı",
                disabled=True,
            )
            st.segmented_control(
                "Afet türü",
                options=list(INCIDENT_TYPES),
                default=INCIDENT_TYPES[0],
                disabled=True,
            )
            st.text_input(
                "Konum / ilçe",
                placeholder="Örn. İzmir / Bornova",
                disabled=True,
            )
            num_col, sev_col = st.columns(2)
            with num_col:
                st.number_input(
                    "Etkilenen kişi tahmini",
                    min_value=0,
                    value=0,
                    step=1,
                    disabled=True,
                )
            with sev_col:
                st.selectbox(
                    "Ön aciliyet seviyesi",
                    options=list(INCIDENT_SEVERITIES),
                    index=1,
                    disabled=True,
                )
            st.text_area(
                "İhbar açıklaması",
                placeholder="Olay özeti, erişim durumu ve gözlemlenen riskler...",
                height=110,
                disabled=True,
            )
            st.form_submit_button(
                "İhbarı kaydet (O3'te aktifleşecek)",
                icon=":material/save:",
                width="stretch",
                disabled=True,
            )

    with list_col.container(border=True, height="stretch"):
        st.subheader("Kayıtlı ihbarlar (SQLite)", icon=":material/table_chart:")
        selected_filter = st.segmented_control(
            "Afet türüne göre filtrele",
            options=["Tümü", *INCIDENT_TYPES],
            default="Tümü",
            key="incident_list_filter",
        )
        filter_arg = None if selected_filter in (None, "Tümü") else selected_filter
        incidents = list_incidents(disaster_type=filter_arg)

        if not incidents:
            st.info(
                "SQLite `incidents` tablosu oluşturuldu ve sorgulamaya hazır. "
                "Henüz kayıtlı ihbar bulunmuyor; O3 oturumunda form üzerinden örnek ihbarlar eklenecektir.",
                title="Tablo hazır — kayıt bekleniyor",
                icon=":material/info:",
            )
        else:
            df = pd.DataFrame(incidents)
            st.dataframe(
                df,
                alt="SQLite veritabanındaki kayıtlı afet ihbarları tablosu",
                hide_index=True,
            )

with tab_schema:
    with st.container(border=True):
        st.subheader("`incidents` tablosu şeması", icon=":material/schema:")
        st.caption(f"Veritabanı dosya yolu: `{DEFAULT_DB_PATH}`")
        schema_rows = get_incidents_schema()
        st.dataframe(
            pd.DataFrame(schema_rows),
            alt="SQLite incidents tablosu sütun ve kısıtlama şeması",
            hide_index=True,
        )
