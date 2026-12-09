"""İhbar sistemi sayfa iskeleti (FAZ 02 – FAZ 03)."""

import streamlit as st

st.caption("Deprem, sel ve yangın kategorilerinde örnek afet ihbarı kayıt ve takip alanı.")

st.info(
    "Bu sayfa iskeleti FAZ 02 başlangıcında hazırlanmıştır. "
    "SQLite veritabanı bağlantısı, ihbar ekleme formu ve kalıcılık testleri O2–O3 oturumlarında (FAZ 03) tamamlanacaktır.",
    title="Geliştirme aşaması: FAZ 02–03",
    icon=":material/info:",
)

form_col, list_col = st.columns(2)

with form_col.container(border=True, height="stretch"):
    st.subheader("Yeni ihbar formu alanı", icon=":material/edit:")
    st.badge("FAZ 03'te aktifleşecek", icon=":material/pending:", color="orange")
    st.caption(
        "Afet türü seçimi (deprem, sel, yangın), konum bilgisi, etkilenen kişi tahmini "
        "ve serbest metin ihbar açıklaması bu form üzerinden SQLite veritabanına kaydedilecektir."
    )

with list_col.container(border=True, height="stretch"):
    st.subheader("Kayıtlı ihbar listesi ve detay alanı", icon=":material/table_chart:")
    st.badge("FAZ 03'te aktifleşecek", icon=":material/pending:", color="orange")
    st.caption(
        "Kaydedilen örnek ihbarların filtrelenmesi, öncelik durumlarının görüntülenmesi "
        "ve seçilen kaydın tüm detaylarının incelenmesi burada yer alacaktır."
    )
