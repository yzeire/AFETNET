"""Yönetim paneli sayfa iskeleti (FAZ 02 – FAZ 04/05/06)."""

import streamlit as st

st.caption("İhbar dağılım istatistikleri, metin sınıflandırma ve açıklanabilir risk analizi özeti.")

st.info(
    "Yönetim paneli metrikleri, afet türü dağılım grafikleri ve açıklanabilir risk puanlaması "
    "FAZ 04–06 oturumlarında SQLite veritabanına bağlanacaktır.",
    title="Geliştirme aşaması: FAZ 04–06",
    icon=":material/analytics:",
)

col1, col2 = st.columns(2)

with col1.container(border=True, height="stretch"):
    st.subheader("Afet türü dağılım grafiği alanı", icon=":material/bar_chart:")
    st.badge("FAZ 04–05", icon=":material/pending:", color="blue")
    st.caption(
        "Scikit-learn tabanlı ihbar sınıflandırma modelinin sonuçları ve afet türlerine göre "
        "kayıt dağılım grafikleri bu kartta sunulacaktır."
    )

with col2.container(border=True, height="stretch"):
    st.subheader("Açıklanabilir risk ve öncelik listesi", icon=":material/fact_check:")
    st.badge("FAZ 04–06", icon=":material/pending:", color="blue")
    st.caption(
        "Her ihbar için hesaplanan risk puanı, puanı oluşturan etkenlerin açıklaması "
        "ve model sınırlamaları bu bölümde şeffaf biçimde listelenecektir."
    )
