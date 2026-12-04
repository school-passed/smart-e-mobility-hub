"""Authentication flows (Sign Up / Sign In / Sign Out) owned by M2.

Replaces the temporary role selector while keeping compatibility with app.py.
"""

from __future__ import annotations

import base64
import datetime
import re
from pathlib import Path
from typing import Any

import streamlit as st

from shared.enums import (
    ROLE_OPERATOR,
    ROLE_PRIVATE_EV_STUDENT,
    ROLE_STUDENT,
)
from shared.state import get_state

AUTH_USER_KEY = "auth_current_user"
AUTH_MODE_KEY = "auth_mode"

VALID_ROLES = [ROLE_STUDENT, ROLE_PRIVATE_EV_STUDENT]

_EMAIL_REGEX = re.compile(r"^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$")
_DOB_REGEX = re.compile(r"^\d{2}/\d{2}/\d{4}$")

_DEFAULT_USERS: list[dict[str, str]] = [
    {
        "user_id": "STU-001",
        "username": "student",
        "password": "123",
        "role": ROLE_STUDENT,
        "display_name": "Nguyễn Văn A",
        "dob": "01/01/2006",
    },
    {
        "user_id": "PSTU-001",
        "username": "pstudent",
        "password": "123",
        "role": ROLE_PRIVATE_EV_STUDENT,
        "display_name": "Trần Minh B",
        "dob": "15/05/2005",
    },
    {
        "user_id": "OP-001",
        "username": "operator",
        "password": "123",
        "role": ROLE_OPERATOR,
        "display_name": "Demo Operator",
        "dob": "01/01/1995",
    },
]


def _is_valid_email(email: str) -> bool:
    return bool(_EMAIL_REGEX.match(email))


def _validate_dob(dob_str: str) -> str | None:
    """Validate DD/MM/YYYY format, calendar validity, and year in [1020, 2011]."""
    dob_str = (dob_str or "").strip()
    if not dob_str:
        return None
    if not _DOB_REGEX.match(dob_str):
        return "Ngày sinh phải đúng định dạng DD/MM/YYYY (ví dụ: 05/01/2005)."
    day_s, month_s, year_s = dob_str.split("/")
    day, month, year = int(day_s), int(month_s), int(year_s)
    if not (1020 <= year <= 2011):
        return "Năm sinh phải từ 1020 đến 2011."
    try:
        datetime.date(year, month, day)
    except ValueError:
        return "Ngày sinh không tồn tại trên lịch."
    return None


def _ensure_users(state: dict[str, Any]) -> list[dict[str, str]]:
    """Initialize process-wide user list inside shared state if missing."""
    if "users" not in state:
        state["users"] = [dict(u) for u in _DEFAULT_USERS]
    return state["users"]


def _generate_user_id(users: list[dict[str, str]], role: str) -> str:
    prefix = {
        ROLE_STUDENT: "STU",
        ROLE_PRIVATE_EV_STUDENT: "PSTU",
        ROLE_OPERATOR: "OP",
    }.get(role, "USR")
    count = sum(1 for u in users if u["user_id"].startswith(f"{prefix}-")) + 1
    return f"{prefix}-{count:03d}"


def sign_in(state: dict[str, Any], username: str, password: str) -> tuple[bool, str, dict[str, str] | None]:
    username = (username or "").strip().lower()
    password = (password or "").strip()
    if not username or not password:
        return False, "Vui lòng nhập đầy đủ email và mật khẩu.", None

    users = _ensure_users(state)
    seeded_usernames = {u["username"].lower() for u in _DEFAULT_USERS}
    if username not in seeded_usernames and not _is_valid_email(username):
        return False, "Email không đúng định dạng (ví dụ: yourname@email.com).", None

    user = next((u for u in users if u["username"].lower() == username), None)
    if user is None or user["password"] != password:
        return False, "Sai email hoặc mật khẩu.", None

    session_user = {
        "user_id": user["user_id"],
        "username": user["username"],
        "role": user["role"],
        "display_name": user["display_name"],
        "dob": user.get("dob", "01/01/2006"),
    }
    return True, f"Đăng nhập thành công ({user['display_name']}).", session_user


def sign_up(
    state: dict[str, Any],
    username: str,
    password: str,
    confirm_password: str,
    display_name: str,
    role: str = ROLE_STUDENT,
    dob: str = "",
) -> tuple[bool, str, dict[str, str] | None]:
    username = (username or "").strip().lower()
    password = (password or "").strip()
    confirm_password = (confirm_password or "").strip()
    display_name = (display_name or "").strip()
    dob = (dob or "").strip()

    if not username or not password or not display_name:
        return False, "Vui lòng điền đầy đủ thông tin bắt buộc.", None
    if dob:
        dob_err = _validate_dob(dob)
        if dob_err:
            return False, dob_err, None
    if not _is_valid_email(username):
        return False, "Email không đúng định dạng (ví dụ: yourname@email.com).", None
    if len(password) < 8:
        return False, "Mật khẩu phải có ít nhất 8 ký tự.", None
    if password != confirm_password:
        return False, "Mật khẩu xác nhận không khớp.", None
    if role not in VALID_ROLES:
        return False, "Vai trò không hợp lệ.", None

    users = _ensure_users(state)
    if any(u["username"].lower() == username for u in users):
        return False, "Email đã tồn tại. Vui lòng sử dụng email khác.", None

    final_dob = dob or "01/01/2006"
    new_user = {
        "user_id": _generate_user_id(users, role),
        "username": username,
        "password": password,
        "role": role,
        "display_name": display_name,
        "dob": final_dob,
    }
    users.append(new_user)
    session_user = {
        "user_id": new_user["user_id"],
        "username": new_user["username"],
        "role": new_user["role"],
        "display_name": new_user["display_name"],
        "dob": final_dob,
    }
    return True, f"Đăng ký thành công! Mã tài khoản: {new_user['user_id']}.", session_user


def change_password(
    state: dict[str, Any],
    user_id: str,
    old_password: str,
    new_password: str,
    confirm_password: str,
) -> tuple[bool, str]:
    old_password = (old_password or "").strip()
    new_password = (new_password or "").strip()
    confirm_password = (confirm_password or "").strip()

    if not old_password or not new_password or not confirm_password:
        return False, "Vui lòng nhập đầy đủ các trường mật khẩu."
    if len(new_password) < 8:
        return False, "Mật khẩu mới phải có ít nhất 8 ký tự."
    if new_password != confirm_password:
        return False, "Xác nhận mật khẩu mới không khớp."

    users = _ensure_users(state)
    user = next((u for u in users if u["user_id"] == user_id), None)
    if user is None:
        return False, "Không tìm thấy tài khoản."
    if user["password"] != old_password:
        return False, "Mật khẩu hiện tại không đúng."

    user["password"] = new_password
    return True, "Đổi mật khẩu thành công!"


def sign_out() -> None:
    st.session_state.pop(AUTH_USER_KEY, None)
    st.session_state.pop("mobile_nav_tab", None)
    st.session_state.pop("mobile_selected_station", None)
    st.session_state.pop("nav_page", None)
    st.session_state.pop("_pending_nav_page", None)
    st.session_state["auth_screen"] = "welcome"
    for k in list(st.session_state.keys()):
        if k.startswith(("sub01_", "sub02_", "sub03_")):
            st.session_state.pop(k, None)


def _load_welcome_bg_data_uri() -> str:
    assets_dir = Path(__file__).resolve().parent.parent / "assets"
    if assets_dir.exists():
        for img_path in sorted(assets_dir.glob("welcome_bg*")):
            if img_path.is_file():
                ext = img_path.suffix.lower().lstrip(".")
                mime = "jpeg" if ext in ("jpg", "jpeg") else (ext or "png")
                encoded = base64.b64encode(img_path.read_bytes()).decode("utf-8")
                return f"data:image/{mime};base64,{encoded}"
    return ""


def _render_field_error(message: str | None) -> None:
    if message:
        st.markdown(f'<div class="auth-field-error">{message}</div>', unsafe_allow_html=True)


_AUTH_UI_CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Nunito:wght@500;600;700;800;900&display=swap');

[data-testid="stAppViewContainer"],
[data-testid="stMain"] {
    background-color: #E2E8F0 !important;
    padding-top: 0 !important;
}
header[data-testid="stHeader"] {
    background: transparent !important;
    height: 0px !important;
    min-height: 0px !important;
}
[data-testid="stToolbar"],
[data-testid="stDecoration"],
[data-testid="stStatusWidget"],
div[data-testid="stElementContainer"]:has(style),
div[data-testid="stMarkdown"]:has(style) {
    display: none !important;
    margin: 0 !important;
    padding: 0 !important;
    height: 0 !important;
}
[data-testid="stMainBlockContainer"],
[data-testid="stMain"] .block-container {
    box-sizing: border-box !important;
    width: 100% !important;
    max-width: 393px !important;
    height: 844px !important;
    max-height: calc(100vh - 24px) !important;
    padding: 18px 24px 22px 24px !important;
    margin: 12px auto !important;
    background-color: #FFFFFF !important;
    border-radius: 38px !important;
    border: 6px solid #1E293B !important;
    overflow-x: hidden !important;
    overflow-y: auto !important;
    box-shadow: 0 20px 48px rgba(15, 23, 42, 0.18) !important;
    font-family: 'SF Pro Rounded', ui-rounded, 'Nunito', -apple-system, BlinkMacSystemFont, sans-serif !important;
    scrollbar-width: none !important;
}
[data-testid="stMainBlockContainer"]::-webkit-scrollbar,
[data-testid="stMain"] .block-container::-webkit-scrollbar {
    display: none !important;
}

/* Áp dụng font chỉ cho văn bản, KHÔNG ép lên icon ligature "visibility" */
[data-testid="stMain"] .block-container p,
[data-testid="stMain"] .block-container label,
[data-testid="stMain"] .block-container input,
.auth-title,
.auth-welcome-caption,
.auth-switch-label,
.auth-field-error {
    font-family: 'SF Pro Rounded', ui-rounded, 'Nunito', -apple-system, BlinkMacSystemFont, sans-serif !important;
}
div[data-testid="stTextInput"] button,
div[data-testid="stTextInput"] button * {
    font-family: 'Material Symbols Rounded', 'Material Icons', sans-serif !important;
}

@media (max-width: 500px) {
    [data-testid="stAppViewContainer"],
    [data-testid="stMain"] {
        background-color: #FFFFFF !important;
    }
    [data-testid="stMainBlockContainer"],
    [data-testid="stMain"] .block-container {
        max-width: 100% !important;
        height: 100vh !important;
        max-height: 100vh !important;
        margin: 0 !important;
        border-radius: 0 !important;
        border: none !important;
        box-shadow: none !important;
    }
}

/* Giãn khoảng cách dọc đều giữa các khối trong form Đăng nhập / Đăng ký */
[data-testid="stMain"] .block-container:not(:has(.auth-hero-banner)) [data-testid="stVerticalBlock"]:not([data-testid="stHorizontalBlock"] [data-testid="stVerticalBlock"]) {
    min-height: min(792px, calc(100vh - 76px)) !important;
    display: flex !important;
    flex-direction: column !important;
    gap: 0.78rem !important;
}

/* === MÀN WELCOME: CHỮ LỚN HƠN, GIÃN KHOẢNG CÁCH & SÁT ĐÁY === */
[data-testid="stMainBlockContainer"]:has(.auth-hero-banner),
[data-testid="stMain"] .block-container:has(.auth-hero-banner) {
    padding: 0 22px 16px 22px !important;
    overflow: hidden !important;
}
[data-testid="stMainBlockContainer"]:has(.auth-hero-banner) [data-testid="stVerticalBlock"] {
    gap: 0 !important;
}
div[data-testid="stElementContainer"]:has(.auth-hero-banner) {
    margin: 0 !important;
    padding: 0 !important;
}
.auth-hero-banner {
    position: relative;
    margin: -14px -22px 0 -22px !important;
    width: calc(100% + 44px) !important;
    height: calc(min(832px, 100vh - 36px) - 194px) !important;
    min-height: 430px !important;
    background-color: #1E293B;
    background-size: cover;
    background-position: center 22%;
    background-repeat: no-repeat;
    display: flex;
    flex-direction: column;
    justify-content: center;
    padding: 24px 22px;
    box-sizing: border-box;
}
.auth-hero-sub {
    color: #FFFFFF;
    font-size: 1.55rem;
    font-weight: 800;
    line-height: 1.15;
    text-shadow: 0 2px 6px rgba(0, 0, 0, 0.45);
}
.auth-hero-main {
    color: #8CE600;
    font-size: 1.8rem;
    font-weight: 900;
    line-height: 1.15;
    margin-top: 2px;
    text-shadow: 0 2px 6px rgba(0, 0, 0, 0.55);
}
.auth-sheet-cap {
    background: #FFFFFF;
    border-radius: 28px 28px 0 0;
    margin: -28px -22px 0 -22px !important;
    width: calc(100% + 44px) !important;
    height: 32px;
    position: relative;
    z-index: 2;
}
.auth-welcome-caption,
[data-testid="stMarkdownContainer"] .auth-welcome-caption {
    text-align: center !important;
    font-size: 1.12rem !important;
    font-weight: 500 !important;
    color: #4B5563 !important;
    line-height: 1.4 !important;
    margin: 14px 0 30px 0 !important;
    position: relative;
    z-index: 3;
}
div[class*="st-key-auth_go_reg"] {
    margin: 0 0 16px 0 !important;
}
div[class*="st-key-auth_go_login"] {
    margin: 0 !important;
}
div[class*="st-key-auth_go_reg"] div[data-testid="stButton"] button,
div[class*="st-key-auth_go_login"] div[data-testid="stButton"] button {
    min-height: 56px !important;
    height: 56px !important;
    border-radius: 999px !important;
}
div[class*="st-key-auth_go_reg"] div[data-testid="stButton"] button p {
    font-size: 1.08rem !important;
    font-weight: 800 !important;
    color: #111827 !important;
}
div[class*="st-key-auth_go_login"] div[data-testid="stButton"] button {
    border: 1.5px solid #D1D5DB !important;
}
div[class*="st-key-auth_go_login"] div[data-testid="stButton"] button p {
    font-size: 1.08rem !important;
    font-weight: 700 !important;
    color: #111827 !important;
}
/* === HẾT PHẦN MÀN WELCOME === */

/* Tiêu đề Đăng nhập / Tạo tài khoản mới to rõ như Figma */
.auth-title {
    font-size: 1.78rem;
    font-weight: 900;
    color: #111827;
    margin: 4px 0 10px 0;
    letter-spacing: -0.02em;
    line-height: 1.2;
}
.auth-field-error {
    color: #DC2626;
    font-size: 0.8rem;
    font-weight: 600;
    margin-top: -4px;
    margin-bottom: 2px;
    padding-left: 4px;
    line-height: 1.3;
}
div[data-testid="stElementContainer"]:has(+ div[data-testid="stElementContainer"] .auth-field-error) div[data-baseweb="input"] {
    border-color: #EF4444 !important;
    background-color: #FEF2F2 !important;
}

/* Nhãn & Ô nhập liệu to rõ như Figma */
div[data-testid="stTextInput"] {
    width: 100% !important;
}
div[data-testid="stTextInput"] label {
    min-height: auto !important;
    margin-bottom: 5px !important;
}
div[data-testid="stTextInput"] label p {
    font-size: 0.94rem !important;
    font-weight: 800 !important;
    color: #111827 !important;
}
div[data-testid="stTextInput"] div[data-baseweb="input"] {
    background-color: #F9FAFB !important;
    border: 1.5px solid #E5E7EB !important;
    border-radius: 14px !important;
    min-height: 49px !important;
    height: 49px !important;
    box-shadow: none !important;
    width: 100% !important;
}
div[data-testid="stTextInput"] div[data-baseweb="input"]:focus-within {
    border-color: #9CE82B !important;
    background-color: #FFFFFF !important;
}
div[data-testid="stTextInput"] input {
    background-color: transparent !important;
    font-size: 0.95rem !important;
    font-weight: 600 !important;
    color: #111827 !important;
    padding-left: 42px !important;
    background-repeat: no-repeat !important;
    background-position: 14px center !important;
    background-size: 18px 18px !important;
}
div[data-testid="stTextInput"] input::placeholder {
    font-size: 0.92rem !important;
    color: #9CA3AF !important;
}
div[class*="st-key-auth_reg_name"] input {
    background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' fill='none' viewBox='0 0 24 24' stroke='%239CA3AF' stroke-width='1.8'%3E%3Cpath stroke-linecap='round' stroke-linejoin='round' d='M16 7a4 4 0 11-8 0 4 4 0 018 0zM12 14a7 7 0 00-7 7h14a7 7 0 00-7-7z'/%3E%3C/svg%3E") !important;
}
div[class*="st-key-auth_reg_dob"] input {
    background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' fill='none' viewBox='0 0 24 24' stroke='%239CA3AF' stroke-width='1.8'%3E%3Crect x='3' y='4' width='18' height='18' rx='2' ry='2'/%3E%3Cline x1='16' y1='2' x2='16' y2='6'/%3E%3Cline x1='8' y1='2' x2='8' y2='6'/%3E%3Cline x1='3' y1='10' x2='21' y2='10'/%3E%3C/svg%3E") !important;
}
div[class*="st-key-auth_reg_email"] input,
div[class*="st-key-auth_login_user"] input {
    background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' fill='none' viewBox='0 0 24 24' stroke='%239CA3AF' stroke-width='1.8'%3E%3Crect x='2' y='4' width='20' height='16' rx='2'/%3E%3Cpath d='m22 7-8.97 5.7a1.94 1.94 0 0 1-2.06 0L2 7'/%3E%3C/svg%3E") !important;
}
div[class*="st-key-auth_reg_pass"] input,
div[class*="st-key-auth_reg_confirm"] input,
div[class*="st-key-auth_login_pass"] input {
    background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' fill='none' viewBox='0 0 24 24' stroke='%239CA3AF' stroke-width='1.8'%3E%3Crect x='3' y='11' width='18' height='11' rx='2' ry='2'/%3E%3Cpath d='M7 11V7a5 5 0 0 1 10 0v4'/%3E%3C/svg%3E") !important;
}

/* Checkbox Ghi nhớ đăng nhập & Đồng ý điều khoản */
div[data-testid="stCheckbox"] label p {
    font-size: 0.9rem !important;
    font-weight: 600 !important;
    color: #374151 !important;
}

/* Nút chính màu xanh cốm */
div[data-testid="stButton"] button[kind="primary"] {
    background-color: #9CE82B !important;
    color: #111827 !important;
    border: none !important;
    border-radius: 999px !important;
    font-weight: 800 !important;
    font-size: 1.06rem !important;
    min-height: 54px !important;
    box-shadow: 0 4px 12px rgba(156, 232, 43, 0.28) !important;
}
div[data-testid="stButton"] button[kind="primary"] p {
    color: #111827 !important;
    font-size: 1.06rem !important;
    font-weight: 800 !important;
}
div[data-testid="stButton"] button[kind="secondary"] {
    background-color: #FFFFFF !important;
    color: #111827 !important;
    border: 1.5px solid #D1D5DB !important;
    border-radius: 999px !important;
    font-weight: 700 !important;
    font-size: 1.04rem !important;
    min-height: 52px !important;
}
div[data-testid="stButton"] button[kind="secondary"] p {
    color: #111827 !important;
    font-size: 1.04rem !important;
    font-weight: 700 !important;
}

/* Nút Back tròn */
div[class*="st-key-auth_back_btn"] div[data-testid="stButton"] button {
    width: 40px !important;
    height: 40px !important;
    min-height: 40px !important;
    border-radius: 999px !important;
    background-color: #F3F4F6 !important;
    border: none !important;
    color: #111827 !important;
    padding: 0 !important;
    display: flex !important;
    align-items: center !important;
    justify-content: center !important;
}
div[class*="st-key-auth_back_btn"] div[data-testid="stButton"] button p {
    font-size: 1.4rem !important;
    font-weight: 700 !important;
    line-height: 1 !important;
    margin: 0 !important;
}

/* Hàng Ghi nhớ đăng nhập & Quên mật khẩu */
div[data-testid="stHorizontalBlock"]:has(div[class*="st-key-auth_remember"]) {
    align-items: center !important;
}

/* Hàng chuyển đổi Chưa có tài khoản / Đã có tài khoản */
div[data-testid="stHorizontalBlock"]:has(div[class*="st-key-auth_switch_"]) {
    display: flex !important;
    flex-direction: row !important;
    align-items: center !important;
    justify-content: center !important;
    gap: 6px !important;
    margin-top: 4px !important;
}
div[data-testid="stHorizontalBlock"]:has(div[class*="st-key-auth_switch_"]) > div[data-testid="stColumn"] {
    width: auto !important;
    flex: 0 0 auto !important;
    display: flex !important;
    align-items: center !important;
}
div[data-testid="stHorizontalBlock"]:has(div[class*="st-key-auth_switch_"]) [data-testid="stVerticalBlock"],
div[data-testid="stHorizontalBlock"]:has(div[class*="st-key-auth_switch_"]) [data-testid="stElementContainer"],
div[data-testid="stHorizontalBlock"]:has(div[class*="st-key-auth_switch_"]) [data-testid="stMarkdown"],
div[data-testid="stHorizontalBlock"]:has(div[class*="st-key-auth_switch_"]) [data-testid="stButton"] {
    display: flex !important;
    align-items: center !important;
    margin: 0 !important;
    padding: 0 !important;
    height: 24px !important;
    min-height: 24px !important;
}
.auth-switch-label {
    font-size: 0.92rem;
    color: #6B7280;
    line-height: 24px;
    height: 24px;
    display: inline-flex;
    align-items: center;
    white-space: nowrap;
}
div[class*="st-key-auth_switch_"] div[data-testid="stButton"] button {
    background: transparent !important;
    border: none !important;
    box-shadow: none !important;
    min-height: 24px !important;
    height: 24px !important;
    padding: 0 !important;
    display: inline-flex !important;
    align-items: center !important;
}
div[class*="st-key-auth_switch_"] div[data-testid="stButton"] button p {
    color: #111827 !important;
    font-size: 0.92rem !important;
    font-weight: 800 !important;
    margin: 0 !important;
    line-height: 24px !important;
    height: 24px !important;
    display: inline-flex !important;
    align-items: center !important;
    white-space: nowrap !important;
}
</style>
"""


def render_auth(state: dict[str, Any]) -> dict[str, Any] | None:
    if st.session_state.get(AUTH_USER_KEY):
        return st.session_state[AUTH_USER_KEY]

    with st.container(key="auth_root_container"):
        st.markdown(_AUTH_UI_CSS, unsafe_allow_html=True)
        st.session_state.setdefault("auth_screen", "welcome")
        screen = st.session_state["auth_screen"]

        if screen == "welcome":
            bg_uri = _load_welcome_bg_data_uri()
            if bg_uri:
                st.markdown(
                    f"""
                    <div class="auth-hero-banner" style="background-image: url('{bg_uri}');"></div>
                    <div class="auth-sheet-cap"></div>
                    """,
                    unsafe_allow_html=True,
                )
            else:
                st.markdown(
                    """
                    <div class="auth-hero-banner" style="background-image: linear-gradient(160deg, #0F172A 0%, #1E293B 60%, #365314 100%);">
                        <div class="auth-hero-sub">Welcome to</div>
                        <div class="auth-hero-main">Smart E-mobility Hub</div>
                    </div>
                    <div class="auth-sheet-cap"></div>
                    """,
                    unsafe_allow_html=True,
                )

            st.markdown(
                '<div class="auth-welcome-caption">Đăng nhập hoặc đăng ký để tiếp tục</div>',
                unsafe_allow_html=True,
            )
            if st.button("Tạo tài khoản mới", type="primary", use_container_width=True, key="auth_go_reg"):
                st.session_state["auth_reg_submitted"] = False
                st.session_state["auth_screen"] = "register"
                st.rerun()
            if st.button("Đã có tài khoản", use_container_width=True, key="auth_go_login"):
                st.session_state["auth_login_submitted"] = False
                st.session_state["auth_screen"] = "login"
                st.rerun()
            return None

        top_spacer = 28 if screen == "login" else 10
        st.markdown(f"<div style='height:{top_spacer}px;'></div>", unsafe_allow_html=True)
        if st.button("‹", key="auth_back_btn"):
            st.session_state["auth_reg_submitted"] = False
            st.session_state["auth_login_submitted"] = False
            st.session_state["auth_screen"] = "welcome"
            st.rerun()

        if screen == "login":
            st.markdown('<div class="auth-title">Đăng nhập</div>', unsafe_allow_html=True)
            login_submitted = st.session_state.get("auth_login_submitted", False)
            seeded_usernames = {u["username"].lower() for u in _DEFAULT_USERS}

            email = st.text_input("Email", placeholder="yourname@email.com", key="auth_login_user")
            email_clean = email.strip().lower()
            email_err: str | None = None
            if email_clean:
                if email_clean not in seeded_usernames and not _is_valid_email(email_clean):
                    email_err = "Email không đúng định dạng (ví dụ: yourname@email.com)."
            elif login_submitted:
                email_err = "Vui lòng nhập email."
            _render_field_error(email_err)

            password = st.text_input("Mật khẩu", placeholder="Nhập mật khẩu của bạn", type="password", key="auth_login_pass")
            pass_err: str | None = None
            if not password.strip() and login_submitted:
                pass_err = "Vui lòng nhập mật khẩu."
            _render_field_error(pass_err)

            c1, c2 = st.columns([1.25, 1])
            c1.checkbox("Ghi nhớ đăng nhập", value=False, key="auth_remember")
            c2.markdown(
                '<div style="text-align:right;font-size:0.9rem;font-weight:800;color:#111827;white-space:nowrap;">Quên mật khẩu?</div>',
                unsafe_allow_html=True,
            )

            st.markdown("<div style='height:18px;'></div>", unsafe_allow_html=True)
            if st.button("Đăng nhập", type="primary", use_container_width=True, key="auth_submit_login"):
                st.session_state["auth_login_submitted"] = True
                if email_err or not email_clean or not password.strip():
                    st.rerun()
                ok, msg, user_obj = sign_in(state, email_clean, password)
                if ok and user_obj:
                    st.session_state["auth_login_submitted"] = False
                    st.session_state[AUTH_USER_KEY] = user_obj
                    st.rerun()
                else:
                    _render_field_error(msg)

            sw1, sw2 = st.columns([1, 1])
            sw1.markdown('<span class="auth-switch-label">Chưa có tài khoản?</span>', unsafe_allow_html=True)
            if sw2.button("Đăng ký", key="auth_switch_to_reg"):
                st.session_state["auth_reg_submitted"] = False
                st.session_state["auth_screen"] = "register"
                st.rerun()

        else:
            st.markdown('<div class="auth-title">Tạo tài khoản mới</div>', unsafe_allow_html=True)
            reg_submitted = st.session_state.get("auth_reg_submitted", False)
            users = _ensure_users(state)

            fullname = st.text_input("Họ và tên", placeholder="Nguyễn Văn A", key="auth_reg_name")
            name_err: str | None = None
            if not fullname.strip() and reg_submitted:
                name_err = "Vui lòng nhập họ và tên."
            _render_field_error(name_err)

            dob = st.text_input("Ngày sinh", placeholder="DD/MM/YYYY", key="auth_reg_dob")
            dob_err: str | None = None
            if dob.strip():
                dob_err = _validate_dob(dob)
            elif reg_submitted:
                dob_err = "Vui lòng nhập ngày sinh (DD/MM/YYYY)."
            _render_field_error(dob_err)

            email = st.text_input("Email", placeholder="yourname@email.com", key="auth_reg_email")
            email_clean = email.strip().lower()
            email_err = None
            if email_clean:
                if not _is_valid_email(email_clean):
                    email_err = "Email không đúng định dạng (ví dụ: yourname@email.com)."
                elif any(u["username"].lower() == email_clean for u in users):
                    email_err = "Email đã tồn tại. Vui lòng sử dụng email khác."
            elif reg_submitted:
                email_err = "Vui lòng nhập email."
            _render_field_error(email_err)

            password = st.text_input("Mật khẩu", placeholder="Tối thiểu 8 ký tự", type="password", key="auth_reg_pass")
            pass_clean = password.strip()
            pass_err = None
            if pass_clean:
                if len(pass_clean) < 8:
                    pass_err = "Mật khẩu phải có ít nhất 8 ký tự."
            elif reg_submitted:
                pass_err = "Vui lòng nhập mật khẩu."
            _render_field_error(pass_err)

            confirm_pass = st.text_input("Xác nhận mật khẩu", placeholder="Nhập lại mật khẩu", type="password", key="auth_reg_confirm")
            confirm_clean = confirm_pass.strip()
            confirm_err: str | None = None
            if confirm_clean:
                if confirm_clean != pass_clean:
                    confirm_err = "Mật khẩu xác nhận không khớp."
            elif reg_submitted:
                confirm_err = "Vui lòng nhập lại mật khẩu xác nhận."
            _render_field_error(confirm_err)

            agreed = st.checkbox("Tôi đồng ý với các **Điều khoản & Quy định**", value=False, key="auth_reg_agree")
            agree_err = "Vui lòng đồng ý với các Điều khoản & Quy định." if (reg_submitted and not agreed) else None
            _render_field_error(agree_err)

            st.markdown("<div style='height:8px;'></div>", unsafe_allow_html=True)
            if st.button("Tạo tài khoản", type="primary", use_container_width=True, key="auth_submit_reg"):
                st.session_state["auth_reg_submitted"] = True
                has_errors = any([
                    not fullname.strip(),
                    not dob.strip() or dob_err is not None,
                    not email_clean or email_err is not None,
                    not pass_clean or pass_err is not None,
                    not confirm_clean or confirm_err is not None,
                    not agreed,
                ])
                if has_errors:
                    st.rerun()
                else:
                    ok, msg, user_obj = sign_up(
                        state=state,
                        username=email_clean,
                        password=pass_clean,
                        confirm_password=confirm_clean,
                        display_name=fullname.strip(),
                        role=ROLE_STUDENT,
                        dob=dob.strip(),
                    )
                    if ok and user_obj:
                        st.session_state["auth_reg_submitted"] = False
                        st.session_state[AUTH_USER_KEY] = user_obj
                        st.rerun()
                    else:
                        _render_field_error(msg)

            sw1, sw2 = st.columns([1, 1])
            sw1.markdown('<span class="auth-switch-label">Đã có tài khoản?</span>', unsafe_allow_html=True)
            if sw2.button("Đăng nhập", key="auth_switch_to_login"):
                st.session_state["auth_login_submitted"] = False
                st.session_state["auth_screen"] = "login"
                st.rerun()

        # === [TEMP] NÚT ĐĂNG NHẬP DEMO (XÓA SAU KHI HOÀN THIỆN UI) ===
        st.markdown(
            """
            <style>
            div[class*="st-key-temp_demo_login"] div[data-testid="stButton"] button {
                min-height: 32px !important;
                height: 32px !important;
                padding: 0 12px !important;
                border-radius: 999px !important;
                background-color: #F3F4F6 !important;
                border: 1px solid #E5E7EB !important;
                box-shadow: none !important;
                white-space: nowrap !important;
            }
            div[class*="st-key-temp_demo_login"] div[data-testid="stButton"] button p {
                font-size: 0.78rem !important;
                font-weight: 700 !important;
                color: #4B5563 !important;
                white-space: nowrap !important;
            }
            </style>
            """,
            unsafe_allow_html=True,
        )
        _, _col_demo = st.columns([2.2, 1.8])
        with _col_demo:
            if st.button("⚡ Demo", key="temp_demo_login", use_container_width=True, help="Đăng nhập nhanh để test UI"):
                users = _ensure_users(state)
                student = next((u for u in users if u.get("role") == ROLE_STUDENT), _DEFAULT_USERS[0])
                st.session_state[AUTH_USER_KEY] = {
                    "user_id": student["user_id"],
                    "username": student["username"],
                    "role": student["role"],
                    "display_name": student["display_name"],
                    "dob": student.get("dob", "01/01/2006"),
                }
                st.rerun()
        # === [END TEMP] ===

    return None


def render_demo_role_selector() -> dict[str, str]:
    """Backward-compatible entry point for app.py.

    Stops page rendering until the user signs in, then returns ``current_user``.
    """
    user = render_auth(get_state())
    if user is None:
        st.stop()
    return user