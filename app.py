"""AFETNET Streamlit ana giriş noktası (v1.0 – FAZ 01–14)."""

from pathlib import Path

import streamlit as st

from src.config import APP_NAME, APP_VERSION
from src.db import check_db_connection

ASSETS_DIR = Path(__file__).resolve().parent / "assets"
LOGO_PATH = ASSETS_DIR / "afetnet_logo.svg"

st.set_page_config(
    page_icon=":material/emergency:",
    layout="wide",
)

if LOGO_PATH.exists():
    st.logo(str(LOGO_PATH), size="large")

if "simulation_mode" not in st.session_state:
    st.session_state.simulation_mode = True
if "human_approval_required" not in st.session_state:
    st.session_state.human_approval_required = True

page = st.navigation(
    {
        "": [
            st.Page(
                "app_pages/ana_ekran.py",
                title="AFETNET ana ekran",
                icon=":material/home:",
                default=True,
                help=(
                    "AFETNET karar destek prototipinin genel durumu, güvenlik sınırı "
                    "ve tüm sistem modüllerine hızlı geçiş ekranı."
                ),
            ),
        ],
        "Operasyon ve karar destek": [
            st.Page(
                "app_pages/ihbar_sistemi.py",
                title="İhbar sistemi",
                icon=":material/campaign:",
                help=(
                    "Deprem, sel ve yangın kategorilerinde örnek afet ihbarı ekleme, "
                    "listeleme ve detay inceleme ekranı."
                ),
            ),
            st.Page(
                "app_pages/yonetim_paneli.py",
                title="Yönetim paneli",
                icon=":material/dashboard:",
                help=(
                    "İhbar istatistikleri, afet türü dağılımları, sınıflandırma "
                    "ve açıklanabilir risk önceliklendirme paneli."
                ),
            ),
            st.Page(
                "app_pages/uzman_ajanlar.py",
                title="Uzman ajanlar",
                icon=":material/hub:",
                help=(
                    "Ekip, kaynak, rota, tahmin ve denetim ajanlarının çıktıları "
                    "ile insan onaylı operasyon planlama akışı."
                ),
            ),
            st.Page(
                "app_pages/harita_simulasyon.py",
                title="Harita ve simülasyon",
                icon=":material/map:",
                help=(
                    "İhbar, ekip ve kaynak konumlarının harita görünümü ile "
                    "deprem, sel ve yangın senaryo simülasyonları."
                ),
            ),
        ],
    },
    position="sidebar",
)

db_connected, incident_count = check_db_connection()

with st.sidebar:
    st.caption("Yapay Zekâ Destekli Afet Yönetim Platformu")
    st.badge("Simülasyon verisi aktif", icon=":material/shield:", color="green")
    st.badge("İnsan onayı zorunlu", icon=":material/verified_user:", color="orange")
    if db_connected:
        st.badge(
            f"SQLite bağlı ({incident_count} ihbar)",
            icon=":material/database:",
            color="green",
        )
    else:
        st.badge("SQLite bağlantı hatası", icon=":material/error:", color="red")

    st.html(
        """
        <div style="margin-top: 1.25rem; opacity: 0.7; pointer-events: none;" aria-hidden="true">
          <svg viewBox="0 0 240 90" width="100%" height="90" fill="none" xmlns="http://www.w3.org/2000/svg">
            <path d="M-10 85 C 35 65, 55 25, 95 40 C 135 55, 165 18, 250 10" stroke="#EF4444" stroke-opacity="0.38" stroke-width="1.2"/>
            <path d="M-10 72 C 45 52, 70 15, 115 34 C 155 50, 185 28, 250 22" stroke="#EF4444" stroke-opacity="0.24" stroke-width="1"/>
            <path d="M-10 58 C 50 40, 85 8, 130 28 C 170 46, 200 38, 250 36" stroke="#DC2626" stroke-opacity="0.16" stroke-width="1"/>
            <path d="M-10 96 C 40 78, 65 42, 110 54 C 150 65, 180 42, 250 48" stroke="#EF4444" stroke-opacity="0.2" stroke-width="1"/>
          </svg>
        </div>
        """
    )
    st.caption(f"{APP_NAME} sürüm {APP_VERSION}")

if page.title == "AFETNET ana ekran":
    with st.container(key="home_sr_title"):
        st.title(page.title, icon=page.icon)
else:
    st.title(page.title, icon=page.icon)

page.run()
