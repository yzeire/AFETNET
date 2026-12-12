"""Harita ve afet simülasyonu ekranı – tam arayüz tasarımı (FAZ 02)."""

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
    st.pills(
        "Harita katmanları",
        options=["İhbar noktaları", "Saha ekipleri", "Stok depoları", "Güvenli rotalar"],
        selection_mode="multi",
        default=["İhbar noktaları", "Güvenli rotalar"],
        disabled=True,
    )
    st.caption(
        "Örnek ihbar noktaları, saha ekiplerinin konumları, stok depoları ve hesaplanan "
        "güvenli ulaşım rotaları FAZ 12 kapsamında bu harita katmanında görselleştirilecektir."
    )

with scenario_col.container(border=True, height="stretch"):
    st.subheader("Simülasyon senaryoları", icon=":material/play_arrow:")
    st.segmented_control(
        "Senaryo seçimi",
        options=["Deprem", "Sel", "Yangın"],
        default="Deprem",
        disabled=True,
    )
    st.slider(
        "Simülasyon şiddeti",
        min_value=1,
        max_value=5,
        value=3,
        disabled=True,
    )
    st.space("stretch")
    st.button(
        "Simülasyonu başlat (FAZ 12)",
        icon=":material/play_arrow:",
        type="primary",
        width="stretch",
        disabled=True,
    )
