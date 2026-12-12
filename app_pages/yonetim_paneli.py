"""Yönetim paneli ekranı – tam arayüz tasarımı (FAZ 02 tamamlandı; veriler FAZ 04–06)."""

import streamlit as st

from src.db import INCIDENT_SEVERITIES, INCIDENT_TYPES, check_db_connection

st.caption("İhbar dağılım istatistikleri, metin sınıflandırma ve açıklanabilir risk analizi özeti.")

_, total_incidents = check_db_connection()

with st.container(border=True):
    with st.container(horizontal=True, vertical_alignment="bottom"):
        st.multiselect(
            "Afet türü filtresi",
            options=list(INCIDENT_TYPES),
            default=list(INCIDENT_TYPES),
            disabled=True,
        )
        st.multiselect(
            "Öncelik seviyesi",
            options=list(INCIDENT_SEVERITIES),
            default=list(INCIDENT_SEVERITIES),
            disabled=True,
        )
        st.selectbox(
            "Zaman aralığı",
            options=["Son 24 saat", "Son 7 gün", "Tüm kayıtlar"],
            index=2,
            disabled=True,
        )
        st.button(
            "Filtreleri uygula (FAZ 04)",
            icon=":material/filter_list:",
            disabled=True,
        )

with st.grid(4):
    st.metric("Toplam ihbar", f"{total_incidents}", border=True, height="stretch")
    st.metric("Yüksek / kritik risk", "—", border=True, height="stretch")
    st.metric("Ortalama risk puanı", "—", border=True, height="stretch")
    st.metric("Sınıflandırılan kayıt", "—", border=True, height="stretch")

col1, col2 = st.columns(2)

with col1.container(border=True, height="stretch"):
    st.subheader("Afet türü dağılım grafiği", icon=":material/bar_chart:")
    st.badge("FAZ 04–05'te aktifleşecek", icon=":material/pending:", color="blue")
    st.caption(
        "Scikit-learn tabanlı ihbar sınıflandırma modelinin sonuçları ve afet türlerine göre "
        "kayıt dağılım grafikleri bu alanda sunulacaktır."
    )

with col2.container(border=True, height="stretch"):
    st.subheader("Açıklanabilir risk ve öncelik listesi", icon=":material/fact_check:")
    st.badge("FAZ 04–06'da aktifleşecek", icon=":material/pending:", color="blue")
    st.caption(
        "Her ihbar için hesaplanan risk puanı, puanı oluşturan etkenlerin ağırlıkları "
        "ve öncelik sıralaması bu tabloda şeffaf biçimde listelenecektir."
    )

with st.expander("Model şeffaflığı ve sınırlamalar", icon=":material/policy:"):
    st.caption(
        "FAZ 06 kapsamında risk puanlama modelinin kullandığı özellikler, varsayımlar "
        "ve karar vericilerin dikkat etmesi gereken model sınırlamaları burada raporlanacaktır."
    )
