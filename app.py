"""AFETNET Streamlit ana giriş noktası ve rol tabanlı gezinme menüsü."""

from pathlib import Path

import streamlit as st

from src.auth import (
    ROLE_LABELS,
    get_current_session,
    init_auth_state,
    is_admin_authenticated,
    logout_admin,
)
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

init_auth_state()
session = get_current_session()
admin_authenticated = is_admin_authenticated()

home_page = st.Page(
    "app_pages/ana_ekran.py",
    title="AFETNET ana ekran",
    icon=":material/home:",
    default=True,
    help=(
        "AFETNET karar destek prototipinin genel durumu, güvenlik sınırı "
        "ve tüm sistem modüllerine hızlı geçiş ekranı."
    ),
)
ihbar_page = st.Page(
    "app_pages/ihbar_sistemi.py",
    title="İhbar sistemi",
    icon=":material/campaign:",
    help=(
        "Deprem, sel ve yangın kategorilerinde örnek afet ihbarı ekleme, "
        "listeleme ve detay inceleme ekranı."
    ),
)
ajanlar_page = st.Page(
    "app_pages/uzman_ajanlar.py",
    title="Uzman ajanlar",
    icon=":material/hub:",
    help=(
        "Ekip, kaynak, rota, tahmin ve denetim ajanlarının çıktıları "
        "ile insan onaylı operasyon planlama akışı."
    ),
)
harita_page = st.Page(
    "app_pages/harita_simulasyon.py",
    title="Harita ve simülasyon",
    icon=":material/map:",
    help=(
        "İhbar, ekip ve kaynak konumlarının harita görünümü ile "
        "deprem, sel ve yangın senaryo simülasyonları."
    ),
)
login_page = st.Page(
    "app_pages/yonetici_girisi.py",
    title="Yönetici oturumu" if admin_authenticated else "Yönetici girişi",
    icon=":material/admin_panel_settings:",
    url_path="yonetici_girisi",
    help="Yönetici paneli için güvenli kimlik doğrulama ve oturum yönetimi ekranı.",
)

nav_sections: dict[str, list[st.Page]] = {
    "": [home_page],
    "Operasyon ve karar destek": [
        ihbar_page,
        ajanlar_page,
        harita_page,
    ],
}

if admin_authenticated:
    yonetim_page = st.Page(
        "app_pages/yonetim_paneli.py",
        title="Yönetim paneli",
        icon=":material/dashboard:",
        url_path="yonetim_paneli",
        help=(
            "İhbar istatistikleri, afet türü dağılımları, sınıflandırma "
            "ve açıklanabilir risk önceliklendirme paneli."
        ),
    )
    nav_sections["Yönetim"] = [yonetim_page, login_page]
else:
    nav_sections["Yönetici"] = [login_page]

page = st.navigation(nav_sections, position="sidebar")

# Başarılı yönetici girişi sonrası otomatik Yönetim paneline yönlendir
post_login_target = st.session_state.pop("post_login_redirect", None)
if admin_authenticated and post_login_target == "app_pages/yonetim_paneli.py" and page != yonetim_page:
    st.switch_page(yonetim_page)

# Doğrudan URL ile /yonetim_paneli adresine erişmeye çalışan yetkisiz kullanıcıyı giriş ekranına yönlendir
if not admin_authenticated and page != login_page:
    try:
        current_url = str(getattr(st.context, "url", "") or "")
    except Exception:
        current_url = ""
    if "yonetim_paneli" in current_url.lower():
        st.session_state["auth_redirect_notice"] = (
            "Yönetim paneline doğrudan URL ile yetkisiz erişim engellendi. "
            "Devam etmek için yönetici girişi yapın."
        )
        st.switch_page(login_page)

db_connected, incident_count = check_db_connection()

with st.sidebar:
    st.caption("Yapay Zekâ Destekli Afet Yönetim Platformu")
    role_label = ROLE_LABELS[session.role]
    if admin_authenticated:
        st.badge(
            f"Rol: {role_label} ({session.username})",
            icon=":material/verified_user:",
            color="green",
        )
        if st.button(
            "Yönetici çıkışı yap",
            key="sidebar_admin_logout_btn",
            icon=":material/logout:",
            width="stretch",
        ):
            logout_admin()
            st.rerun()
    else:
        st.badge(f"Rol: {role_label}", icon=":material/person:", color="blue")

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
