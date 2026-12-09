"""Uzman ajanlar ve çoklu ajan koordinasyonu sayfa iskeleti (FAZ 02 – FAZ 07/11)."""

import streamlit as st

st.caption("Uzman karar destek ajanlarının önerileri ve yetkili insan onayına sunulan operasyon planı.")

st.warning(
    "Ajanların ürettiği hiçbir ekip, kaynak veya rota planı otomatik olarak saha kararına dönüşmez. "
    "FAZ 11 kapsamında tüm planlar yetkili insan onayı olmadan 'uygulandı' durumuna geçmeyecektir.",
    title="İnsan onayı zorunluluğu",
    icon=":material/verified_user:",
)

agent_specs = [
    ("Ekip koordinasyon ajanı", "FAZ 07", ":material/groups:", "İhbar gereksinimine uygun saha ekibini gerekçesiyle önerir."),
    ("Kaynak yönetim ajanı", "FAZ 08", ":material/inventory_2:", "Su, gıda, ilaç ve battaniye stoklarını karşılaştırıp eksikleri raporlar."),
    ("Rota hesaplama ajanı", "FAZ 09", ":material/route:", "Dijkstra algoritmasıyla kapalı yolları dışlayarak alternatif rota hesaplar."),
    ("Tahmin ve denetim ajanları", "FAZ 10", ":material/query_stats:", "İhtiyaç eğilimini tahmin eder ve diğer ajan çıktılarındaki çelişkileri denetler."),
]

for row_start in range(0, len(agent_specs), 2):
    cols = st.columns(2)
    for col, (name, phase, icon, desc) in zip(cols, agent_specs[row_start : row_start + 2]):
        with col.container(border=True, height="stretch"):
            st.badge(phase, icon=":material/pending:", color="orange")
            st.markdown(f"**{icon} {name}**")
            st.caption(desc)
