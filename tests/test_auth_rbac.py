"""AFETNET rol tabanlı erişim kontrolü (RBAC) ve yönetici oturum güvenliği testleri."""

from __future__ import annotations

from pathlib import Path
import pytest
from streamlit.testing.v1 import AppTest

from src.auth import (
    ROLE_ADMIN,
    ROLE_CITIZEN,
    authenticate_admin,
    get_current_role,
    hash_password,
    is_admin_authenticated,
    logout_admin,
    require_admin_permission,
    verify_password,
)

APP_PATH = Path(__file__).resolve().parents[1] / "app.py"
TEST_ADMIN_PASSWORD = "TestOnlyAdminPass!99"


@pytest.fixture(autouse=True)
def _configure_test_admin_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Testlerde ortam değişkeni üzerinden izole yönetici parolası tanımlar."""
    monkeypatch.setenv("AFETNET_ADMIN_USERNAME", "admin")
    monkeypatch.setenv("AFETNET_ADMIN_PASSWORD", TEST_ADMIN_PASSWORD)
    monkeypatch.delenv("AFETNET_ADMIN_PASSWORD_HASH", raising=False)


def _login_as_admin(at: AppTest, username: str = "admin", password: str = TEST_ADMIN_PASSWORD) -> None:
    """AppTest oturumunda yönetici giriş ekranından güvenli oturum açar."""
    at.switch_page("app_pages/yonetici_girisi.py").run()
    assert not at.exception
    at.text_input(key="admin_login_username").set_value(username)
    at.text_input(key="admin_login_password").set_value(password)
    at.form_submit_button[0].click().run()
    assert not at.exception


def test_password_hashing_and_verification() -> None:
    hashed = hash_password("GizliParola123!", salt="test_salt")
    assert hashed.startswith("pbkdf2_sha256$")
    assert verify_password("GizliParola123!", hashed) is True
    assert verify_password("YanlisParola", hashed) is False
    assert verify_password("GizliParola123!", "invalid_format") is False


def test_citizen_cannot_access_admin_dashboard_or_forge_role() -> None:
    """Vatandaş rolündeki kullanıcı yönetim paneline doğrudan veya sahte session_state ile erişemez."""
    at = AppTest.from_file(APP_PATH, default_timeout=30).run()
    assert not at.exception
    assert at.session_state["auth_role"] == ROLE_CITIZEN

    # 1. Vatandaş için yönetim paneli menüde yok; doğrudan geçiş engellenir
    with pytest.raises(ValueError):
        at.switch_page("app_pages/yonetim_paneli.py").run()

    # 2. Ana ekrandaki Yönetim paneli kartına tıklayınca giriş ekranına yönlendirilir
    at.button(key="open_app_pages/yonetim_paneli.py").click().run()
    assert not at.exception
    assert at.title[0].value == "Yönetici girişi"
    assert len(at.warning) >= 1

    # 3. Sahte rol enjeksiyonu (imzasız token) reddedilir ve vatandaş rolüne düşürülür
    at.session_state["auth_role"] = ROLE_ADMIN
    at.session_state["auth_token"] = "admin|admin|0|9999999999|nonce|forged_signature"
    at.run()
    assert not at.exception
    assert at.session_state["auth_role"] == ROLE_CITIZEN


def test_admin_login_grants_access_and_logout_revokes_it() -> None:
    """Geçerli yönetici girişi yönetim panelini açar; çıkış yapınca erişim tekrar kapanır."""
    at = AppTest.from_file(APP_PATH, default_timeout=30).run()
    assert not at.exception

    # Hatalı parola reddedilir
    at.switch_page("app_pages/yonetici_girisi.py").run()
    at.text_input(key="admin_login_username").set_value("admin")
    at.text_input(key="admin_login_password").set_value("yanlis-sifre")
    at.form_submit_button[0].click().run()
    assert not at.exception
    assert at.session_state["auth_role"] == ROLE_CITIZEN
    assert len(at.error) >= 1

    # Doğru yönetici bilgileriyle giriş yapılır ve Yönetim paneline yönlendirilir
    at.text_input(key="admin_login_username").set_value("admin")
    at.text_input(key="admin_login_password").set_value(TEST_ADMIN_PASSWORD)
    at.form_submit_button[0].click().run()
    assert not at.exception
    assert at.session_state["auth_role"] == ROLE_ADMIN
    assert at.title[0].value == "Yönetim paneli"

    # Yönetici çıkışı yapınca rol tekrar Vatandaş olur ve erişim kapanır
    at.sidebar.button(key="sidebar_admin_logout_btn").click().run()
    assert not at.exception
    assert at.session_state["auth_role"] == ROLE_CITIZEN
    with pytest.raises(ValueError):
        at.switch_page("app_pages/yonetim_paneli.py").run()


def test_direct_url_attempt_redirects_citizen_to_login(monkeypatch) -> None:
    """Doğrudan /yonetim_paneli URL'siyle gelen yetkisiz kullanıcı giriş ekranına yönlendirilir."""
    import streamlit as st

    monkeypatch.setattr(type(st.context), "url", property(lambda _self: "https://afetnet.streamlit.app/yonetim_paneli"))
    at = AppTest.from_file(APP_PATH, default_timeout=30).run()
    assert not at.exception
    assert at.title[0].value == "Yönetici girişi"


def test_server_side_permission_guard_blocks_unauthorized_action() -> None:
    """Sunucu tarafı yetki kontrolü giriş yapmamış oturumda PermissionError fırlatır."""
    logout_admin()
    assert get_current_role() == ROLE_CITIZEN
    assert is_admin_authenticated() is False
    with pytest.raises(PermissionError):
        require_admin_permission("test_admin_action")

    ok, _msg = authenticate_admin("admin", TEST_ADMIN_PASSWORD)
    assert ok is True
    assert is_admin_authenticated() is True
    require_admin_permission("test_admin_action")
    logout_admin()
    assert is_admin_authenticated() is False


def test_old_leaked_password_is_rejected_by_default_hash() -> None:
    """Eski sızdırılmış parolanın varsayılan özet tarafından reddedildiğini doğrular."""
    from src.auth.rbac import _DEFAULT_ADMIN_HASH

    assert verify_password("Afetnet2026!", _DEFAULT_ADMIN_HASH) is False
