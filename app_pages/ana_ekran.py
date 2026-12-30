"""AFETNET ana ekranı – komuta merkezi görünümü, kapsam sınırı, iş akışı ve modül kartları."""

from __future__ import annotations

import base64
from html import escape
from pathlib import Path

import streamlit as st

from src.auth import is_admin_authenticated
from src.config import (
    APP_SUBTITLE,
    DISASTER_TYPES,
    SAFETY_NOTICE_TEXT,
    SAFETY_NOTICE_TITLE,
    SYSTEM_MODULES,
)
from src.db import check_db_connection

ASSETS_DIR = Path(__file__).resolve().parents[1] / "assets"

_SCENARIO_ASSETS: dict[str, tuple[str, str]] = {
    "Deprem": (
        "scenario_deprem.jpg",
        '<svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="#EF4444" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><polyline points="2 12 6 12 9 4 13 20 16 10 19 14 22 14"/></svg>',
    ),
    "Sel": (
        "scenario_sel.jpg",
        '<svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="#60A5FA" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round"><path d="M2 10c2 0 2-2 4-2s2 2 4 2 2-2 4-2 2 2 4 2 2-2 4-2"/><path d="M2 15c2 0 2-2 4-2s2 2 4 2 2-2 4-2 2 2 4 2 2-2 4-2"/><path d="M2 20c2 0 2-2 4-2s2 2 4 2 2-2 4-2 2 2 4 2 2-2 4-2"/></svg>',
    ),
    "Yangın": (
        "scenario_yangin.jpg",
        '<svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="#F97316" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round"><path d="M12 2c.5 3.5-2 5.5-2 8.5a4 4 0 0 0 8 0c0-3-2-5.5-3.5-7.5-.5 2-2 3-2.5 3.5.5-1.5.5-3 0-4.5Z"/><path d="M8.5 14.5A3.5 3.5 0 0 0 12 18a3.5 3.5 0 0 0 3.5-3.5"/></svg>',
    ),
}


@st.cache_data(show_spinner=False)
def _load_image_data_uri(filename: str) -> str:
    """Yerel görseli data URI biçiminde önbellekleyerek döndürür."""
    path = ASSETS_DIR / filename
    if not path.exists():
        return ""
    encoded = base64.b64encode(path.read_bytes()).decode("ascii")
    return f"data:image/jpeg;base64,{encoded}"


# Komuta merkezi özel stilleri (kullanıcı tasarım talebi doğrultusunda kapsamlı .st-key-* hedeflemeleri)
st.html(
    """
    <style>
      .st-key-home_sr_title {
        position: absolute !important;
        width: 1px !important;
        height: 1px !important;
        padding: 0 !important;
        margin: -1px !important;
        overflow: hidden !important;
        clip: rect(0, 0, 0, 0) !important;
        white-space: nowrap !important;
        border: 0 !important;
      }

      .afetnet-hero {
        position: relative;
        border-radius: 16px;
        overflow: hidden;
        border: 1px solid rgba(148, 163, 184, 0.16);
        background-color: #0B0F17;
        background-size: cover;
        background-position: right center;
        padding: 2rem 2.25rem 1.75rem 2.25rem;
        margin-bottom: 1rem;
        box-shadow: 0 14px 36px rgba(0, 0, 0, 0.42);
      }
      .afetnet-hero::before {
        content: "";
        position: absolute;
        inset: 0;
        background: linear-gradient(
          96deg,
          rgba(11, 15, 23, 0.97) 0%,
          rgba(11, 15, 23, 0.90) 46%,
          rgba(11, 15, 23, 0.42) 76%,
          rgba(11, 15, 23, 0.22) 100%
        );
        z-index: 0;
      }
      .afetnet-hero-content {
        position: relative;
        z-index: 1;
        max-width: 720px;
      }
      .afetnet-eyebrow {
        font-size: 0.78rem;
        font-weight: 600;
        letter-spacing: 0.14em;
        text-transform: uppercase;
        color: #94A3B8;
        margin-bottom: 0.35rem;
      }
      .afetnet-brand-row {
        display: flex;
        align-items: center;
        gap: 0.85rem;
        flex-wrap: wrap;
        margin-bottom: 0.4rem;
      }
      .afetnet-brand-title {
        font-size: 2.85rem;
        font-weight: 800;
        letter-spacing: 0.04em;
        line-height: 1.05;
        color: #F8FAFC;
        margin: 0;
      }
      .afetnet-brand-title span {
        color: #EF4444;
      }
      .afetnet-subtitle {
        font-size: 1.02rem;
        color: #CBD5E1;
        margin: 0 0 1.25rem 0;
      }
      .afetnet-safety-box {
        display: flex;
        align-items: flex-start;
        gap: 0.8rem;
        background: rgba(127, 29, 29, 0.26);
        border: 1px solid rgba(239, 68, 68, 0.58);
        border-radius: 12px;
        padding: 0.9rem 1.1rem;
        backdrop-filter: blur(6px);
      }
      .afetnet-safety-icon {
        flex-shrink: 0;
        width: 24px;
        height: 24px;
        border-radius: 999px;
        background: #EF4444;
        color: #FFFFFF;
        display: flex;
        align-items: center;
        justify-content: center;
        font-weight: 800;
        font-size: 0.85rem;
        margin-top: 2px;
      }
      .afetnet-safety-title {
        font-size: 0.95rem;
        font-weight: 700;
        color: #F8FAFC;
        margin: 0 0 0.2rem 0;
      }
      .afetnet-safety-text {
        font-size: 0.84rem;
        line-height: 1.48;
        color: #E2E8F0;
        margin: 0;
      }

      .st-key-kpi_human_approval [data-testid="stMetric"] {
        border: 1.5px solid rgba(239, 68, 68, 0.82) !important;
        background: linear-gradient(135deg, rgba(127, 29, 29, 0.34), rgba(19, 26, 38, 0.96)) !important;
        box-shadow: 0 0 22px rgba(239, 68, 68, 0.18);
      }
      .st-key-kpi_human_approval [data-testid="stMetricValue"] {
        color: #F87171 !important;
      }

      .afetnet-scenario-card {
        position: relative;
        border-radius: 12px;
        overflow: hidden;
        border: 1px solid #253045;
        background-color: #131A26;
        background-size: cover;
        background-position: left center;
        min-height: 112px;
        display: flex;
        align-items: center;
        justify-content: flex-end;
        padding: 1rem 1.1rem;
        margin-bottom: 0.5rem;
      }
      .afetnet-scenario-card::before {
        content: "";
        position: absolute;
        inset: 0;
        background: linear-gradient(
          90deg,
          rgba(11, 15, 23, 0.14) 0%,
          rgba(15, 23, 36, 0.78) 44%,
          rgba(15, 23, 36, 0.96) 72%,
          rgba(15, 23, 36, 0.99) 100%
        );
        z-index: 0;
      }
      .afetnet-scenario-body {
        position: relative;
        z-index: 1;
        width: 62%;
      }
      .afetnet-scenario-head {
        display: flex;
        align-items: center;
        gap: 0.45rem;
        margin-bottom: 0.3rem;
      }
      .afetnet-scenario-name {
        font-size: 1.05rem;
        font-weight: 700;
        color: #F8FAFC;
      }
      .afetnet-scenario-desc {
        font-size: 0.82rem;
        line-height: 1.42;
        color: #CBD5E1;
        margin: 0;
      }

      .st-key-module_cards_section button {
        border: 1px solid rgba(239, 68, 68, 0.65) !important;
        background: rgba(127, 29, 29, 0.16) !important;
        color: #F8FAFC !important;
        font-weight: 600 !important;
        transition: all 0.18s ease !important;
      }
      .st-key-module_cards_section button:hover {
        border-color: #EF4444 !important;
        background: rgba(220, 38, 38, 0.28) !important;
        box-shadow: 0 0 14px rgba(239, 68, 68, 0.24) !important;
      }

      @media (max-width: 768px) {
        .afetnet-hero {
          padding: 1.35rem 1.2rem;
          background-position: 75% center;
        }
        .afetnet-hero::before {
          background: linear-gradient(
            180deg,
            rgba(11, 15, 23, 0.82) 0%,
            rgba(11, 15, 23, 0.94) 65%,
            rgba(11, 15, 23, 0.98) 100%
          );
        }
        .afetnet-brand-title {
          font-size: 2.05rem;
        }
        .afetnet-scenario-body {
          width: 70%;
        }
      }
    </style>
    """
)

hero_uri = _load_image_data_uri("hero_banner.jpg")
hero_bg_style = f"background-image: url('{hero_uri}');" if hero_uri else ""

st.html(
    f"""
    <section class="afetnet-hero" style="{hero_bg_style}" aria-label="AFETNET komuta merkezi özeti">
      <div class="afetnet-hero-content">
        <div class="afetnet-eyebrow">AFET YÖNETİMİ &amp; KARAR DESTEK SİSTEMİ</div>
        <div class="afetnet-brand-row">
          <div class="afetnet-brand-title">AFET<span>NET</span></div>
          <svg viewBox="0 0 120 38" width="110" height="34" fill="none" aria-hidden="true">
            <path d="M2 20 L26 20 L34 10 L42 29 L52 4 L62 32 L70 15 L78 20 L118 20"
                  stroke="#EF4444" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"/>
          </svg>
        </div>
        <p class="afetnet-subtitle">{escape(APP_SUBTITLE)}.</p>
        <div class="afetnet-safety-box" role="note">
          <div class="afetnet-safety-icon" aria-hidden="true">i</div>
          <div>
            <div class="afetnet-safety-title">{escape(SAFETY_NOTICE_TITLE)}</div>
            <p class="afetnet-safety-text">{escape(SAFETY_NOTICE_TEXT)}</p>
          </div>
        </div>
      </div>
    </section>
    """
)

db_connected, incident_count = check_db_connection()

with st.grid(4):
    st.metric(
        "Kayıtlı ihbar",
        f"{incident_count} kayıt" if db_connected else "Bağlantı yok",
        border=True,
        height="stretch",
    )
    st.metric("Afet kategorisi", "3 tür", border=True, height="stretch")
    st.metric("Karar destek ajanı", "6 ajan", border=True, height="stretch")
    with st.container(key="kpi_human_approval"):
        st.metric("Karar mekanizması", "İnsan onaylı", border=True, height="stretch")

st.subheader("Karar destek iş akışı", icon=":material/account_tree:")
workflow_steps = [
    ("1. İhbar kaydı", ":material/campaign:", "Deprem, sel ve yangın ihbarları SQLite veritabanına kaydedilir."),
    ("2. Sınıflandırma & Risk", ":material/analytics:", "Metin sınıflandırma ve açıklanabilir risk puanlaması yapılır."),
    ("3. Uzman ajanlar", ":material/hub:", "Ekip, kaynak, rota, tahmin ve denetim ajanları öneri üretir."),
    ("4. İnsan onayı", ":material/verified_user:", "Kritik operasyon planları yetkili insan onayına sunulur."),
    ("5. Harita & Simülasyon", ":material/map:", "Onaylanan senaryolar harita katmanında görselleştirilir."),
]
with st.grid(5):
    for step_title, step_icon, step_desc in workflow_steps:
        with st.container(border=True, height="stretch"):
            st.markdown(f":red[{step_icon}] **{step_title}**")
            st.caption(step_desc)

st.subheader("Kapsamdaki afet senaryoları", icon=":material/crisis_alert:")
disaster_cols = st.columns(3)
for col, (name, _icon, description) in zip(disaster_cols, DISASTER_TYPES):
    img_file, svg_icon = _SCENARIO_ASSETS.get(name, ("", ""))
    img_uri = _load_image_data_uri(img_file) if img_file else ""
    card_bg = f"background-image: url('{img_uri}');" if img_uri else ""
    with col:
        st.html(
            f"""
            <div class="afetnet-scenario-card" style="{card_bg}">
              <div class="afetnet-scenario-body">
                <div class="afetnet-scenario-head">
                  {svg_icon}
                  <span class="afetnet-scenario-name">{escape(name)}</span>
                </div>
                <p class="afetnet-scenario-desc">{escape(description)}</p>
              </div>
            </div>
            """
        )

st.subheader("Sistem modülleri", icon=":material/dashboard:")
admin_logged_in = is_admin_authenticated()
with st.container(key="module_cards_section"):
    module_cols = st.columns(4)
    for col, module in zip(module_cols, SYSTEM_MODULES):
        is_admin_module = module.page_path == "app_pages/yonetim_paneli.py"
        with col.container(border=True, height="stretch"):
            if is_admin_module and not admin_logged_in:
                st.badge(
                    "Yönetici girişi gerekli",
                    icon=":material/lock:",
                    color="orange",
                )
            else:
                st.badge(
                    module.status_label,
                    icon=":material/check_circle:",
                    color=module.status_color,
                )
            st.markdown(f":red[{module.icon}] **{module.title}**")
            st.caption(module.summary)
            st.space("stretch")
            btn_label = (
                "Yönetici girişi ile aç"
                if (is_admin_module and not admin_logged_in)
                else f"{module.title} ekranını aç"
            )
            if st.button(
                btn_label,
                key=f"open_{module.page_path}",
                icon=":material/lock:" if (is_admin_module and not admin_logged_in) else ":material/arrow_forward:",
                icon_position="right",
                width="stretch",
            ):
                if is_admin_module and not admin_logged_in:
                    st.session_state["auth_redirect_notice"] = (
                        "Yönetim paneline erişmek için yönetici hesabıyla giriş yapın."
                    )
                    st.switch_page("app_pages/yonetici_girisi.py")
                else:
                    st.switch_page(module.page_path)
