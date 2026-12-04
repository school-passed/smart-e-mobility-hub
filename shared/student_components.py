from __future__ import annotations

from datetime import datetime, timedelta, timezone
import inspect
import math
from typing import Any

import streamlit as st

FIGMA_HUB_LABELS: dict[str, str] = {
    "HUB-01": "Trạm Ga Metro ĐHQG",
    "HUB-02": "Trạm KTX Khu A",
    "HUB-03": "Trạm ĐH Bách Khoa (CS2)",
    "HUB-04": "Trạm KTX Khu B",
    "HUB-05": "Nhà Điều hành ĐHQG",
}

FIGMA_HUB_SHORT: dict[str, str] = {
    "HUB-01": "Ga Metro ĐHQG",
    "HUB-02": "KTX Khu A",
    "HUB-03": "ĐH Bách Khoa (CS2)",
    "HUB-04": "KTX Khu B",
    "HUB-05": "Nhà Điều hành ĐHQG",
}

_HUB_ALIAS: dict[str, str] = {
    "Metro Station": "Trạm Ga Metro ĐHQG",
    "Dormitory Zone": "Trạm KTX Khu A",
    "Engineering Faculty": "Trạm ĐH Bách Khoa (CS2)",
    "Science Library": "Trạm KTX Khu B",
    "Central Admin": "Nhà Điều hành ĐHQG",
}

_VN_TZ = timezone(timedelta(hours=7))


def _now_iso() -> str:
    return datetime.now(_VN_TZ).isoformat(timespec="seconds")


def _parse_iso(ts: str | None) -> datetime | None:
    if not ts:
        return None
    try:
        cleaned = str(ts).replace("Z", "+00:00")
        dt = datetime.fromisoformat(cleaned)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=_VN_TZ)
        return dt
    except Exception:
        return None


def _format_hhmm(ts: str | None, fallback_offset_min: int = 0) -> str:
    dt = _parse_iso(ts)
    if dt:
        return dt.astimezone(_VN_TZ).strftime("%H:%M")
    return (datetime.now(_VN_TZ) - timedelta(minutes=fallback_offset_min)).strftime("%H:%M")


def _to_int(val: Any, default: int = 0) -> int:
    try:
        return int(round(float(val)))
    except Exception:
        return default


def _hub_name_full(state: dict[str, Any], hid: str | None) -> str:
    if not hid:
        return "Chưa xác định"
    if hid in FIGMA_HUB_LABELS:
        return FIGMA_HUB_LABELS[hid]
    for h in state.get("hubs", []):
        if str(h.get("hub_id") or h.get("id") or "") == hid:
            raw = str(h.get("name") or h.get("hub_name") or hid)
            return _HUB_ALIAS.get(raw, raw)
    return str(hid)


def _hub_name_short(state: dict[str, Any], hid: str | None) -> str:
    if not hid:
        return "Chưa xác định"
    if hid in FIGMA_HUB_SHORT:
        return FIGMA_HUB_SHORT[hid]
    full = _hub_name_full(state, hid)
    return full.replace("Trạm ", "")


def _user_id(user: dict[str, Any]) -> str:
    return str(user.get("user_id") or user.get("id") or "STU-001")


def _full_name(user: dict[str, Any]) -> str:
    return str(user.get("display_name") or user.get("name") or user.get("full_name") or "Nguyễn Văn A")


def _user_email(user: dict[str, Any]) -> str:
    raw = str(user.get("username") or user.get("email") or "2410xxx@hcmut.edu.vn")
    return raw if "@" in raw else "2410xxx@hcmut.edu.vn"


def _user_dob(user: dict[str, Any]) -> str:
    return str(user.get("dob") or "01/01/2006")


def _user_initials(full_name: str) -> str:
    parts = [p for p in full_name.strip().split() if p]
    if len(parts) >= 2:
        return (parts[0][0] + parts[-1][0]).upper()
    return (full_name[:2] if full_name else "NA").upper()


def _canonical_vtype(raw: Any, vid: str = "") -> str:
    s = str(raw or "").strip().upper().replace("-", "_").replace(" ", "_")
    if any(k in s for k in ("BIKE", "DAP", "ĐẠP", "BICYCLE")):
        return "E_BIKE"
    if any(k in s for k in ("SCOOTER", "MAY", "MÁY", "MOTO", "MOPED")):
        return "E_SCOOTER"
    if vid.strip().upper().startswith("EB"):
        return "E_BIKE"
    if vid.strip().upper().startswith(("EV", "ES")):
        return "E_SCOOTER"
    return s


def _vtype_label(vtype: Any, vid: str = "") -> str:
    return "Xe đạp điện" if _canonical_vtype(vtype, vid=vid) == "E_BIKE" else "Xe máy điện"


def _spaced_code(code: Any) -> str:
    raw = "".join(ch for ch in str(code or "------") if not ch.isspace())
    return " ".join(list(raw))


def _elapsed_minutes(started_at: str | None) -> int:
    dt = _parse_iso(started_at)
    if not dt:
        return 1
    diff = (datetime.now(_VN_TZ) - dt.astimezone(_VN_TZ)).total_seconds() / 60.0
    return max(1, int(math.ceil(diff)))


def _format_vnd(amount: int | float, suffix: str = "đ") -> str:
    return f"{int(round(amount)):,}".replace(",", ".") + suffix


def _cancel_vehicle_reservation_shared(state: dict[str, Any], user: dict[str, Any], rsv: dict[str, Any]) -> tuple[bool, str]:
    rid = str(rsv.get("reservation_id") or rsv.get("id") or "")
    uid = _user_id(user)
    actor = _full_name(user)

    try:
        import modules.sub01.service as svc01

        fn = getattr(svc01, "cancel_reservation", None)
        if callable(fn):
            sig = inspect.signature(fn)
            params = sig.parameters
            param_names = list(params.keys())
            owner = str(rsv.get("student_id") or rsv.get("user_id") or uid)
            args = [owner, rid] if (param_names and param_names[0] in ("student_id", "user_id", "mssv")) else [state, rid]
            kwargs: dict[str, Any] = {}
            if "student_id" in params and param_names[0] != "student_id":
                kwargs["student_id"] = owner
            elif "user_id" in params and param_names[0] != "user_id":
                kwargs["user_id"] = owner
            if "actor" in params:
                kwargs["actor"] = actor
            fn(*args, **kwargs)
    except Exception:
        pass

    rsv["status"] = "CANCELLED"
    vid = str(rsv.get("vehicle_id") or "")
    if vid:
        for v in state.get("vehicles", []):
            if str(v.get("vehicle_id") or v.get("id") or "") == vid and str(v.get("status") or "").upper() == "RESERVED":
                v["status"] = "AVAILABLE"
                break

    for k in ("sub01_guard_rsv", "sub01_last_rsv", "_sub02_prefilled_rid", "sub02_code_input"):
        st.session_state.pop(k, None)
    return True, "Đã hủy phiếu giữ xe."


def _release_sub03_resource(state: dict[str, Any], booking: dict[str, Any]) -> None:
    raw_id = booking.get("raw_id")
    if booking.get("kind") == "PARKING":
        for p in state.get("parking_spaces", []):
            if str(p.get("space_id") or p.get("id")) == raw_id:
                p["status"] = "AVAILABLE"
                p.pop("occupied_by", None)
                break
    else:
        for c in state.get("charging_points", []):
            if str(c.get("point_id") or c.get("charger_id") or c.get("id")) == raw_id:
                c["status"] = "AVAILABLE"
                break


_SHARED_COMPONENTS_CSS = """
<style>
.shared-mine-card {
    background: #FFFFFF;
    border: 1px solid #ECEEF2;
    border-radius: 22px;
    padding: 16px;
    margin-bottom: 10px;
    box-shadow: 0 3px 14px rgba(15, 23, 42, 0.03);
}
.shared-mine-card-active {
    background: #FFFFFF;
    border: 2px solid #9CE82B;
    border-radius: 22px;
    padding: 16px;
    margin-bottom: 10px;
    box-shadow: 0 4px 16px rgba(156, 232, 43, 0.14);
}
div[class*="st-key-shared_mine_primary_"] div[data-testid="stButton"] button {
    background-color: #9CE82B !important;
    color: #111827 !important;
    border: none !important;
    border-radius: 999px !important;
    min-height: 45px !important;
    height: 45px !important;
    box-shadow: 0 3px 10px rgba(156, 232, 43, 0.25) !important;
}
div[class*="st-key-shared_mine_primary_"] div[data-testid="stButton"] button p {
    color: #111827 !important;
    font-weight: 800 !important;
    font-size: 0.84rem !important;
}
div[class*="st-key-shared_mine_danger_"] div[data-testid="stButton"] button {
    background-color: #FFF1F2 !important;
    border: none !important;
    border-radius: 999px !important;
    min-height: 42px !important;
    height: 42px !important;
    box-shadow: none !important;
}
div[class*="st-key-shared_mine_danger_"] div[data-testid="stButton"] button:hover {
    background-color: #FFE4E6 !important;
}
div[class*="st-key-shared_mine_danger_"] div[data-testid="stButton"] button p {
    color: #E11D48 !important;
    font-weight: 800 !important;
    font-size: 0.82rem !important;
}
div[class*="st-key-shared_profile_logout_"] div[data-testid="stButton"] button {
    background-color: #FFF1F2 !important;
    border: 1px solid #FECDD3 !important;
    border-radius: 999px !important;
    min-height: 44px !important;
    height: 44px !important;
    box-shadow: none !important;
}
div[class*="st-key-shared_profile_logout_"] div[data-testid="stButton"] button:hover {
    background-color: #FFE4E6 !important;
}
div[class*="st-key-shared_profile_logout_"] div[data-testid="stButton"] button p {
    color: #E11D48 !important;
    font-size: 0.84rem !important;
    font-weight: 800 !important;
    display: inline-flex !important;
    align-items: center !important;
    justify-content: center !important;
    gap: 6px !important;
    margin: 0 !important;
}
div[class*="st-key-shared_profile_logout_"] div[data-testid="stButton"] button p::before {
    content: "" !important;
    display: inline-block !important;
    width: 16px !important;
    height: 16px !important;
    background-repeat: no-repeat !important;
    background-position: center !important;
    background-size: contain !important;
    background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' fill='none' viewBox='0 0 24 24' stroke='%23E11D48' stroke-width='2' stroke-linecap='round' stroke-linejoin='round'%3E%3Cpath d='M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4'/%3E%3Cpolyline points='16 17 21 12 16 7'/%3E%3Cline x1='21' y1='12' x2='9' y2='12'/%3E%3C/svg%3E") !important;
}
</style>
"""


def render_shared_mine(state: dict[str, Any], user: dict[str, Any], prefix: str = "sub01") -> None:
    """Màn hình 'Của tôi' đồng bộ toàn hệ thống (Xe đang đặt, Chuyến đi, Chỗ đỗ & Sạc)."""
    st.markdown(_SHARED_COMPONENTS_CSS, unsafe_allow_html=True)
    uid = _user_id(user)

    st.markdown(
        "<div style='font-size:20.5px; font-weight:900; color:#111827; line-height:1.35; margin-bottom:10px;'>Đặt chỗ &amp; Chuyến đi</div>",
        unsafe_allow_html=True,
    )

    active_rentals = [
        t
        for t in (state.get("rentals", []) + state.get("trips", []))
        if str(t.get("student_id") or t.get("user_id") or "") == uid
        and str(t.get("status") or "").upper() in ("ACTIVE", "IN_PROGRESS", "ONGOING", "IN_USE", "STARTED", "OPEN")
    ]

    active_rsvs = [
        r
        for r in reversed(state.get("reservations", []))
        if str(r.get("student_id") or r.get("user_id") or "") == uid
        and str(r.get("status") or "").upper() in ("ACTIVE", "RESERVED", "CONFIRMED", "PENDING")
    ]

    sub03_all = [
        b for b in reversed(state.get("sub03_bookings", [])) if str(b.get("student_id") or "") == uid
    ]
    sub03_checked_in = [b for b in sub03_all if b.get("status") == "ACTIVE" and b.get("checked_in")]
    sub03_reserved = [b for b in sub03_all if b.get("status") == "ACTIVE" and not b.get("checked_in")]
    sub03_past = [b for b in sub03_all if b.get("status") != "ACTIVE"]

    has_any = bool(active_rentals or active_rsvs or sub03_checked_in or sub03_reserved or sub03_past)

    if not has_any:
        st.markdown(
            '<div style="background:#F8FAFC; border:1px solid #F1F5F9; border-radius:20px; padding:28px 18px; text-align:center; margin-top:8px;">'
            '<div style="font-size:15px; font-weight:800; color:#111827;">Chưa có đặt chỗ hoặc chuyến đi nào</div>'
            '<div style="font-size:12.5px; color:#6B7280; margin-top:6px; line-height:1.5;">Chọn <b>Khám phá</b> để đặt xe hoặc <b>Đỗ &amp; Sạc</b> để giữ chỗ đỗ và trụ sạc.</div>'
            '</div>',
            unsafe_allow_html=True,
        )
        st.markdown("<div style='height:10px;'></div>", unsafe_allow_html=True)
        if st.button("Tìm & đặt xe ngay", key=f"shared_mine_primary_go_explore_{prefix}", use_container_width=True):
            st.session_state["sub01_screen"] = "explore"
            st.session_state["_pending_nav_page"] = "discovery"
            st.rerun()
        return

    copy_svg = (
        '<svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="#4B5563" '
        'stroke-width="2" stroke-linecap="round" stroke-linejoin="round">'
        '<rect x="9" y="9" width="13" height="13" rx="2" ry="2"/>'
        '<path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/></svg>'
    )

    # 1. CHUYẾN ĐI XE ĐANG DIỄN RA
    for idx, trip in enumerate(active_rentals):
        tid = str(trip.get("rental_id") or trip.get("trip_id") or f"RNT-{idx + 1}")
        vid = str(trip.get("vehicle_id") or "EB-014")
        vtype = trip.get("vehicle_type")
        vlabel = _vtype_label(vtype, vid=vid)
        start_hub = _hub_name_full(state, str(trip.get("start_hub_id") or trip.get("hub_id") or ""))
        started_at = str(trip.get("started_at") or trip.get("start_time") or "")
        started_hhmm = _format_hhmm(started_at, fallback_offset_min=1)
        mins = _to_int(trip.get("duration_min"), _elapsed_minutes(started_at))
        unit = 2000 if _canonical_vtype(vtype, vid=vid) == "E_BIKE" else 5000
        est_cost = _format_vnd(max(1, math.ceil(mins / 15)) * unit)
        dist_txt = f"{max(0.3, round(mins * 0.15, 1)):.1f} km"

        bat_pct = _to_int(trip.get("start_battery"), 88)
        for v in state.get("vehicles", []):
            if str(v.get("vehicle_id") or v.get("id") or "") == vid:
                bat_pct = _to_int(v.get("battery", v.get("battery_pct", bat_pct)), bat_pct)
                break

        bike_svg = (
            '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="#15803D" '
            'stroke-width="2" stroke-linecap="round" stroke-linejoin="round">'
            '<circle cx="5.5" cy="17.5" r="3.5"/><circle cx="18.5" cy="17.5" r="3.5"/>'
            '<path d="M15 6a1 1 0 1 0 0-2 1 1 0 0 0 0 2zm-3 11.5V14l-3-3 4-3 2 3h2"/></svg>'
        )

        st.markdown(
            f'<div class="shared-mine-card-active">'
            f'<div style="display:flex; justify-content:space-between; align-items:center;">'
            f'<span style="font-size:11px; font-weight:800; color:#15803D; letter-spacing:0.3px;">● CHUYẾN ĐI ĐANG DIỄN RA</span>'
            f'<span style="background:#DCFCE7; color:#15803D; font-size:11px; font-weight:800; padding:3px 9px; border-radius:999px;">{bat_pct}% Pin</span>'
            f'</div>'
            f'<div style="display:flex; align-items:center; gap:11px; margin-top:10px;">'
            f'<div style="width:40px; height:40px; border-radius:12px; background:#F0FDF4; display:flex; align-items:center; justify-content:center; flex-shrink:0;">{bike_svg}</div>'
            f'<div>'
            f'<div style="font-size:15px; font-weight:800; color:#111827;">{vlabel} · {vid}</div>'
            f'<div style="font-size:11.5px; font-weight:600; color:#6B7280; margin-top:2px;">Xuất phát: <b>{start_hub}</b> ({started_hhmm})</div>'
            f'</div>'
            f'</div>'
            f'<div style="display:grid; grid-template-columns:repeat(3, 1fr); gap:7px; margin-top:12px;">'
            f'<div style="background:#F8FAFC; border-radius:11px; padding:8px 4px; text-align:center;">'
            f'<div style="font-size:9.5px; font-weight:800; color:#9CA3AF;">THỜI LƯỢNG</div>'
            f'<div style="font-size:13px; font-weight:800; color:#111827; margin-top:2px;">{mins} phút</div>'
            f'</div>'
            f'<div style="background:#F8FAFC; border-radius:11px; padding:8px 4px; text-align:center;">'
            f'<div style="font-size:9.5px; font-weight:800; color:#9CA3AF;">QUÃNG ĐƯỜNG</div>'
            f'<div style="font-size:13px; font-weight:800; color:#111827; margin-top:2px;">{dist_txt}</div>'
            f'</div>'
            f'<div style="background:#F8FAFC; border-radius:11px; padding:8px 4px; text-align:center;">'
            f'<div style="font-size:9.5px; font-weight:800; color:#9CA3AF;">TẠM TÍNH</div>'
            f'<div style="font-size:13px; font-weight:800; color:#15803D; margin-top:2px;">{est_cost}</div>'
            f'</div>'
            f'</div>'
            f'</div>',
            unsafe_allow_html=True,
        )
        if st.button("Thực hiện trả xe tại trạm  →", key=f"shared_mine_primary_ret_{prefix}_{tid}_{idx}", use_container_width=True):
            st.session_state["sub02_screen"] = "return"
            st.session_state["_pending_nav_page"] = "trip"
            st.rerun()

    # 2. PHIẾU ĐẶT GIỮ XE (SUB-01)
    for idx, rsv in enumerate(active_rsvs):
        rid = str(rsv.get("reservation_id") or rsv.get("id") or f"RSV-{idx + 1}")
        hub_name = _hub_name_full(state, str(rsv.get("hub_id") or ""))
        canon_t = _canonical_vtype(rsv.get("vehicle_type"), vid=str(rsv.get("vehicle_id") or ""))
        vlabel = "Xe đạp điện" if canon_t == "E_BIKE" else "Xe máy điện"
        pickup_code = str(rsv.get("pickup_code") or "------")
        expires_raw = str(rsv.get("expires_at") or "")
        expires_hhmm = expires_raw[11:16] if len(expires_raw) >= 16 else expires_raw
        deadline_txt = f"{expires_hhmm} hôm nay" if expires_hhmm else "Trong 15 phút"

        veh_badge_svg = (
            '<svg width="19" height="19" viewBox="0 0 24 24" fill="none" stroke="#4B5563" '
            'stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">'
            '<circle cx="5.5" cy="17.5" r="3"/><circle cx="18.5" cy="17.5" r="3"/>'
            '<circle cx="14.5" cy="5.5" r="1.5" fill="#4B5563" stroke="none"/>'
            '<path d="M12 17.5V14l-3-3 4-3 2 3h3"/><path d="M9.5 14 7 17.5"/></svg>'
            if canon_t == "E_BIKE"
            else '<svg width="19" height="19" viewBox="0 0 24 24" fill="none" stroke="#9A7B0C" '
            'stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">'
            '<circle cx="6" cy="17.5" r="2.8"/><circle cx="18.5" cy="17.5" r="2.8"/>'
            '<path d="M8.8 17.5h6.9"/><path d="M4.5 15c.6-2 2.2-3 4-3H11l1.2 3.5"/>'
            '<path d="M14.5 6.5h2.2l1.8 8.2"/><path d="M13.5 6.5h2"/><path d="M6.2 12h4.2"/></svg>'
        )

        st.markdown(
            f'<div class="shared-mine-card">'
            f'<div style="display:flex; justify-content:space-between; align-items:flex-start;">'
            f'<div>'
            f'<div style="font-size:10.5px; font-weight:700; color:#9CA3AF; letter-spacing:0.4px;">MÃ: {rid}</div>'
            f'<div style="font-size:16.5px; font-weight:800; color:#111827; margin-top:2px;">{hub_name}</div>'
            f'<div style="font-size:12px; font-weight:700; color:#4D7C0F; margin-top:2px;">Đặt giữ {vlabel}</div>'
            f'</div>'
            f'<span style="width:36px; height:36px; border-radius:11px; background:#F3F4F6; display:inline-flex; align-items:center; justify-content:center;">{veh_badge_svg}</span>'
            f'</div>'
            f'<div style="background:#F8FAFC; border-radius:14px; padding:12px 14px; margin:12px 0;">'
            f'<div style="font-size:9.5px; font-weight:700; color:#6B7280; letter-spacing:0.4px;">MÃ NHẬN XE (PICKUP CODE)</div>'
            f'<div style="display:flex; justify-content:space-between; align-items:center; margin-top:4px;">'
            f'<span style="font-size:23px; font-weight:900; letter-spacing:3px; color:#111827; font-family:monospace;">{_spaced_code(pickup_code)}</span>'
            f'<span style="background:#FFFFFF; border:1px solid #E5E7EB; border-radius:8px; padding:4px 9px; font-size:11px; font-weight:700; color:#374151; display:inline-flex; align-items:center; gap:4px;">{copy_svg} Sao chép</span>'
            f'</div>'
            f'</div>'
            f'<div style="display:flex; justify-content:space-between; align-items:center; font-size:12px; padding-top:2px;">'
            f'<span style="color:#6B7280; font-weight:600;">Hạn chót đến trạm:</span>'
            f'<span style="color:#111827; font-weight:800;">{deadline_txt}</span>'
            f'</div>'
            f'</div>',
            unsafe_allow_html=True,
        )

        if st.button("Quét mã QR nhận xe tại trạm", key=f"shared_mine_primary_rsv_{prefix}_{rid}_{idx}", use_container_width=True):
            st.session_state["sub02_prefill_code"] = pickup_code
            st.session_state["sub02_pickup_code"] = pickup_code
            st.session_state["sub02_code_input"] = pickup_code
            st.session_state["sub02_reservation_id"] = rid
            st.session_state["sub02_vehicle_id"] = str(rsv.get("vehicle_id") or "")
            st.session_state["sub02_active_reservation"] = rsv
            st.session_state["sub02_screen"] = "pickup"
            st.session_state["_pending_nav_page"] = "trip"
            st.rerun()

        if st.button("✕ Hủy đặt chỗ", key=f"shared_mine_danger_rsv_{prefix}_{rid}_{idx}", use_container_width=True):
            _, msg = _cancel_vehicle_reservation_shared(state, user, rsv)
            st.toast(msg)
            st.rerun()

    # 3. PHIÊN ĐỖ / SẠC ĐANG SỬ DỤNG (SUB-03 CHECKED-IN)
    for idx, item in enumerate(sub03_checked_in):
        bid = str(item.get("booking_id") or f"BK-{idx + 1}")
        is_parking = item.get("kind") == "PARKING"
        status_title = "PHIÊN ĐỖ XE ĐANG DIỄN RA" if is_parking else "PHIÊN SẠC ĐANG DIỄN RA"
        svc_title = f"Đặt chỗ đỗ xe · {item.get('code')}" if is_parking else f"Sạc điện · {item.get('code')}"
        hub_full = _hub_name_full(state, str(item.get("hub_id") or ""))
        short_window = str(item.get("time_window") or "").replace(" (Hôm nay)", "")
        short_price = str(item.get("price_text") or "").replace(" VNĐ", "đ")

        icon_svg = (
            '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="#15803D" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">'
            '<rect x="4" y="3" width="16" height="18" rx="3"/><path d="M9 17V7h4a3 3 0 0 1 0 6H9"/></svg>'
            if is_parking
            else '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="#15803D" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">'
            '<path d="M13 2L3 14h9l-1 8 10-12h-9l1-8z"/></svg>'
        )

        st.markdown(
            f'<div class="shared-mine-card-active">'
            f'<div style="display:flex; justify-content:space-between; align-items:center;">'
            f'<span style="font-size:11px; font-weight:800; color:#15803D; letter-spacing:0.3px;">● {status_title}</span>'
            f'<span style="background:#DCFCE7; color:#15803D; font-size:11px; font-weight:800; padding:3px 9px; border-radius:999px;">Đang sử dụng</span>'
            f'</div>'
            f'<div style="display:flex; align-items:center; gap:11px; margin-top:10px;">'
            f'<div style="width:40px; height:40px; border-radius:12px; background:#F0FDF4; display:flex; align-items:center; justify-content:center; flex-shrink:0;">{icon_svg}</div>'
            f'<div>'
            f'<div style="font-size:15px; font-weight:800; color:#111827;">{svc_title}</div>'
            f'<div style="font-size:11.5px; font-weight:600; color:#6B7280; margin-top:2px;">{hub_full} · Mã: <b>{item.get("pin_code")}</b></div>'
            f'</div>'
            f'</div>'
            f'<div style="display:grid; grid-template-columns:repeat(3, 1fr); gap:7px; margin-top:12px;">'
            f'<div style="background:#F8FAFC; border-radius:11px; padding:8px 4px; text-align:center;">'
            f'<div style="font-size:9.5px; font-weight:800; color:#9CA3AF;">VỊ TRÍ</div>'
            f'<div style="font-size:13px; font-weight:800; color:#111827; margin-top:2px;">{item.get("code")}</div>'
            f'</div>'
            f'<div style="background:#F8FAFC; border-radius:11px; padding:8px 4px; text-align:center;">'
            f'<div style="font-size:9.5px; font-weight:800; color:#9CA3AF;">KHUNG GIỜ</div>'
            f'<div style="font-size:12px; font-weight:800; color:#111827; margin-top:2px;">{short_window}</div>'
            f'</div>'
            f'<div style="background:#F8FAFC; border-radius:11px; padding:8px 4px; text-align:center;">'
            f'<div style="font-size:9.5px; font-weight:800; color:#9CA3AF;">CHI PHÍ</div>'
            f'<div style="font-size:12.5px; font-weight:800; color:#111827; margin-top:2px;">{short_price}</div>'
            f'</div>'
            f'</div>'
            f'</div>',
            unsafe_allow_html=True,
        )
        if st.button("✓ Trả chỗ & Hoàn tất phiên", key=f"shared_mine_primary_fin_{prefix}_{bid}_{idx}", use_container_width=True):
            item["status"] = "COMPLETED"
            item["ended_at"] = _now_iso()
            _release_sub03_resource(state, item)
            st.toast("Đã hoàn tất và trả vị trí tại trạm!")
            st.rerun()

    # 4. PHIẾU ĐẶT CHỖ ĐỖ / LỊCH SẠC CHỜ CHECK-IN (SUB-03)
    for idx, item in enumerate(sub03_reserved):
        bid = str(item.get("booking_id") or f"BK-{idx + 1}")
        is_parking = item.get("kind") == "PARKING"
        pin_label = "MÃ CỔNG VÀO (GATE PIN)" if is_parking else "MÃ KÍCH HOẠT TRỤ (PIN CODE)"
        svc_badge_txt = f"Đặt chỗ đỗ xe · {item.get('code')}" if is_parking else f"Đăng ký lịch sạc · {item.get('code')}"
        qr_btn_txt = "Quét mã QR nhận chỗ tại trạm" if is_parking else "Quét mã QR kích hoạt sạc"
        hub_full = _hub_name_full(state, str(item.get("hub_id") or ""))

        badge_svg = (
            '<svg width="19" height="19" viewBox="0 0 24 24" fill="none" stroke="#15803D" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">'
            '<rect x="4" y="3" width="16" height="18" rx="3"/><path d="M9 17V7h4a3 3 0 0 1 0 6H9"/></svg>'
            if is_parking
            else '<svg width="19" height="19" viewBox="0 0 24 24" fill="none" stroke="#15803D" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">'
            '<path d="M13 2L3 14h9l-1 8 10-12h-9l1-8z"/></svg>'
        )

        st.markdown(
            f'<div class="shared-mine-card">'
            f'<div style="display:flex; justify-content:space-between; align-items:flex-start;">'
            f'<div>'
            f'<div style="font-size:10.5px; font-weight:700; color:#9CA3AF; letter-spacing:0.4px;">MÃ: {bid}</div>'
            f'<div style="font-size:16.5px; font-weight:800; color:#111827; margin-top:2px;">{hub_full}</div>'
            f'<div style="font-size:12px; font-weight:700; color:#4D7C0F; margin-top:2px;">{svc_badge_txt}</div>'
            f'</div>'
            f'<span style="width:36px; height:36px; border-radius:11px; background:#F0FDF4; display:inline-flex; align-items:center; justify-content:center;">{badge_svg}</span>'
            f'</div>'
            f'<div style="background:#F8FAFC; border-radius:14px; padding:12px 14px; margin:12px 0;">'
            f'<div style="font-size:9.5px; font-weight:700; color:#6B7280; letter-spacing:0.4px;">{pin_label}</div>'
            f'<div style="display:flex; justify-content:space-between; align-items:center; margin-top:4px;">'
            f'<span style="font-size:23px; font-weight:900; letter-spacing:3px; color:#111827; font-family:monospace;">{_spaced_code(item.get("pin_code"))}</span>'
            f'<span style="background:#FFFFFF; border:1px solid #E5E7EB; border-radius:8px; padding:4px 9px; font-size:11px; font-weight:700; color:#374151; display:inline-flex; align-items:center; gap:4px;">{copy_svg} Sao chép</span>'
            f'</div>'
            f'</div>'
            f'<div style="display:flex; justify-content:space-between; align-items:center; font-size:12px; padding-top:2px;">'
            f'<span style="color:#6B7280; font-weight:600;">Khung giờ hiệu lực:</span>'
            f'<span style="color:#111827; font-weight:800;">{item.get("time_window")}</span>'
            f'</div>'
            f'</div>',
            unsafe_allow_html=True,
        )

        if st.button(qr_btn_txt, key=f"shared_mine_primary_chk_{prefix}_{bid}_{idx}", use_container_width=True):
            item["checked_in"] = True
            item["checked_in_at"] = _now_iso()
            st.toast("Check-in thành công! Phiên sử dụng đã bắt đầu.")
            st.rerun()

        if st.button("✕ Hủy đặt chỗ", key=f"shared_mine_danger_bk_{prefix}_{bid}_{idx}", use_container_width=True):
            item["status"] = "CANCELLED"
            item["ended_at"] = _now_iso()
            _release_sub03_resource(state, item)
            st.toast("Đã hủy đặt chỗ và hoàn trả vị trí trống.")
            st.rerun()

    # 5. LỊCH SỬ ĐỖ & SẠC GẦN ĐÂY
    if sub03_past:
        st.markdown(
            '<div style="font-size:11px; font-weight:800; color:#9CA3AF; letter-spacing:0.4px; margin:8px 0 6px 0;">LỊCH SỬ ĐỖ &amp; SẠC GẦN ĐÂY</div>',
            unsafe_allow_html=True,
        )
        for item in sub03_past[:3]:
            is_done = item.get("status") == "COMPLETED"
            st_bg = "#F3F4F6" if is_done else "#FEF2F2"
            st_c = "#6B7280" if is_done else "#E11D48"
            st_t = "Đã hoàn tất" if is_done else "Đã hủy"
            kind_lbl = "Đặt chỗ đỗ xe" if item.get("kind") == "PARKING" else "Đăng ký lịch sạc"
            hub_short = _hub_name_short(state, str(item.get("hub_id") or ""))
            st.markdown(
                f'<div style="background:#F8FAFC; border:1px solid #F1F5F9; border-radius:16px; padding:12px 14px; margin-bottom:8px; '
                f'display:flex; justify-content:space-between; align-items:center;">'
                f'<div>'
                f'<div style="font-size:13.5px; font-weight:800; color:#374151;">{kind_lbl} · {item.get("code")}</div>'
                f'<div style="font-size:11.5px; color:#6B7280; margin-top:2px;">{hub_short} · {item.get("time_window")}</div>'
                f'</div>'
                f'<span style="background:{st_bg}; color:{st_c}; font-size:10.5px; font-weight:800; padding:4px 9px; border-radius:999px;">{st_t}</span>'
                f'</div>',
                unsafe_allow_html=True,
            )


def render_shared_profile(state: dict[str, Any], user: dict[str, Any], prefix: str = "sub01") -> None:
    """Màn hình Hồ sơ cá nhân dùng chung cho cả SUB-01, SUB-02, SUB-03."""
    st.markdown(_SHARED_COMPONENTS_CSS, unsafe_allow_html=True)

    full_name = _full_name(user)
    initials = _user_initials(full_name)
    email_txt = _user_email(user)
    dob_txt = _user_dob(user)
    role_raw = str(user.get("role") or "Student")
    role_badge = "Sinh viên xe cá nhân" if "Private" in role_raw else "Sinh viên"

    st.markdown(
        "<div style='font-size:20px; font-weight:900; color:#111827; line-height:1.35; margin-bottom:10px;'>Hồ sơ cá nhân</div>",
        unsafe_allow_html=True,
    )

    check_badge_svg = (
        '<svg width="11" height="11" viewBox="0 0 24 24" fill="none" stroke="#FFFFFF" '
        'stroke-width="3" stroke-linecap="round" stroke-linejoin="round">'
        '<polyline points="20 6 9 17 4 12"/></svg>'
    )
    calendar_svg = (
        '<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="#374151" '
        'stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">'
        '<rect x="3" y="4" width="18" height="18" rx="3" ry="3"/>'
        '<line x1="16" y1="2" x2="16" y2="6"/><line x1="8" y1="2" x2="8" y2="6"/>'
        '<line x1="3" y1="10" x2="21" y2="10"/></svg>'
    )
    lock_svg = (
        '<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="#374151" '
        'stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">'
        '<rect x="5" y="11" width="14" height="10" rx="2.5" ry="2.5"/>'
        '<path d="M8 11V7a4 4 0 0 1 8 0v4"/><circle cx="12" cy="16" r="1"/></svg>'
    )
    chevron_right_svg = (
        '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="#9CA3AF" '
        'stroke-width="2" stroke-linecap="round" stroke-linejoin="round">'
        '<polyline points="9 18 15 12 9 6"/></svg>'
    )

    profile_html = (
        f'<div style="background:#FFFFFF; border:1px solid #F1F5F9; border-radius:20px; padding:22px 16px 20px 16px; text-align:center; box-shadow:0 2px 10px rgba(15,23,42,0.03);">'
        f'<div style="position:relative; width:72px; height:72px; margin:0 auto;">'
        f'<div style="width:72px; height:72px; border-radius:50%; background:#4B631E; color:#FFFFFF; font-size:23px; font-weight:800; display:flex; align-items:center; justify-content:center; line-height:1;">{initials}</div>'
        f'<span style="position:absolute; right:0; bottom:0; width:21px; height:21px; border-radius:50%; background:#84CC16; border:2px solid #FFFFFF; display:flex; align-items:center; justify-content:center; box-shadow:0 1px 3px rgba(0,0,0,0.12);">{check_badge_svg}</span>'
        f'</div>'
        f'<div style="font-size:16.5px; font-weight:800; color:#111827; margin-top:11px;">{full_name}</div>'
        f'<div style="font-size:11.5px; color:#6B7280; margin-top:2px;">{email_txt}</div>'
        f'<div style="margin-top:9px;"><span style="background-color:#DCFCE7; color:#15803D; padding:3.5px 10px; border-radius:999px; font-size:10.5px; font-weight:800;">{role_badge}</span></div>'
        f'</div>'
        f'<div style="background:#FFFFFF; border:1px solid #F1F5F9; border-radius:16px; padding:12px 14px; margin-top:10px; display:flex; align-items:center; box-shadow:0 1px 4px rgba(15,23,42,0.02);">'
        f'<span style="width:36px; height:36px; border-radius:11px; background:#F3F4F6; display:inline-flex; align-items:center; justify-content:center; margin-right:12px;">{calendar_svg}</span>'
        f'<div><div style="font-size:12.5px; font-weight:800; color:#111827;">Ngày sinh</div><div style="font-size:11.5px; color:#6B7280; margin-top:1px;">{dob_txt}</div></div>'
        f'</div>'
        f'<div style="background:#FFFFFF; border:1px solid #F1F5F9; border-radius:16px; padding:12px 14px; margin-top:8px; display:flex; justify-content:space-between; align-items:center; box-shadow:0 1px 4px rgba(15,23,42,0.02);">'
        f'<div style="display:flex; align-items:center;">'
        f'<span style="width:36px; height:36px; border-radius:11px; background:#F3F4F6; display:inline-flex; align-items:center; justify-content:center; margin-right:12px;">{lock_svg}</span>'
        f'<div><div style="font-size:12.5px; font-weight:800; color:#111827;">Đổi mật khẩu</div><div style="font-size:11px; color:#9CA3AF; margin-top:1px;">Cập nhật mật khẩu mới</div></div>'
        f'</div>'
        f'<span style="display:inline-flex; align-items:center;">{chevron_right_svg}</span>'
        f'</div>'
    )
    st.markdown(profile_html, unsafe_allow_html=True)
    st.markdown("<div style='height:14px;'></div>", unsafe_allow_html=True)

    if st.button("Đăng xuất", key=f"shared_profile_logout_{prefix}", type="secondary", use_container_width=True):
        try:
            from shared.auth import sign_out
            sign_out()
        except Exception:
            st.session_state.pop("auth_current_user", None)
        st.rerun()