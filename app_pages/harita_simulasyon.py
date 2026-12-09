"""Harita ve afet simülasyonu sayfa iskeleti (FAZ 02 – FAZ 12)."""

import streamlit as st

st.caption("İhbar, ekip ve kaynak konumlarının harita görünümü ile afet senaryosu simülasyonları.")

st.info(
    "Folium harita entegrasyonu ile deprem, sel ve yangın simülasyon senaryoları "
    "FAZ 12 oturumunda bu ekrana entegre edilecektir.",
    title="Geliştirme aşaması: FAZ 12",
    icon=":material/map:",
)

map_col, scenario_col = st.columns([2, 1])

with map_col.container(border=True, height="stretch"):
    st.subheader("Operasyon haritası alanı", icon=":material/map:")
    st.badge("FAZ 12'de aktifleşecek", icon=":material/pending:", color="orange")
    st.caption(
        "Örnek ihbar noktaları, saha ekiplerinin konumları, stok depoları ve hesaplanan "
        "güvenli ulaşım rotaları bu harita katmanında görselleştirilecektir."
    )

with scenario_col.container(border=True, height="stretch"):
    st.subheader("Simülasyon senaryoları", icon=":material/play_arrow:")
    st.badge("3 örnek senaryo", icon=":material/info:", color="blue")
    st.caption("• Deprem senaryosu\n• Sel senaryosu\n• Yangın senaryosu")
