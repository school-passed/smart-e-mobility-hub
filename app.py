"""Entry point for the Smart E-Mobility Hub MVP."""

import streamlit as st

from shared.auth import render_auth
from shared.state import get_state
from modules.sub01.ui import render as render_sub01
from modules.sub02.ui import render as render_sub02
from modules.sub03.ui import render as render_sub03
from modules.sub04.ui import render as render_sub04
from modules.sub05.ui import render as render_sub05
from modules.sub06.ui import render as render_sub06


st.set_page_config(
    page_title="Smart E-Mobility Hub",
    page_icon="🔋",
    layout="wide",
)

st.markdown(
    """
    <style>
    /* 1. Khóa thanh cuộn của trang nền trình duyệt bên ngoài */
    [data-testid="stAppViewContainer"],
    section.main {
        overflow: hidden !important;
        height: 100vh !important;
    }

    /* 2. Cố định chiều cao khung điện thoại và chỉ cho cuộn bên trong */
    [data-testid="stMainBlockContainer"],
    .block-container {
        max-width: 393px !important;
        height: 844px !important;
        max-height: calc(100vh - 24px) !important;
        margin: 12px auto !important;
        padding: 20px 18px 0 18px !important;
        overflow-y: auto !important;
        overflow-x: hidden !important;
        border: 5px solid #1e293b;
        border-radius: 36px;
        background: #ffffff;
        box-shadow: 0 22px 50px rgba(15, 23, 42, 0.18);
        display: flex !important;
        flex-direction: column !important;
    }

    /* Đảm bảo khối nội dung bên trong giãn đủ chiều cao khung */
    [data-testid="stMainBlockContainer"] > div[data-testid="stVerticalBlock"] {
        min-height: 100%;
        display: flex;
        flex-direction: column;
    }

    /* 3. Ghim cố định thanh menu nằm ngay sau thẻ .bottom-nav-anchor */
    div[data-testid="stElementContainer"]:has(.bottom-nav-anchor) + div[data-testid="stElementContainer"],
    div.element-container:has(.bottom-nav-anchor) + div.element-container {
        position: sticky !important;
        bottom: 0 !important;
        z-index: 999 !important;
        margin-top: auto !important;
        margin-left: -18px !important;
        margin-right: -18px !important;
        padding: 10px 14px 14px 14px !important;
        background: #ffffff !important;
        border-top: 1px solid #e2e8f0 !important;
        box-shadow: 0 -4px 12px rgba(15, 23, 42, 0.05);
    }

    /* Ẩn thanh cuộn mặc định cho giống giao diện app điện thoại */
    [data-testid="stMainBlockContainer"]::-webkit-scrollbar {
        width: 0px;
        display: none;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

state = get_state()
current_user = render_auth(state)
if current_user is None:
    st.stop()
role = current_user["role"]

st.sidebar.divider()
st.sidebar.caption(f"Người dùng: {current_user['display_name']}")

role_pages = {
    "Student": {
        "overview": "Tổng quan",
        "discovery": "Tìm kiếm & đặt xe",
        "trip": "Nhận xe & trả xe",
        "parking": "Đỗ xe & yêu cầu sạc",
    },
    "Private EV Student": {
        "overview": "Tổng quan",
        "parking": "Đỗ xe & yêu cầu sạc",
    },
    "Operator": {
        "overview": "Tổng quan",
        "charging": "Quản lý sạc",
        "network": "Vận hành mạng lưới",
        "simulation": "Mô phỏng What-if",
    },
}

valid_pages = list(role_pages[role])

# Nhận điều hướng từ các module con (sub01 / sub02 / sub03)
pending_page = st.session_state.pop("_pending_nav_page", None) or st.session_state.pop("nav_redirect", None)
if pending_page in valid_pages:
    st.session_state["nav_page"] = pending_page
elif pending_page in role_pages[role].values():
    for k, label in role_pages[role].items():
        if label == pending_page:
            st.session_state["nav_page"] = k
            break
elif st.session_state.get("nav_page") not in valid_pages:
    st.session_state["nav_page"] = valid_pages[0]

uid = str(current_user.get("user_id") or current_user.get("id") or "STU-001")
has_active_rsv = False
for r in reversed(state.get("reservations", [])):
    owner = str(r.get("student_id") or r.get("user_id") or "")
    if owner == uid and str(r.get("status") or "").upper() in ("ACTIVE", "RESERVED", "CONFIRMED"):
        has_active_rsv = True
        rid = str(r.get("reservation_id") or r.get("id") or "")
        st.session_state["sub02_reservation_id"] = rid
        st.session_state["sub02_vehicle_id"] = str(r.get("vehicle_id") or "")
        if st.session_state.get("_sub02_prefilled_rid") != rid:
            st.session_state["sub02_prefill_code"] = str(r.get("pickup_code") or "")
            st.session_state["_sub02_prefilled_rid"] = rid
        break

if not has_active_rsv:
    st.session_state.pop("_sub02_prefilled_rid", None)
    st.session_state.pop("sub02_reservation_id", None)
    st.session_state.pop("sub02_vehicle_id", None)

page = st.sidebar.radio(
    "Chức năng",
    valid_pages,
    format_func=lambda k: role_pages[role][k],
    key="nav_page",
)

# Reset về màn hình gốc của module nếu người dùng đổi tab từ sidebar
prev_page = st.session_state.get("_last_rendered_page")
if prev_page != page:
    if page == "discovery" and not pending_page:
        st.session_state["sub01_screen"] = "explore"
    elif page == "parking" and not pending_page:
        st.session_state["sub03_screen"] = "hub_select"
    elif page == "trip" and not pending_page:
        st.session_state.pop("sub02_screen", None)
    st.session_state["_last_rendered_page"] = page

if page == "overview":
    st.title("Smart E-Mobility Hub")
    st.write("Electric Mobility Coordination System for the VNU-HCM Urban Area")
    st.info(
        "Đây là một MVP tích hợp: các nghiệp vụ chia sẻ cùng dữ liệu demo. "
        "Dữ liệu chỉ lưu trong bộ nhớ và sẽ reset khi khởi động lại ứng dụng."
    )
    hubs = state["hubs"]
    vehicles = state["vehicles"]
    parking = state["parking_spaces"]
    charging = state["charging_points"]
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Mobility Hubs", len(hubs))
    c2.metric("Shared vehicles", len(vehicles))
    c3.metric("Parking spaces", len(parking))
    c4.metric("Charging points", len(charging))
    st.subheader("Hub overview")
    st.dataframe(
        [
            {
                "Hub": h["name"],
                "Available vehicles": sum(
                    1 for v in vehicles
                    if v["hub_id"] == h["hub_id"] and v["status"] == "AVAILABLE"
                ),
                "Available parking": sum(
                    1 for p in parking
                    if p["hub_id"] == h["hub_id"] and p["status"] == "AVAILABLE"
                ),
                "Available charging points": sum(
                    1 for cp in charging
                    if cp["hub_id"] == h["hub_id"] and cp["status"] == "AVAILABLE"
                ),
            }
            for h in hubs
        ],
        use_container_width=True,
        hide_index=True,
    )
elif page == "discovery":
    render_sub01(state, current_user)
elif page == "trip":
    render_sub02(state, current_user)
elif page == "parking":
    render_sub03(state, current_user)
elif page == "charging":
    render_sub04(state, current_user)
elif page == "network":
    render_sub05(state, current_user)
elif page == "simulation":
    render_sub06(state, current_user)