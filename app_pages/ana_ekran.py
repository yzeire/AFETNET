"""AFETNET ana ekranı – sistem özeti, kapsam sınırı ve modül kartları."""

import streamlit as st

from src.config import (
    APP_SUBTITLE,
    DISASTER_TYPES,
    SAFETY_NOTICE_TEXT,
    SAFETY_NOTICE_TITLE,
    SYSTEM_MODULES,
)

st.caption(APP_SUBTITLE)

st.info(
    SAFETY_NOTICE_TEXT,
    title=SAFETY_NOTICE_TITLE,
    icon=":material/shield:",
)

with st.grid(4):
    st.metric("Afet kategorisi", "3 tür", border=True, height="stretch")
    st.metric("Karar destek ajanı", "6 ajan", border=True, height="stretch")
    st.metric("Veri kaynağı", "Simülasyon", border=True, height="stretch")
    st.metric("Karar mekanizması", "İnsan onaylı", border=True, height="stretch")

st.subheader("Kapsamdaki afet senaryoları", icon=":material/crisis_alert:")
disaster_cols = st.columns(3)
for col, (name, icon, description) in zip(disaster_cols, DISASTER_TYPES):
    with col.container(border=True, height="stretch"):
        st.markdown(f"**{icon} {name}**")
        st.caption(description)

st.subheader("Sistem modülleri", icon=":material/dashboard:")
for row_start in range(0, len(SYSTEM_MODULES), 2):
    row_modules = SYSTEM_MODULES[row_start : row_start + 2]
    cols = st.columns(2)
    for col, module in zip(cols, row_modules):
        with col.container(border=True, height="stretch"):
            with st.container(horizontal=True, vertical_alignment="center"):
                st.badge(module.phase, color="gray")
                st.badge(
                    module.status_label,
                    icon=":material/info:",
                    color=module.status_color,
                )
            st.markdown(f"**{module.icon} {module.title}**")
            st.caption(module.summary)
            st.space("stretch")
            if st.button(
                f"{module.title} ekranını aç",
                key=f"open_{module.page_path}",
                width="stretch",
            ):
                st.switch_page(module.page_path)
