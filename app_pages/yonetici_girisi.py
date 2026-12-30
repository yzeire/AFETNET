"""AFETNET yönetici giriş ekranı ve oturum yönetimi."""

from __future__ import annotations

import time

import streamlit as st

from src.auth import (
    ROLE_ADMIN,
    authenticate_admin,
    get_current_session,
    get_lockout_remaining_seconds,
    logout_admin,
)

st.caption("Yönetim paneline yalnızca yetkili yönetici hesabıyla oturum açan kullanıcılar erişebilir.")

redirect_notice = st.session_state.pop("auth_redirect_notice", None)
if redirect_notice:
    st.warning(
        str(redirect_notice),
        title="Yönetici yetkisi gerekli",
        icon=":material/lock:",
    )

session = get_current_session()

_, center_col, _ = st.columns([1, 1.35, 1])

with center_col:
    if session.role == ROLE_ADMIN and session.authenticated:
        remaining_min = (
            max(1, int((session.expires_at - time.time()) // 60) + 1)
            if session.expires_at is not None
            else 60
        )
        with st.container(border=True):
            st.subheader("Aktif yönetici oturumu", icon=":material/verified_user:")
            st.success(
                f"Yetkili kullanıcı: **{session.username}** (Rol: Yönetici · Kalan süre: ~{remaining_min} dk)",
                icon=":material/check_circle:",
            )
            btn_col1, btn_col2 = st.columns(2)
            with btn_col1:
                if st.button(
                    "Yönetim paneline git",
                    key="go_to_admin_dashboard_btn",
                    icon=":material/dashboard:",
                    type="primary",
                    width="stretch",
                ):
                    st.switch_page("app_pages/yonetim_paneli.py")
            with btn_col2:
                if st.button(
                    "Güvenli çıkış yap",
                    key="admin_logout_page_btn",
                    icon=":material/logout:",
                    width="stretch",
                ):
                    logout_admin()
                    st.rerun()
    else:
        with st.container(border=True):
            st.subheader("Yönetici girişi", icon=":material/admin_panel_settings:")
            st.caption(
                "Vatandaş rolündeki kullanıcılar ihbar oluşturabilir, harita ve simülasyonları "
                "inceleyebilir. Yönetim paneli için aşağıdan yönetici girişi yapın."
            )

            lockout_sec = get_lockout_remaining_seconds()
            if lockout_sec > 0:
                st.error(
                    f"Ardışık hatalı giriş denemeleri nedeniyle giriş geçici olarak kilitlendi ({lockout_sec} sn).",
                    icon=":material/block:",
                )

            with st.form("admin_login_form", clear_on_submit=False):
                username = st.text_input(
                    "Kullanıcı adı",
                    placeholder="Yönetici kullanıcı adı",
                    key="admin_login_username",
                    autocomplete="username",
                )
                password = st.text_input(
                    "Parola",
                    type="password",
                    placeholder="Yönetici parolası",
                    key="admin_login_password",
                    autocomplete="current-password",
                )
                submitted = st.form_submit_button(
                    "Yönetici girişi yap",
                    icon=":material/login:",
                    type="primary",
                    width="stretch",
                    disabled=lockout_sec > 0,
                )

            if submitted:
                ok, message = authenticate_admin(username, password)
                if ok:
                    st.session_state["post_login_redirect"] = "app_pages/yonetim_paneli.py"
                    st.rerun()
                else:
                    st.error(message, icon=":material/error:")
