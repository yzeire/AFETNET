"""Uzman ajanlar ve çoklu ajan koordinasyonu ekranı – tam arayüz tasarımı (FAZ 02)."""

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
            st.badge(phase, icon=":material/pending:", color="blue")
            st.markdown(f"**{icon} {name}**")
            st.caption(desc)

st.subheader("LangGraph koordinasyon ve insan onay akışı", icon=":material/approval:")
with st.container(border=True):
    step_cols = st.columns(3)
    approval_steps = [
        ("1. Taslak plan üretimi", "Uzman ajanların çıktıları ortak operasyon taslağında birleştirilir."),
        ("2. Tutarlılık denetimi", "Denetim ajanı ekip, kaynak ve rota çelişkilerini kontrol eder."),
        ("3. Yetkili insan onayı", "Karar verici planı onaylamadan hiçbir aksiyon uygulanmaz."),
    ]
    for col, (step_name, step_detail) in zip(step_cols, approval_steps):
        with col.container(border=True, height="stretch"):
            st.markdown(f"**{step_name}**")
            st.caption(step_detail)

    st.space("small")
    with st.container(horizontal=True):
        st.button(
            "Operasyon planı oluştur (FAZ 11)",
            icon=":material/play_arrow:",
            type="primary",
            disabled=True,
        )
        st.button(
            "Planı onayla",
            icon=":material/check_circle:",
            disabled=True,
        )
        st.button(
            "Revizyon iste",
            icon=":material/edit_note:",
            disabled=True,
        )
