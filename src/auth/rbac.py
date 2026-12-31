"""AFETNET rol tabanlı erişim kontrolü (RBAC) ve güvenli yönetici oturum yönetimi.

Roller:
- `citizen` (Vatandaş): Varsayılan rol. Ana ekran, ihbar sistemi, uzman ajanlar
  ve harita/simülasyon ekranlarına erişebilir; yönetim paneline erişemez.
- `admin` (Yönetici): Güvenli giriş sonrasında yönetim paneli ve yönetici
  işlemlerine erişebilir.

Güvenlik özellikleri:
- PBKDF2-HMAC-SHA256 (200.000 iterasyon) parola doğrulama ve sabit zamanlı karşılaştırma
- Sunucu tarafı HMAC-SHA256 imzalı, süre kısıtlı (TTL) oturum belirteci
- Ardışık hatalı giriş denemelerine karşı geçici kilitleme (rate-limit)
- Kimlik bilgileri `st.secrets["admin"]` veya ortam değişkenlerinden okunabilir
"""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
import hmac
import math
import os
import secrets
import time
from typing import Literal

import streamlit as st

UserRole = Literal["citizen", "admin"]

ROLE_CITIZEN: UserRole = "citizen"
ROLE_ADMIN: UserRole = "admin"

ROLE_LABELS: dict[UserRole, str] = {
    ROLE_CITIZEN: "Vatandaş",
    ROLE_ADMIN: "Yönetici",
}

SESSION_TTL_SECONDS: int = 3600  # 60 dakika
MAX_FAILED_ATTEMPTS: int = 5
LOCKOUT_SECONDS: int = 60

_PBKDF2_ITERATIONS: int = 200_000

# Prototip varsayılan yönetici kimliği için PBKDF2-HMAC-SHA256 özeti
# (Kaynak kodda düz metin parola tutulmaz; canlıda `.streamlit/secrets.toml` ile değiştirilebilir.)
_DEFAULT_ADMIN_USERNAME = "admin"
_DEFAULT_ADMIN_SALT = "afetnet_v1_admin_salt_2026"
_DEFAULT_ADMIN_HASH = (
    "pbkdf2_sha256$200000$2e75f78988eb7ba1d6091bd7919860de$"
    "ee4c87c56a2f8e233a55635b12b55ff64e14f3912cfb4ccb267ca10adc038441"
)

# Sunucu süreci boyunca sabit kalan HMAC oturum imzalama anahtarı
_PROCESS_SIGNING_SECRET: str = secrets.token_hex(32)


@dataclass(frozen=True)
class AuthSession:
    """Doğrulanmış kullanıcı oturumu özeti."""

    role: UserRole
    username: str
    authenticated: bool
    expires_at: float | None = None


def hash_password(password: str, *, salt: str | None = None, iterations: int = _PBKDF2_ITERATIONS) -> str:
    """Parolayı PBKDF2-HMAC-SHA256 ile tuzlayarak özetler."""
    used_salt = salt if salt is not None else secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        used_salt.encode("utf-8"),
        iterations,
    )
    return f"pbkdf2_sha256${iterations}${used_salt}${dk.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Verilen parolayı PBKDF2-HMAC-SHA256 özetiyle sabit zamanlı doğrular."""
    parts = stored_hash.split("$")
    if len(parts) != 4 or parts[0] != "pbkdf2_sha256":
        return False
    try:
        iterations = int(parts[1])
    except ValueError:
        return False
    salt = parts[2]
    expected_hex = parts[3]
    computed = hash_password(password, salt=salt, iterations=iterations).split("$")[-1]
    return hmac.compare_digest(computed, expected_hex)


def _get_signing_secret() -> bytes:
    """Oturum belirteçlerini imzalamak için sunucu tarafı gizli anahtarı döndürür."""
    env_secret = os.environ.get("AFETNET_SESSION_SECRET")
    if env_secret:
        return env_secret.encode("utf-8")
    try:
        admin_sec = st.secrets.get("admin", {})
        if isinstance(admin_sec, dict) and admin_sec.get("session_secret"):
            return str(admin_sec["session_secret"]).encode("utf-8")
    except Exception:
        pass
    return _PROCESS_SIGNING_SECRET.encode("utf-8")


def _get_configured_admin_credentials() -> tuple[str, str]:
    """Aktif yönetici kullanıcı adı ve parola özetini (st.secrets -> env -> varsayılan) çözer."""
    # 1. Streamlit secrets
    try:
        admin_sec = st.secrets.get("admin", {})
        if admin_sec:
            sec_user = str(admin_sec.get("username", _DEFAULT_ADMIN_USERNAME)).strip()
            sec_hash = admin_sec.get("password_hash")
            sec_plain = admin_sec.get("password")
            if sec_hash:
                return sec_user, str(sec_hash).strip()
            if sec_plain:
                return sec_user, hash_password(str(sec_plain), salt=_DEFAULT_ADMIN_SALT)
    except Exception:
        pass

    # 2. Ortam değişkenleri
    env_user = os.environ.get("AFETNET_ADMIN_USERNAME", "").strip()
    env_hash = os.environ.get("AFETNET_ADMIN_PASSWORD_HASH", "").strip()
    env_plain = os.environ.get("AFETNET_ADMIN_PASSWORD", "")
    if env_hash:
        return (env_user or _DEFAULT_ADMIN_USERNAME), env_hash
    if env_plain:
        return (env_user or _DEFAULT_ADMIN_USERNAME), hash_password(env_plain, salt=_DEFAULT_ADMIN_SALT)

    # 3. Prototip varsayılanı
    return _DEFAULT_ADMIN_USERNAME, _DEFAULT_ADMIN_HASH


def _sign_session_token(username: str, role: UserRole, issued_at: int, expires_at: int, nonce: str) -> str:
    payload = f"{username}|{role}|{issued_at}|{expires_at}|{nonce}"
    sig = hmac.new(_get_signing_secret(), payload.encode("utf-8"), hashlib.sha256).hexdigest()
    return f"{payload}|{sig}"


def _verify_session_token(token: str | None) -> AuthSession | None:
    """Sunucu tarafı imzalı oturum belirtecini ve süresini doğrular."""
    if not token or not isinstance(token, str):
        return None
    parts = token.split("|")
    if len(parts) != 6:
        return None
    username, role, issued_str, expires_str, nonce, provided_sig = parts
    if role != ROLE_ADMIN:
        return None
    try:
        issued_at = int(issued_str)
        expires_at = int(expires_str)
    except ValueError:
        return None

    expected_token = _sign_session_token(username, ROLE_ADMIN, issued_at, expires_at, nonce)
    expected_sig = expected_token.rsplit("|", 1)[-1]
    if not hmac.compare_digest(provided_sig, expected_sig):
        return None

    if time.time() > expires_at:
        return None

    return AuthSession(
        role=ROLE_ADMIN,
        username=username,
        authenticated=True,
        expires_at=float(expires_at),
    )


def init_auth_state() -> None:
    """Oturum başlangıcında rol tabanlı erişim durumunu güvenli varsayılanlarla başlatır."""
    if "auth_role" not in st.session_state:
        st.session_state["auth_role"] = ROLE_CITIZEN
    if "auth_token" not in st.session_state:
        st.session_state["auth_token"] = None
    if "auth_username" not in st.session_state:
        st.session_state["auth_username"] = ""
    if "auth_failed_attempts" not in st.session_state:
        st.session_state["auth_failed_attempts"] = 0
    if "auth_lockout_until" not in st.session_state:
        st.session_state["auth_lockout_until"] = 0.0


def get_current_session() -> AuthSession:
    """Mevcut oturumun sunucu tarafında doğrulanmış rol bilgisini döndürür."""
    init_auth_state()
    token = st.session_state.get("auth_token")
    verified = _verify_session_token(token)
    if verified is not None:
        st.session_state["auth_role"] = ROLE_ADMIN
        st.session_state["auth_username"] = verified.username
        return verified

    # Geçersiz veya süresi dolmuş belirteç varsa vatandaş rolüne düşür
    if st.session_state.get("auth_role") == ROLE_ADMIN or token is not None:
        st.session_state["auth_role"] = ROLE_CITIZEN
        st.session_state["auth_token"] = None
        st.session_state["auth_username"] = ""
    return AuthSession(role=ROLE_CITIZEN, username="", authenticated=False)


def is_admin_authenticated() -> bool:
    """Kullanıcının doğrulanmış ve süresi geçmemiş bir yönetici oturumuna sahip olup olmadığını döndürür."""
    return get_current_session().role == ROLE_ADMIN


def get_current_role() -> UserRole:
    """Aktif kullanıcı rolünü (`citizen` veya `admin`) döndürür."""
    return get_current_session().role


def get_lockout_remaining_seconds() -> int:
    """Ardışık hatalı giriş kilidi aktifse kalan saniyeyi döndürür."""
    init_auth_state()
    until = float(st.session_state.get("auth_lockout_until", 0.0))
    remaining = int(math.ceil(until - time.time())) if until > time.time() else 0
    return max(0, remaining)


def authenticate_admin(username: str, password: str) -> tuple[bool, str]:
    """Yönetici kimlik bilgilerini doğrular ve başarılıysa imzalı sunucu oturumu oluşturur."""
    init_auth_state()
    remaining = get_lockout_remaining_seconds()
    if remaining > 0:
        return False, f"Çok fazla hatalı giriş denemesi. Lütfen {remaining} saniye sonra tekrar deneyin."

    clean_user = username.strip()
    if not clean_user or not password:
        return False, "Kullanıcı adı ve parola alanları boş bırakılamaz."

    expected_user, expected_hash = _get_configured_admin_credentials()
    user_ok = hmac.compare_digest(clean_user, expected_user)
    pass_ok = verify_password(password, expected_hash)

    if user_ok and pass_ok:
        now = int(time.time())
        expires_at = now + SESSION_TTL_SECONDS
        nonce = secrets.token_hex(12)
        token = _sign_session_token(clean_user, ROLE_ADMIN, now, expires_at, nonce)
        st.session_state["auth_token"] = token
        st.session_state["auth_role"] = ROLE_ADMIN
        st.session_state["auth_username"] = clean_user
        st.session_state["auth_failed_attempts"] = 0
        st.session_state["auth_lockout_until"] = 0.0
        st.session_state.pop("auth_redirect_notice", None)
        return True, "Yönetici girişi başarılı."

    attempts = int(st.session_state.get("auth_failed_attempts", 0)) + 1
    st.session_state["auth_failed_attempts"] = attempts
    if attempts >= MAX_FAILED_ATTEMPTS:
        st.session_state["auth_lockout_until"] = time.time() + LOCKOUT_SECONDS
        st.session_state["auth_failed_attempts"] = 0
        return (
            False,
            f"Çok fazla hatalı giriş denemesi. Güvenlik nedeniyle giriş {LOCKOUT_SECONDS} saniye kilitlendi.",
        )

    left = MAX_FAILED_ATTEMPTS - attempts
    return False, f"Kullanıcı adı veya parola hatalı. Kalan deneme hakkı: {left}."


def logout_admin() -> None:
    """Yönetici oturumunu güvenli biçimde sonlandırır ve rolü vatandaş olarak sıfırlar."""
    st.session_state["auth_token"] = None
    st.session_state["auth_role"] = ROLE_CITIZEN
    st.session_state["auth_username"] = ""
    st.session_state.pop("auth_redirect_notice", None)


def require_admin_access(login_page_path: str = "app_pages/yonetici_girisi.py") -> AuthSession:
    """Sunucu tarafında yönetici yetkisini doğrular; yetkisizse giriş ekranına yönlendirir."""
    session = get_current_session()
    if session.role != ROLE_ADMIN:
        st.session_state["auth_redirect_notice"] = (
            "Yönetim paneline erişmek için yönetici hesabıyla giriş yapmanız gerekmektedir."
        )
        try:
            st.switch_page(login_page_path)
        except Exception:
            st.error(
                "Bu alana yalnızca yetkili yöneticiler erişebilir. Lütfen Yönetici girişi ekranından oturum açın.",
                title="Yetkisiz erişim engellendi",
                icon=":material/lock:",
            )
        st.stop()
    return session


def require_admin_permission(action: str) -> None:
    """Yöneticiye özel sunucu tarafı işlemler için yetki doğrulaması yapar."""
    if not is_admin_authenticated():
        raise PermissionError(f"Yetkisiz işlem engellendi: '{action}' yalnızca yönetici rolüyle yapılabilir.")
