"""AFETNET Streamlit ana giriş noktası (FAZ 01 – FAZ 03 DB altyapısı)."""

import streamlit as st

from src.config import APP_NAME, APP_VERSION
from src.db import check_db_connection

st.set_page_config(
    page_icon=":material/emergency:",
    layout="wide",
)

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
    st.caption(f"{APP_NAME} sürüm {APP_VERSION}")

st.title(page.title, icon=page.icon)
page.run()
