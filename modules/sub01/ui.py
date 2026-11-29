from __future__ import annotations

import inspect
import time
from datetime import datetime, timedelta
from typing import Any

import streamlit as st
import modules.sub01.service as svc


FIGMA_HUB_LABELS: dict[str, str] = {
    "HUB-01": "Trạm Ga Metro ĐHQG",
    "HUB-02": "Trạm KTX Khu A",
    "HUB-03": "Trạm ĐH Bách Khoa (CS2)",
    "HUB-04": "Trạm KTX Khu B",
    "HUB-05": "Nhà Điều hành ĐHQG",
}

_HUB_ALIAS: dict[str, str] = {
    "Metro Station": "Trạm Ga Metro ĐHQG",
    "Dormitory Zone": "Trạm KTX Khu A",
    "Engineering Faculty": "Trạm ĐH Bách Khoa (CS2)",
    "Science Library": "Trạm KTX Khu B",
    "Central Admin": "Nhà Điều hành ĐHQG",
}


def _hub_id(hub: dict[str, Any]) -> str:
    return str(hub.get("hub_id") or hub.get("id") or "")


def _hub_name(hub: dict[str, Any]) -> str:
    hid = _hub_id(hub)
    if hid in FIGMA_HUB_LABELS:
        return FIGMA_HUB_LABELS[hid]
    raw = str(hub.get("name") or hub.get("hub_name") or hid)
    return _HUB_ALIAS.get(raw, raw)


def _user_id(user: dict[str, Any]) -> str:
    return str(user.get("user_id") or user.get("id") or "STU-001")


def _full_name(user: dict[str, Any]) -> str:
    return str(user.get("display_name") or user.get("name") or user.get("full_name") or "Nguyễn Văn A")


def _user_email(user: dict[str, Any]) -> str:
    raw = str(user.get("username") or user.get("email") or "2410xxx@hcmut.edu.vn")
    return raw if "@" in raw else "2410xxx@hcmut.edu.vn"


def _user_dob(user: dict[str, Any]) -> str:
    return str(user.get("dob") or "01/01/2006")


def _short_greeting_name(full_name: str) -> str:
    parts = [p for p in full_name.strip().split() if p]
    if len(parts) >= 2:
        return " ".join(parts[-2:])
    return full_name or "Văn A"


def _user_initials(full_name: str) -> str:
    parts = [p for p in full_name.strip().split() if p]
    if len(parts) >= 2:
        return (parts[0][0] + parts[-1][0]).upper()
    return (full_name[:2] if full_name else "NA").upper()


def _res_id(r: dict[str, Any]) -> str:
    return str(r.get("reservation_id") or r.get("id") or "")


def _canonical_vtype(raw: Any) -> str:
    s = str(raw or "").strip().upper().replace("-", "_").replace(" ", "_")
    if any(k in s for k in ("BIKE", "DAP", "ĐẠP", "BICYCLE")):
        return "E_BIKE"
    if any(k in s for k in ("SCOOTER", "MAY", "MÁY", "MOTO", "MOPED")):
        return "E_SCOOTER"
    return s


def _normalize_service_result(raw: Any, default_ok_msg: str = "Thành công.") -> tuple[bool, str]:
    if isinstance(raw, bool):
        return raw, default_ok_msg if raw else "Thao tác không thành công."
    if isinstance(raw, dict):
        msg = str(raw.get("message") or raw.get("msg") or default_ok_msg)
        if "ok" in raw:
            return bool(raw["ok"]), msg
        if "success" in raw:
            return bool(raw["success"]), msg
        status_val = str(raw.get("status") or "").upper()
        if status_val in ("OK", "SUCCESS", "ACTIVE", "CREATED", "COMPLETED", "RESERVED"):
            return True, msg
        if any(k in raw for k in ("reservation_id", "pickup_code", "reservation", "rental_id")):
            return True, msg
        if "thành công" in msg.lower():
            return True, msg
        return False, msg
    if isinstance(raw, tuple) and len(raw) >= 2:
        return bool(raw[0]), str(raw[1])
    return False, "Không nhận được phản hồi hợp lệ từ dịch vụ."


def _expire_reservations_safe(state: dict[str, Any]) -> None:
    for fn_name in (
        "expire_overdue_reservations",
        "expire_reservations",
        "check_expired_reservations",
        "cleanup_expired_reservations",
    ):
        fn = getattr(svc, fn_name, None)
        if callable(fn):
            try:
                fn(state)
            except Exception:
                pass
            break

    guard = st.session_state.get("sub01_guard_rsv")
    if isinstance(guard, dict):
        if time.time() < float(guard.get("valid_until_ts", 0)):
            target_rid = guard.get("reservation_id")
            target_vid = guard.get("vehicle_id")
            for r in state.get("reservations", []):
                if _res_id(r) == target_rid and r.get("status") == "EXPIRED":
                    r["status"] = "ACTIVE"
                    r["expires_at"] = guard.get("local_expires_iso", r.get("expires_at"))
            if target_vid:
                for v in state.get("vehicles", []):
                    if str(v.get("vehicle_id") or v.get("id")) == target_vid and v.get("status") == "AVAILABLE":
                        v["status"] = "RESERVED"
        else:
            st.session_state.pop("sub01_guard_rsv", None)


def _get_available_vehicles_safe(
    state: dict[str, Any],
    hub_id: str | None = None,
    vehicle_type: str | None = None,
    min_battery: int = 20,
) -> list[dict[str, Any]]:
    target_canon = _canonical_vtype(vehicle_type) if vehicle_type else None

    base_list: list[dict[str, Any]] | None = None
    for fn_name in ("get_available_vehicles", "filter_available_vehicles", "list_available_vehicles"):
        fn = getattr(svc, fn_name, None)
        if callable(fn):
            try:
                res = fn(state, hub_id=hub_id, vehicle_type=None, min_battery=min_battery)
                if isinstance(res, list):
                    base_list = res
                    break
            except TypeError:
                try:
                    res = fn(state, hub_id=hub_id)
                    if isinstance(res, list):
                        base_list = res
                        break
                except Exception:
                    pass
            except Exception:
                pass

    if base_list is None:
        active_veh_ids = {
            r.get("vehicle_id")
            for r in state.get("reservations", [])
            if str(r.get("status", "")).upper() in ("ACTIVE", "RESERVED", "CONFIRMED") and r.get("vehicle_id")
        }
        base_list = []
        for v in state.get("vehicles", []):
            if hub_id and v.get("hub_id") != hub_id:
                continue
            if v.get("status") != "AVAILABLE":
                continue
            batt = v.get("battery", v.get("battery_pct", 100))
            if batt < min_battery:
                continue
            vid = v.get("vehicle_id") or v.get("id")
            if vid in active_veh_ids:
                continue
            base_list.append(v)

    if not target_canon:
        return base_list

    return [
        v
        for v in base_list
        if _canonical_vtype(v.get("type") or v.get("vehicle_type")) == target_canon
    ]


def _get_active_reservation_safe(state: dict[str, Any], student_id: str) -> dict[str, Any] | None:
    for fn_name in ("get_active_reservation_for_student", "get_active_reservation"):
        fn = getattr(svc, fn_name, None)
        if callable(fn):
            try:
                res = fn(state, student_id)
                if res:
                    return res
            except Exception:
                pass

    for r in reversed(state.get("reservations", [])):
        owner = str(r.get("student_id") or r.get("user_id") or "")
        st_val = str(r.get("status") or "").upper()
        if owner == student_id and st_val in ("ACTIVE", "RESERVED", "CONFIRMED", "PENDING"):
            return r
    return None


def _create_reservation_safe(
    state: dict[str, Any],
    student_id: str,
    hub_id: str,
    vehicle_type: str,
) -> tuple[bool, str, dict[str, Any] | None]:
    fn = getattr(svc, "create_reservation", None)
    if not callable(fn):
        return False, "Chưa tìm thấy hàm create_reservation trong modules/sub01/service.py.", None

    candidates = _get_available_vehicles_safe(state, hub_id=hub_id, vehicle_type=vehicle_type, min_battery=20)
    if not candidates:
        return False, "Trạm này hiện đã hết loại xe bạn chọn.", None

    candidates.sort(key=lambda v: int(v.get("battery", v.get("battery_pct", 0))), reverse=True)
    best_veh = candidates[0]
    best_veh_id = str(best_veh.get("vehicle_id") or best_veh.get("id") or "")
    raw_vtype = str(best_veh.get("type") or best_veh.get("vehicle_type") or vehicle_type)

    prev_count = len(state.get("reservations", []))

    try:
        sig = inspect.signature(fn)
        params = sig.parameters
        kwargs: dict[str, Any] = {}

        for pname, param in params.items():
            if pname == "state":
                continue
            if pname in ("student_id", "user_id", "member_id", "account_id"):
                kwargs[pname] = student_id
            elif pname in ("vehicle_id", "veh_id", "bike_id"):
                kwargs[pname] = best_veh_id
            elif pname in ("hub_id", "station_id"):
                kwargs[pname] = hub_id
            elif pname in ("vehicle_type", "vtype", "type"):
                kwargs[pname] = raw_vtype
            elif pname in ("hold_minutes", "ttl_minutes", "minutes", "duration_minutes", "hold_min"):
                kwargs[pname] = 15
            elif param.default is inspect.Parameter.empty:
                if "min" in pname or "ttl" in pname or "time" in pname or param.annotation is int:
                    kwargs[pname] = 15
                elif "veh" in pname:
                    kwargs[pname] = best_veh_id
                elif "hub" in pname:
                    kwargs[pname] = hub_id
                elif "type" in pname:
                    kwargs[pname] = raw_vtype
                else:
                    kwargs[pname] = student_id

        raw = fn(state, **kwargs)
        ok, msg = _normalize_service_result(raw, "Đặt giữ xe thành công!")
        if not ok:
            return False, msg, None

        created_rsv: dict[str, Any] | None = None
        if isinstance(raw, dict):
            if isinstance(raw.get("reservation"), dict):
                created_rsv = raw["reservation"]
            elif any(k in raw for k in ("reservation_id", "pickup_code")):
                created_rsv = raw

        all_rsvs = state.get("reservations", [])
        if len(all_rsvs) > prev_count:
            created_rsv = all_rsvs[-1]

        if created_rsv:
            local_exp = (datetime.now() + timedelta(minutes=15)).strftime("%Y-%m-%d %H:%M:%S")
            st.session_state["sub01_guard_rsv"] = {
                "reservation_id": _res_id(created_rsv),
                "vehicle_id": str(created_rsv.get("vehicle_id") or best_veh_id),
                "valid_until_ts": time.time() + 15 * 60,
                "local_expires_iso": local_exp,
            }
            st.session_state.pop("_sub02_prefilled_rid", None)
            st.session_state.pop("sub02_code_input", None)

        return True, msg, created_rsv
    except Exception as exc:
        return False, f"Lỗi khi đặt xe: {exc}", None

def _resolve_owner_student_id(
    state: dict[str, Any],
    reservation_id: str,
    fallback: str,
) -> str:
    # 1. Tìm đúng bản ghi reservation theo id để lấy student_id / user_id của chính đơn đó
    for key in ("reservations", "bookings", "orders", "items"):
        collection = state.get(key)
        if isinstance(collection, dict) and reservation_id in collection:
            rec = collection[reservation_id]
            if isinstance(rec, dict):
                owner = rec.get("student_id") or rec.get("user_id") or rec.get("mssv") or rec.get("owner_id")
                if owner:
                    return str(owner)
        elif isinstance(collection, list):
            for rec in collection:
                if isinstance(rec, dict) and str(rec.get("id") or rec.get("reservation_id") or rec.get("code") or "") == str(reservation_id):
                    owner = rec.get("student_id") or rec.get("user_id") or rec.get("mssv") or rec.get("owner_id")
                    if owner:
                        return str(owner)

    # 2. Nếu không thấy trên bản ghi, lấy từ user/auth đang đăng nhập trong state hoặc session_state
    user_obj = state.get("current_user") or state.get("user") or st.session_state.get("current_user") or st.session_state.get("user")
    if isinstance(user_obj, dict):
        uid = user_obj.get("student_id") or user_obj.get("user_id") or user_obj.get("id") or user_obj.get("mssv")
        if uid:
            return str(uid)

    for k in ("student_id", "current_student_id", "user_id", "current_user_id", "mssv"):
        val = state.get(k) or st.session_state.get(k)
        if val:
            return str(val)

    return str(fallback)


def _cancel_reservation_safe(
    state: dict[str, Any],
    reservation_id: str,
    actor: str,
) -> tuple[bool, str]:
    fn = getattr(svc, "cancel_reservation", None)
    if not callable(fn):
        return False, "Chưa tìm thấy hàm cancel_reservation trong modules/sub01/service.py."
    try:
        sig = inspect.signature(fn)
        params = sig.parameters
        param_names = list(params.keys())

        student_id = _resolve_owner_student_id(state, reservation_id, actor)

        if param_names and param_names[0] in ("student_id", "user_id", "mssv"):
            args = [student_id, reservation_id]
        else:
            args = [state, reservation_id]

        kwargs: dict[str, Any] = {}
        if "student_id" in params and param_names[0] != "student_id":
            kwargs["student_id"] = student_id
        elif "user_id" in params and param_names[0] != "user_id":
            kwargs["user_id"] = student_id
        if "actor" in params:
            kwargs["actor"] = actor

        raw = fn(*args, **kwargs)
        ok, msg = _normalize_service_result(raw, "Đã hủy phiếu giữ chỗ.")
        if ok:
            st.session_state.pop("sub01_guard_rsv", None)
            st.session_state.pop("sub01_last_rsv", None)
            st.session_state.pop("_sub02_prefilled_rid", None)
            st.session_state.pop("sub02_code_input", None)
        return ok, msg
    except Exception as exc:
        return False, f"Không thể hủy đặt chỗ: {exc}"

def _navigate_to_sub02(reservation: dict[str, Any] | None, pickup_code: str, reservation_id: str = "") -> None:
    rid = reservation_id or (_res_id(reservation) if reservation else "")
    vid = str((reservation or {}).get("vehicle_id") or "")
    st.session_state["sub02_prefill_code"] = pickup_code
    st.session_state["sub02_pickup_code"] = pickup_code
    st.session_state["sub02_code_input"] = pickup_code
    st.session_state["sub02_screen"] = "pickup"
    if rid:
        st.session_state["sub02_reservation_id"] = rid
    if vid:
        st.session_state["sub02_vehicle_id"] = vid
    if reservation:
        st.session_state["sub02_active_reservation"] = reservation
    st.session_state["_pending_nav_page"] = "trip"
    st.rerun()


def _navigate_to_sub03(hub_id: str | None = None) -> None:
    if hub_id:
        st.session_state["sub03_selected_hub"] = hub_id
        st.session_state["sub03_hub_id"] = hub_id
    st.session_state["sub03_screen"] = "hub_select"
    st.session_state["_pending_nav_page"] = "parking"
    st.rerun()


def _count_hub_resources(state: dict[str, Any], hid: str) -> dict[str, int]:
    hub_vehicles = [v for v in state.get("vehicles", []) if v.get("hub_id") == hid]
    avail_vehicles = _get_available_vehicles_safe(state, hub_id=hid, min_battery=20)

    hub_spaces = [p for p in state.get("parking_spaces", []) if p.get("hub_id") == hid]
    avail_spaces = [p for p in hub_spaces if p.get("status") == "AVAILABLE"]

    raw_chargers = state.get("charging_points") or state.get("chargers") or []
    hub_chargers = [c for c in raw_chargers if c.get("hub_id") == hid]
    avail_chargers = [c for c in hub_chargers if c.get("status") == "AVAILABLE"]

    return {
        "veh_avail": len(avail_vehicles),
        "veh_total": max(len(hub_vehicles), 1),
        "park_avail": len(avail_spaces),
        "park_total": max(len(hub_spaces), 1),
        "chg_avail": len(avail_chargers),
        "chg_total": max(len(hub_chargers), 1),
    }


_SUB01_FIGMA_CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Nunito:wght@500;600;700;800;900&display=swap');

html, body,
[data-testid="stApp"],
[data-testid="stAppViewContainer"] {
    background-color: #E2E8F0 !important;
    overflow: hidden !important;
    padding-top: 0 !important;
}
[data-testid="stMain"] {
    background-color: #E2E8F0 !important;
    height: 100vh !important;
    overflow: hidden !important;
    display: flex !important;
    flex-direction: column !important;
    justify-content: center !important;
    align-items: center !important;
    padding: 0 !important;
}
header[data-testid="stHeader"] {
    background: transparent !important;
    height: 0px !important;
    min-height: 0px !important;
}
[data-testid="stToolbar"],
[data-testid="stDecoration"],
div[data-testid="stElementContainer"]:has(style),
div[data-testid="stMarkdown"]:has(style) {
    display: none !important;
    margin: 0 !important;
    padding: 0 !important;
    height: 0 !important;
}

/* Khung Mobile chuẩn iPhone (393px x 844px) */
[data-testid="stMain"] .block-container {
    box-sizing: border-box !important;
    width: 100% !important;
    max-width: 393px !important;
    height: 844px !important;
    max-height: calc(100vh - 24px) !important;
    flex: 0 0 auto !important;
    padding: 20px 18px 0px 18px !important;
    margin: 0 auto !important;
    background-color: #FFFFFF !important;
    border-radius: 36px !important;
    border: 5px solid #1E293B !important;
    overflow-x: hidden !important;
    overflow-y: auto !important;
    box-shadow: 0 22px 50px rgba(15, 23, 42, 0.18) !important;
    font-family: 'SF Pro Rounded', ui-rounded, 'Nunito', -apple-system, BlinkMacSystemFont, sans-serif !important;
    scrollbar-width: none !important;
}
[data-testid="stMain"] .block-container::-webkit-scrollbar {
    width: 0px !important;
    display: none !important;
}
[data-testid="stMain"] .block-container * {
    font-family: 'SF Pro Rounded', ui-rounded, 'Nunito', -apple-system, BlinkMacSystemFont, sans-serif !important;
}

/* CHỈ giãn khối dọc gốc ngoài cùng (loại trừ stVerticalBlock nằm bên trong các cột ngang) */
[data-testid="stMain"] .block-container [data-testid="stVerticalBlock"]:not([data-testid="stHorizontalBlock"] [data-testid="stVerticalBlock"]) {
    min-height: min(814px, calc(100vh - 54px)) !important;
    display: flex !important;
    flex-direction: column !important;
    gap: 0.44rem !important;
}
[data-testid="stMain"] .block-container [data-testid="stVerticalBlock"]:not([data-testid="stHorizontalBlock"] [data-testid="stVerticalBlock"]) > div:has(div[class*="st-key-sub01_nav_"]) {
    margin-top: auto !important;
}

@media (max-width: 480px) {
    [data-testid="stAppViewContainer"],
    [data-testid="stMain"] {
        background-color: #FFFFFF !important;
    }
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

/* Primary CTA Button (#A3E635 chuẩn màu xanh cốm Figma) */
div[data-testid="stButton"] button[kind="primary"] {
    background-color: #A3E635 !important;
    color: #1F2937 !important;
    border: none !important;
    border-radius: 999px !important;
    font-weight: 800 !important;
    font-size: 0.85rem !important;
    min-height: 46px !important;
    box-shadow: 0 3px 10px rgba(163, 230, 53, 0.24) !important;
}
div[data-testid="stButton"] button[kind="primary"] p {
    color: #1F2937 !important;
    font-weight: 800 !important;
}
div[data-testid="stButton"] button[kind="primary"]:hover {
    background-color: #95D826 !important;
}

/* Nút phụ trên màn Đặt chỗ thành công & Của tôi */
div[class*="st-key-sub01_success_goto_mine"] div[data-testid="stButton"] button {
    background-color: #FFFFFF !important;
    border: 1.5px solid #E5E7EB !important;
    border-radius: 999px !important;
    min-height: 44px !important;
    box-shadow: none !important;
}
div[class*="st-key-sub01_success_goto_mine"] div[data-testid="stButton"] button p {
    color: #1F2937 !important;
    font-weight: 800 !important;
    font-size: 0.84rem !important;
}

div[class*="st-key-sub01_btn_cancel"] div[data-testid="stButton"] button {
    background-color: #FFF1F2 !important;
    border: none !important;
    border-radius: 999px !important;
    min-height: 42px !important;
    box-shadow: none !important;
}
div[class*="st-key-sub01_btn_cancel"] div[data-testid="stButton"] button:hover {
    background-color: #FFE4E6 !important;
}
div[class*="st-key-sub01_btn_cancel"] div[data-testid="stButton"] button p {
    color: #E11D48 !important;
    font-weight: 800 !important;
    font-size: 0.82rem !important;
}

/* Header: Mobility Hub + Tìm xe + NA */
div[data-testid="stHorizontalBlock"]:has(div[class*="st-key-sub01_top_find"]) {
    display: flex !important;
    flex-direction: row !important;
    align-items: center !important;
    justify-content: space-between !important;
    gap: 8px !important;
    margin-bottom: 4px !important;
}
div[data-testid="stHorizontalBlock"]:has(div[class*="st-key-sub01_top_find"]) > div[data-testid="stColumn"] {
    display: flex !important;
    flex-direction: column !important;
    justify-content: center !important;
    align-self: center !important;
    padding: 0 !important;
    min-width: 0 !important;
}
div[data-testid="stHorizontalBlock"]:has(div[class*="st-key-sub01_top_find"]) > div[data-testid="stColumn"]:nth-child(1) {
    flex: 1 1 auto !important;
    align-items: flex-start !important;
}
div[data-testid="stHorizontalBlock"]:has(div[class*="st-key-sub01_top_find"]) > div[data-testid="stColumn"]:nth-child(2) {
    flex: 0 0 auto !important;
    width: auto !important;
    align-items: center !important;
}
div[data-testid="stHorizontalBlock"]:has(div[class*="st-key-sub01_top_find"]) > div[data-testid="stColumn"]:nth-child(3) {
    flex: 0 0 auto !important;
    width: auto !important;
    align-items: flex-end !important;
}
div[data-testid="stHorizontalBlock"]:has(div[class*="st-key-sub01_top_find"]) [data-testid="stVerticalBlock"],
div[data-testid="stHorizontalBlock"]:has(div[class*="st-key-sub01_top_find"]) [data-testid="stElementContainer"],
div[data-testid="stHorizontalBlock"]:has(div[class*="st-key-sub01_top_find"]) [data-testid="stMarkdown"] {
    margin: 0 !important;
    padding: 0 !important;
    gap: 0 !important;
}
div[class*="st-key-sub01_top_find"],
div[class*="st-key-sub01_top_find"] div[data-testid="stButton"] {
    display: flex !important;
    align-items: center !important;
    justify-content: center !important;
    margin: 0 !important;
    padding: 0 !important;
}
div[class*="st-key-sub01_top_find"] div[data-testid="stButton"] button {
    min-height: 36px !important;
    height: 36px !important;
    padding: 0 15px !important;
    font-size: 0.77rem !important;
    line-height: 1 !important;
    box-shadow: none !important;
    margin: 0 !important;
    white-space: nowrap !important;
}
div[class*="st-key-sub01_top_find"] div[data-testid="stButton"] button [data-testid="stMarkdownContainer"] {
    display: flex !important;
    align-items: center !important;
    justify-content: center !important;
    margin: 0 !important;
    padding: 0 !important;
}
div[class*="st-key-sub01_top_find"] div[data-testid="stButton"] button p {
    margin: 0 !important;
    padding: 0 !important;
    line-height: 1 !important;
    transform: translateY(-0.5px) !important;
}

/* Nút tròn hồ sơ NA */
div[class*="st-key-sub01_top_ava"],
div[class*="st-key-sub01_top_ava"] div[data-testid="stButton"] {
    width: 36px !important;
    min-width: 36px !important;
    max-width: 36px !important;
    height: 36px !important;
    display: flex !important;
    align-items: center !important;
    justify-content: center !important;
    margin: 0 !important;
    padding: 0 !important;
}
div[class*="st-key-sub01_top_ava"] div[data-testid="stButton"] button {
    width: 36px !important;
    min-width: 36px !important;
    max-width: 36px !important;
    height: 36px !important;
    min-height: 36px !important;
    max-height: 36px !important;
    border-radius: 50% !important;
    background-color: #E7F3D0 !important;
    border: none !important;
    padding: 0 !important;
    box-shadow: none !important;
    margin: 0 !important;
    display: flex !important;
    align-items: center !important;
    justify-content: center !important;
}
div[class*="st-key-sub01_top_ava"] div[data-testid="stButton"] button [data-testid="stMarkdownContainer"],
div[class*="st-key-sub01_top_ava"] div[data-testid="stButton"] button > div {
    width: 100% !important;
    height: 100% !important;
    display: flex !important;
    align-items: center !important;
    justify-content: center !important;
    margin: 0 !important;
    padding: 0 !important;
}
div[class*="st-key-sub01_top_ava"] div[data-testid="stButton"] button:hover {
    background-color: #DCF0B8 !important;
}
div[class*="st-key-sub01_top_ava"] div[data-testid="stButton"] button p {
    color: #4B631E !important;
    font-size: 0.76rem !important;
    font-weight: 800 !important;
    line-height: 1 !important;
    margin: 0 !important;
    padding: 0 !important;
    transform: translateY(-1px) !important;
    text-align: center !important;
}

/* Header màn con */
div[data-testid="stHorizontalBlock"]:has(div[class*="st-key-sub01_back_"]) {
    display: flex !important;
    flex-direction: row !important;
    align-items: center !important;
    gap: 12px !important;
    margin-bottom: 8px !important;
}
div[data-testid="stHorizontalBlock"]:has(div[class*="st-key-sub01_back_"]) > div[data-testid="stColumn"]:nth-child(1) {
    flex: 0 0 36px !important;
    width: 36px !important;
    min-width: 36px !important;
}
div[data-testid="stHorizontalBlock"]:has(div[class*="st-key-sub01_back_"]) > div[data-testid="stColumn"]:nth-child(2) {
    flex: 1 1 auto !important;
}

div[class*="st-key-sub01_back_"] div[data-testid="stButton"] button {
    width: 36px !important;
    min-width: 36px !important;
    height: 36px !important;
    min-height: 36px !important;
    border-radius: 999px !important;
    background-color: #F3F4F6 !important;
    border: none !important;
    padding: 0 !important;
    box-shadow: none !important;
    background-repeat: no-repeat !important;
    background-position: center center !important;
    background-size: 16px 16px !important;
    background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' fill='none' viewBox='0 0 24 24' stroke='%231F2937' stroke-width='2.2' stroke-linecap='round' stroke-linejoin='round'%3E%3Cpolyline points='15 18 9 12 15 6'/%3E%3C/svg%3E") !important;
}
div[class*="st-key-sub01_back_"] div[data-testid="stButton"] button p {
    opacity: 0 !important;
}

/* Nút Đăng xuất trong Hồ sơ cá nhân */
div[class*="st-key-sub01_profile_logout"] div[data-testid="stButton"] button {
    background-color: #FFF1F2 !important;
    border: 1px solid #FECDD3 !important;
    border-radius: 999px !important;
    min-height: 44px !important;
    height: 44px !important;
    box-shadow: none !important;
}
div[class*="st-key-sub01_profile_logout"] div[data-testid="stButton"] button:hover {
    background-color: #FFE4E6 !important;
}
div[class*="st-key-sub01_profile_logout"] div[data-testid="stButton"] button p {
    color: #E11D48 !important;
    font-size: 0.84rem !important;
    font-weight: 800 !important;
    display: inline-flex !important;
    align-items: center !important;
    justify-content: center !important;
    gap: 6px !important;
    margin: 0 !important;
}
div[class*="st-key-sub01_profile_logout"] div[data-testid="stButton"] button p::before {
    content: "" !important;
    display: inline-block !important;
    width: 16px !important;
    height: 16px !important;
    background-repeat: no-repeat !important;
    background-position: center !important;
    background-size: contain !important;
    background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' fill='none' viewBox='0 0 24 24' stroke='%23E11D48' stroke-width='2' stroke-linecap='round' stroke-linejoin='round'%3E%3Cpath d='M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4'/%3E%3Cpolyline points='16 17 21 12 16 7'/%3E%3Cline x1='21' y1='12' x2='9' y2='12'/%3E%3C/svg%3E") !important;
}

/* 4 Chip lọc ngang */
div[class*="st-key-sub01_chip_"] div[data-testid="stButton"] button {
    min-height: 30px !important;
    height: 30px !important;
    padding: 0 7px !important;
    border-radius: 999px !important;
    box-shadow: none !important;
}
div[class*="st-key-sub01_chip_"] div[data-testid="stButton"] button p {
    font-size: 0.69rem !important;
    font-weight: 800 !important;
    white-space: nowrap !important;
}
div[class*="st-key-sub01_chip_"] div[data-testid="stButton"] button[kind="secondary"] {
    background-color: #FFFFFF !important;
    border: 1px solid #E5E7EB !important;
}
div[class*="st-key-sub01_chip_"] div[data-testid="stButton"] button[kind="secondary"] p {
    color: #374151 !important;
    font-weight: 700 !important;
}

/* Ô tìm kiếm bo tròn */
div[class*="st-key-sub01_search"] div[data-baseweb="input"] {
    background-color: #F7F8F5 !important;
    border: 1px solid #EAECE6 !important;
    border-radius: 999px !important;
    min-height: 38px !important;
    height: 38px !important;
    box-shadow: none !important;
}
div[class*="st-key-sub01_search"] input {
    background-color: transparent !important;
    font-size: 0.8rem !important;
    font-weight: 600 !important;
    color: #111827 !important;
    padding-left: 35px !important;
    background-repeat: no-repeat !important;
    background-position: 12px center !important;
    background-size: 13px 13px !important;
    background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' fill='none' viewBox='0 0 24 24' stroke='%239CA3AF' stroke-width='2'%3E%3Ccircle cx='11' cy='11' r='7'/%3E%3Cpath stroke-linecap='round' d='m20 20-3.5-3.5'/%3E%3C/svg%3E") !important;
}
div[class*="st-key-sub01_search"] input::placeholder {
    color: #9CA3AF !important;
}

/* Thẻ trạm (Hub Card) */
.figma-hub-card {
    background: #FFFFFF;
    border: 1px solid #ECEEF2;
    border-radius: 18px;
    padding: 14px 16px;
    margin-top: 2px;
    box-shadow: 0 2px 10px rgba(15, 23, 42, 0.03);
}
div[class*="st-key-sub01_open_hub_"] {
    margin-top: -116px !important;
    margin-bottom: 8px !important;
    height: 110px !important;
    position: relative !important;
    z-index: 10 !important;
}
div[class*="st-key-sub01_open_hub_"] div[data-testid="stButton"] button {
    height: 110px !important;
    min-height: 110px !important;
    opacity: 0 !important;
    cursor: pointer !important;
    border: none !important;
    box-shadow: none !important;
}

/* 3 Ô dịch vụ */
div[data-testid="stElementContainer"]:has(.figma-svc-card) {
    height: 110px !important;
    margin: 0 0 8px 0 !important;
    padding: 0 !important;
}
div[data-testid="stElementContainer"]:has(.figma-svc-card) > div[data-testid="stMarkdown"],
div[data-testid="stElementContainer"]:has(.figma-svc-card) [data-testid="stMarkdownContainer"] {
    height: 110px !important;
    margin: 0 !important;
    padding: 0 !important;
}
.figma-svc-card {
    box-sizing: border-box;
    height: 110px;
    border-radius: 18px;
    padding: 15px 16px;
    margin: 0 !important;
    display: flex;
    flex-direction: column;
    justify-content: space-between;
}
.figma-svc-active {
    background: #F7FEE7;
    border: 1.5px solid #95D622;
}
.figma-svc-inactive {
    background: #FFFFFF;
    border: 1px solid #E5E7EB;
}
div[class*="st-key-sub01_pick_svc_"] {
    margin-top: -124px !important;
    margin-bottom: 8px !important;
    height: 110px !important;
    position: relative !important;
    z-index: 10 !important;
}
div[class*="st-key-sub01_pick_svc_"] div[data-testid="stButton"] button {
    height: 110px !important;
    min-height: 110px !important;
    opacity: 0 !important;
    cursor: pointer !important;
    border: none !important;
    box-shadow: none !important;
}

/* 2 Thẻ lớn chọn loại xe ở màn Tìm xe phù hợp */
div[data-testid="stElementContainer"]:has(.figma-vtype-card) {
    height: 94px !important;
    margin: 0 !important;
    padding: 0 !important;
}
div[data-testid="stElementContainer"]:has(.figma-vtype-card) > div[data-testid="stMarkdown"],
div[data-testid="stElementContainer"]:has(.figma-vtype-card) [data-testid="stMarkdownContainer"] {
    height: 94px !important;
    margin: 0 !important;
    padding: 0 !important;
}
.figma-vtype-card {
    box-sizing: border-box;
    height: 94px;
    border-radius: 18px;
    padding: 13px 14px;
    display: flex;
    flex-direction: column;
    justify-content: space-between;
}
.figma-vtype-active {
    background: #F7FEE7;
    border: 1.5px solid #95D622;
}
.figma-vtype-inactive {
    background: #FFFFFF;
    border: 1px solid #E5E7EB;
}
div[class*="st-key-sub01_vtype_"] {
    margin-top: -100px !important;
    margin-bottom: 0 !important;
    height: 94px !important;
    position: relative !important;
    z-index: 10 !important;
}
div[class*="st-key-sub01_vtype_"] div[data-testid="stButton"] button {
    height: 94px !important;
    min-height: 94px !important;
    opacity: 0 !important;
    cursor: pointer !important;
    border: none !important;
    box-shadow: none !important;
}

/* Thẻ chọn trạm ở màn Tìm xe phù hợp */
div[data-testid="stElementContainer"]:has(.figma-fhub-card) {
    height: 64px !important;
    margin: 0 0 8px 0 !important;
    padding: 0 !important;
}
div[data-testid="stElementContainer"]:has(.figma-fhub-card) > div[data-testid="stMarkdown"],
div[data-testid="stElementContainer"]:has(.figma-fhub-card) [data-testid="stMarkdownContainer"] {
    height: 64px !important;
    margin: 0 !important;
    padding: 0 !important;
}
.figma-fhub-card {
    box-sizing: border-box;
    height: 64px;
    border-radius: 16px;
    padding: 12px 14px;
    margin: 0 !important;
    display: flex;
    flex-direction: column;
    justify-content: center;
}
.figma-fhub-active {
    background: #F7FEE7;
    border: 1.5px solid #95D622;
}
.figma-fhub-inactive {
    background: #FFFFFF;
    border: 1px solid #E5E7EB;
}
div[class*="st-key-sub01_pick_fhub_"] {
    margin-top: -78px !important;
    margin-bottom: 8px !important;
    height: 64px !important;
    position: relative !important;
    z-index: 10 !important;
}
div[class*="st-key-sub01_pick_fhub_"] div[data-testid="stButton"] button {
    height: 64px !important;
    min-height: 64px !important;
    opacity: 0 !important;
    cursor: pointer !important;
}

/* Cụm chân trang sát đáy khung điện thoại */
div[data-testid="stElementContainer"]:has(.figma-detail-dock) {
    margin-top: auto !important;
    padding-top: 8px !important;
}
.figma-detail-dock {
    background: #FFFFFF;
    border-top: 1px solid #F1F5F9;
    box-shadow: 0 -6px 18px rgba(15, 23, 42, 0.04);
    margin: 0 -18px 6px -18px;
    padding: 11px 18px 8px 18px;
}

/* Màn Đặt chỗ thành công */
div[data-testid="stElementContainer"]:has(.figma-success-body) {
    flex: 1 1 auto !important;
    display: flex !important;
    flex-direction: column !important;
    margin-bottom: 10px !important;
}
div[data-testid="stElementContainer"]:has(.figma-success-body) > div[data-testid="stMarkdown"],
div[data-testid="stElementContainer"]:has(.figma-success-body) [data-testid="stMarkdownContainer"] {
    flex: 1 1 auto !important;
    display: flex !important;
    flex-direction: column !important;
}
.figma-success-body {
    flex: 1 1 auto;
    display: flex;
    flex-direction: column;
}
.figma-success-card {
    flex: 1 1 auto;
    background: #FFFFFF;
    border: 1px solid #ECEEF2;
    border-radius: 22px;
    padding: 18px 16px 20px 16px;
    box-shadow: 0 4px 18px rgba(15, 23, 42, 0.04);
    display: flex;
    flex-direction: column;
    justify-content: space-between;
}

/* Badges & Metrics */
.hub-idx-pill {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    width: 26px;
    height: 26px;
    border-radius: 8px;
    background: #F3F4F6;
    color: #111827;
    font-weight: 800;
    font-size: 11.5px;
    margin-right: 10px;
    flex-shrink: 0;
}
.badge-green {
    background-color: #DCFCE7;
    color: #15803D;
    padding: 3.5px 10px;
    border-radius: 999px;
    font-size: 10.5px;
    font-weight: 800;
    white-space: nowrap;
}
.badge-pink {
    background-color: #FFE4E6;
    color: #E11D48;
    padding: 3.5px 10px;
    border-radius: 999px;
    font-size: 10.5px;
    font-weight: 800;
    white-space: nowrap;
}
.metric-grid {
    display: grid;
    grid-template-columns: repeat(3, 1fr);
    gap: 8px;
    margin-top: 11px;
}
.metric-box {
    background: #F6F7F9;
    border-radius: 12px;
    padding: 9px 5px;
    text-align: center;
}
.metric-lbl {
    font-size: 10px;
    color: #8C93A0;
    font-weight: 600;
    margin-bottom: 2px;
}
.metric-num {
    font-size: 14px;
    font-weight: 800;
    color: #111827;
}

/* BOTTOM NAVIGATION BAR 4 NÚT XÍCH SÁT ĐÁY KHUNG ĐIỆN THOẠI */
div[data-testid="stHorizontalBlock"]:has(div[class*="st-key-sub01_nav_"]) {
    position: sticky !important;
    bottom: 0 !important;
    z-index: 60 !important;
    box-sizing: border-box !important;
    width: calc(100% + 36px) !important;
    max-width: calc(100% + 36px) !important;
    background: #FFFFFF !important;
    border-top: 1px solid #F1F5F9 !important;
    margin: 12px -18px 0 -18px !important;
    padding: 8px 14px 12px 14px !important;
    display: grid !important;
    grid-template-columns: repeat(4, 1fr) !important;
    gap: 6px !important;
    box-shadow: 0 -4px 14px rgba(15, 23, 42, 0.04) !important;
}
div[data-testid="stHorizontalBlock"]:has(div[class*="st-key-sub01_nav_"]) > div[data-testid="stColumn"] {
    width: 100% !important;
    min-width: 0 !important;
}
div[class*="st-key-sub01_nav_"] div[data-testid="stButton"] button {
    width: 100% !important;
    min-height: 52px !important;
    height: 52px !important;
    border-radius: 14px !important;
    border: none !important;
    box-shadow: none !important;
    padding: 27px 2px 5px 2px !important;
    display: flex !important;
    align-items: flex-end !important;
    justify-content: center !important;
    background-repeat: no-repeat !important;
    background-position: center 7px !important;
    background-size: 18px 18px !important;
}
div[class*="st-key-sub01_nav_"] div[data-testid="stButton"] button[kind="primary"] {
    background-color: #A3E635 !important;
}
div[class*="st-key-sub01_nav_"] div[data-testid="stButton"] button[kind="secondary"] {
    background-color: transparent !important;
}
div[class*="st-key-sub01_nav_"] div[data-testid="stButton"] button[kind="secondary"]:hover {
    background-color: #F8FAFC !important;
}
div[class*="st-key-sub01_nav_"] div[data-testid="stButton"] button p {
    font-size: 10.5px !important;
    line-height: 1.15 !important;
    margin: 0 !important;
    white-space: nowrap !important;
}
div[class*="st-key-sub01_nav_"] div[data-testid="stButton"] button[kind="primary"] p {
    color: #1F2937 !important;
    font-weight: 800 !important;
}
div[class*="st-key-sub01_nav_"] div[data-testid="stButton"] button[kind="secondary"] p {
    color: #4B5563 !important;
    font-weight: 700 !important;
}

div[class*="st-key-sub01_nav_explore"] div[data-testid="stButton"] button {
    background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' fill='none' viewBox='0 0 24 24' stroke='%231F2937' stroke-width='1.8'%3E%3Cpath stroke-linecap='round' stroke-linejoin='round' d='M12 21s-6-5.33-6-10a6 6 0 1 1 12 0c0 4.67-6 10-6 10z'/%3E%3Ccircle cx='12' cy='11' r='2.2'/%3E%3C/svg%3E") !important;
}
div[class*="st-key-sub01_nav_mine"] div[data-testid="stButton"] button {
    background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' fill='none' viewBox='0 0 24 24' stroke='%231F2937' stroke-width='1.8'%3E%3Cpath stroke-linecap='round' stroke-linejoin='round' d='M6 4h12a1 1 0 0 1 1 1v15l-7-4-7 4V5a1 1 0 0 1 1-1z'/%3E%3C/svg%3E") !important;
}
div[class*="st-key-sub01_nav_park"] div[data-testid="stButton"] button {
    background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' fill='none' viewBox='0 0 24 24' stroke='%231F2937' stroke-width='1.8'%3E%3Cpath stroke-linecap='round' stroke-linejoin='round' d='M13 2L4 14h7l-1 8 9-12h-7l1-8z'/%3E%3C/svg%3E") !important;
}
div[class*="st-key-sub01_nav_profile"] div[data-testid="stButton"] button {
    background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' fill='none' viewBox='0 0 24 24' stroke='%231F2937' stroke-width='1.8'%3E%3Cpath stroke-linecap='round' stroke-linejoin='round' d='M20 21a8 8 0 0 0-16 0'/%3E%3Ccircle cx='12' cy='8' r='4'/%3E%3C/svg%3E") !important;
}
</style>
"""


def _render_figma_map() -> None:
    map_html = (
        '<div style="position:relative; height:112px; background:#EDF1E5; '
        'border-radius:18px; margin:6px 0 10px 0; overflow:hidden;">'
        '<div style="position:absolute; left:52px; top:61px; width:280px; height:2.5px; background:#CFD8BE; transform:rotate(-5.5deg); transform-origin:left center;"></div>'
        '<div style="position:absolute; left:134px; top:36px; width:2.5px; height:40px; background:#CFD8BE;"></div>'
        '<div style="position:absolute; left:22px; top:48px; width:26px; height:26px; border-radius:50%; background:#646464; border:2.5px solid #FFFFFF; color:#FFFFFF; font-size:11px; font-weight:800; display:flex; align-items:center; justify-content:center; box-shadow:0 2px 5px rgba(0,0,0,0.10);">1</div>'
        '<div style="position:absolute; left:121px; top:11px; width:26px; height:26px; border-radius:50%; background:#646464; border:2.5px solid #FFFFFF; color:#FFFFFF; font-size:11px; font-weight:800; display:flex; align-items:center; justify-content:center; box-shadow:0 2px 5px rgba(0,0,0,0.10);">2</div>'
        '<div style="position:absolute; left:123px; top:71px; width:26px; height:26px; border-radius:50%; background:#646464; border:2.5px solid #FFFFFF; color:#FFFFFF; font-size:11px; font-weight:800; display:flex; align-items:center; justify-content:center; box-shadow:0 2px 5px rgba(0,0,0,0.10);">3</div>'
        '<div style="position:absolute; left:218px; top:48px; width:26px; height:26px; border-radius:50%; background:#646464; border:2.5px solid #FFFFFF; color:#FFFFFF; font-size:11px; font-weight:800; display:flex; align-items:center; justify-content:center; box-shadow:0 2px 5px rgba(0,0,0,0.10);">4</div>'
        '<div style="position:absolute; left:302px; top:57px; width:26px; height:26px; border-radius:50%; background:#646464; border:2.5px solid #FFFFFF; color:#FFFFFF; font-size:11px; font-weight:800; display:flex; align-items:center; justify-content:center; box-shadow:0 2px 5px rgba(0,0,0,0.10);">5</div>'
        '</div>'
    )
    st.markdown(map_html, unsafe_allow_html=True)


def _render_bottom_nav(active_tab: str = "explore") -> None:
    nav_items = [
        ("explore", "Khám phá"),
        ("mine", "Của tôi"),
        ("park", "Đỗ & Sạc"),
        ("profile", "Hồ sơ"),
    ]
    cols = st.columns(4)
    for col, (key, label) in zip(cols, nav_items):
        with col:
            is_active = active_tab == key
            if st.button(
                label,
                key=f"sub01_nav_{key}",
                type="primary" if is_active else "secondary",
                use_container_width=True,
            ):
                if key == "park":
                    _navigate_to_sub03(st.session_state.get("sub01_selected_hub"))
                else:
                    st.session_state["sub01_screen"] = key
                    st.rerun()


def _render_figma_mine_card(state: dict[str, Any], user: dict[str, Any], reservation: dict[str, Any]) -> None:
    hub_map = {_hub_id(h): _hub_name(h) for h in state.get("hubs", [])}
    hub_name = hub_map.get(str(reservation.get("hub_id", "")), str(reservation.get("hub_id", "")))
    canon_t = _canonical_vtype(reservation.get("vehicle_type"))
    pickup_code = str(reservation.get("pickup_code") or "------")
    spaced_code = " ".join(list(pickup_code))
    expires_raw = str(reservation.get("expires_at") or "")
    expires_hhmm = expires_raw[11:16] if len(expires_raw) >= 16 else expires_raw
    deadline_txt = f"{expires_hhmm} hôm nay" if expires_hhmm else "Trong 15 phút"
    rid = _res_id(reservation)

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
    copy_svg = (
        '<svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="#4B5563" '
        'stroke-width="2" stroke-linecap="round" stroke-linejoin="round">'
        '<rect x="9" y="9" width="13" height="13" rx="2" ry="2"/>'
        '<path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/></svg>'
    )

    card_html = (
        f'<div style="background:#FFFFFF; border:1px solid #ECEEF2; border-radius:22px; padding:16px; margin-bottom:10px; box-shadow:0 3px 14px rgba(15,23,42,0.03);">'
        f'<div style="display:flex; justify-content:space-between; align-items:flex-start;">'
        f'<div>'
        f'<div style="font-size:10.5px; font-weight:700; color:#9CA3AF; letter-spacing:0.4px;">MÃ: {rid}</div>'
        f'<div style="font-size:17px; font-weight:800; color:#111827; margin-top:2px;">{hub_name}</div>'
        f'</div>'
        f'<span style="width:36px; height:36px; border-radius:11px; background:#F3F4F6; display:inline-flex; align-items:center; justify-content:center;">{veh_badge_svg}</span>'
        f'</div>'
        f'<div style="background:#F8FAFC; border-radius:14px; padding:12px 14px; margin:12px 0;">'
        f'<div style="font-size:9.5px; font-weight:700; color:#6B7280; letter-spacing:0.4px;">MÃ NHẬN XE (PICKUP CODE)</div>'
        f'<div style="display:flex; justify-content:space-between; align-items:center; margin-top:4px;">'
        f'<span style="font-size:24px; font-weight:900; letter-spacing:3px; color:#111827; font-family:monospace;">{spaced_code}</span>'
        f'<span style="background:#FFFFFF; border:1px solid #E5E7EB; border-radius:8px; padding:4px 9px; font-size:11px; font-weight:700; color:#374151; display:inline-flex; align-items:center; gap:4px;">{copy_svg} Sao chép</span>'
        f'</div>'
        f'</div>'
        f'<div style="display:flex; justify-content:space-between; align-items:center; font-size:12px; padding-top:2px;">'
        f'<span style="color:#6B7280; font-weight:600;">Hạn chót đến trạm:</span>'
        f'<span style="color:#111827; font-weight:800;">{deadline_txt}</span>'
        f'</div>'
        f'</div>'
    )
    st.markdown(card_html, unsafe_allow_html=True)

    if st.button("Quét mã QR nhận xe tại trạm", key="sub01_btn_unlock", type="primary", use_container_width=True):
        _navigate_to_sub02(reservation, pickup_code, rid)

    if st.button("✕ Hủy đặt chỗ", key="sub01_btn_cancel", type="secondary", use_container_width=True):
        ok, msg = _cancel_reservation_safe(state, rid, actor=_full_name(user))
        if ok:
            st.toast(msg)
            st.rerun()
        else:
            st.error(msg)


def _render_active_reservation_banner(state: dict[str, Any], user: dict[str, Any], reservation: dict[str, Any]) -> None:
    hub_map = {_hub_id(h): _hub_name(h) for h in state.get("hubs", [])}
    hub_name = hub_map.get(str(reservation.get("hub_id", "")), str(reservation.get("hub_id", "")))
    canon_t = _canonical_vtype(reservation.get("vehicle_type"))
    v_label = "Xe đạp điện" if canon_t == "E_BIKE" else "Xe máy điện"
    pickup_code = str(reservation.get("pickup_code") or "------")
    expires_raw = str(reservation.get("expires_at") or "")
    expires_hhmm = expires_raw[11:16] if len(expires_raw) >= 16 else expires_raw
    rid = _res_id(reservation)

    card_html = (
        f'<div style="background:#FFF1F2; border:1px solid #FECDD3; border-radius:18px; padding:13px 15px; margin-bottom:8px;">'
        f'<div style="display:flex; justify-content:space-between; align-items:center;">'
        f'<span style="font-size:10.5px; font-weight:700; color:#6B7280;">MÃ: {rid}</span>'
        f'<span class="badge-green">● Đang giữ chỗ</span>'
        f'</div>'
        f'<div style="font-size:15px; font-weight:800; color:#111827; margin-top:3px;">{hub_name}</div>'
        f'<div style="font-size:11.5px; color:#4B5563;">Loại xe: <b>{v_label}</b></div>'
        f'<div style="background:#FFFFFF; border:1px dashed #CBD5E1; border-radius:12px; padding:9px 12px; margin-top:8px;">'
        f'<div style="font-size:9.5px; font-weight:700; color:#6B7280; letter-spacing:0.4px;">MÃ NHẬN XE (PICKUP CODE)</div>'
        f'<div style="display:flex; justify-content:space-between; align-items:center; margin-top:2px;">'
        f'<span style="font-size:22px; font-weight:800; letter-spacing:4px; color:#111827; font-family:monospace;">{pickup_code}</span>'
        f'<span style="font-size:11px; font-weight:700; color:#15803D;">Hạn: {expires_hhmm}</span>'
        f'</div>'
        f'</div>'
        f'</div>'
    )
    st.markdown(card_html, unsafe_allow_html=True)
    c1, c2 = st.columns(2)
    with c1:
        if st.button("Nhận xe & Mở khóa", key="sub01_top_unlock", type="primary", use_container_width=True):
            _navigate_to_sub02(reservation, pickup_code, rid)
    with c2:
        if st.button("Hủy đặt chỗ", key="sub01_top_cancel", type="secondary", use_container_width=True):
            ok, msg = _cancel_reservation_safe(state, rid, actor=_full_name(user),)
            if ok:
                st.toast(msg)
                st.rerun()
            else:
                st.error(msg)


def render(state: dict[str, Any], user: dict[str, Any]) -> None:
    st.markdown(_SUB01_FIGMA_CSS, unsafe_allow_html=True)
    _expire_reservations_safe(state)

    hubs = state.get("hubs", [])
    hub_map = {_hub_id(h): h for h in hubs}
    uid = _user_id(user)
    full_name = _full_name(user)
    greeting_name = _short_greeting_name(full_name)
    initials = _user_initials(full_name)

    st.session_state.setdefault("sub01_screen", "explore")
    st.session_state.setdefault("sub01_chip", "Tất cả")
    st.session_state.setdefault("sub01_service_idx", 0)
    st.session_state.setdefault("sub01_find_vtype", "E_BIKE")
    if "sub01_selected_hub" not in st.session_state or st.session_state["sub01_selected_hub"] not in hub_map:
        st.session_state["sub01_selected_hub"] = _hub_id(hubs[0]) if hubs else None

    active_rsv = _get_active_reservation_safe(state, uid)
    screen = st.session_state["sub01_screen"]

    # =========================================================================
    # MÀN HÌNH 1: KHÁM PHÁ (Mobility Hub)
    # =========================================================================
    if screen == "explore":
        if active_rsv:
            _render_active_reservation_banner(state, user, active_rsv)

        c_left, c_btn, c_ava = st.columns([2.55, 1.15, 0.52], vertical_alignment="center")
        with c_left:
            st.markdown(
                f'<div style="padding:2px 0 4px 0; overflow:visible;">'
                f'<div style="font-size:11.5px; color:#6B7280; font-weight:600; line-height:1.3;">Xin chào, {greeting_name}</div>'
                f'<div style="font-size:20.5px; font-weight:900; color:#111827; line-height:1.35; letter-spacing:-0.02em; padding-bottom:2px;">Mobility Hub</div>'
                f'</div>',
                unsafe_allow_html=True,
            )
        with c_btn:
            if st.button("Tìm xe", key="sub01_top_find", type="primary"):
                st.session_state["sub01_screen"] = "find_vehicle"
                st.rerun()
        with c_ava:
            if st.button(initials, key="sub01_top_ava", type="secondary"):
                st.session_state["sub01_screen"] = "profile"
                st.rerun()

        search_q = st.text_input("Tìm trạm", placeholder="Tìm trạm", key="sub01_search", label_visibility="collapsed")

        chips = ["Tất cả", "Còn xe", "Còn chỗ đỗ", "Có cổng sạc"]
        chip_cols = st.columns([0.9, 0.95, 1.25, 1.32])
        for i, label in enumerate(chips):
            with chip_cols[i]:
                is_sel = st.session_state["sub01_chip"] == label
                if st.button(
                    label,
                    key=f"sub01_chip_{i}",
                    type="primary" if is_sel else "secondary",
                    use_container_width=True,
                ):
                    st.session_state["sub01_chip"] = label
                    st.rerun()

        _render_figma_map()

        st.markdown(
            "<div style='font-size:11px; font-weight:800; color:#111827; letter-spacing:0.4px; margin:2px 0 4px 0;'>DANH SÁCH TRẠM</div>",
            unsafe_allow_html=True,
        )

        active_chip = st.session_state["sub01_chip"]
        shown_count = 0
        for idx, hub in enumerate(hubs, start=1):
            hid = _hub_id(hub)
            hname = _hub_name(hub)
            if search_q and search_q.strip().lower() not in hname.lower():
                continue

            counts = _count_hub_resources(state, hid)
            if active_chip == "Còn xe" and counts["veh_avail"] == 0:
                continue
            if active_chip == "Còn chỗ đỗ" and counts["park_avail"] == 0:
                continue
            if active_chip == "Có cổng sạc" and counts["chg_avail"] == 0:
                continue

            shown_count += 1
            is_low = counts["veh_avail"] <= 2
            badge_html = (
                "<span class='badge-pink'>Sắp hết xe</span>"
                if is_low
                else "<span class='badge-green'>Còn xe</span>"
            )

            hub_card_html = (
                f'<div class="figma-hub-card">'
                f'<div style="display:flex; justify-content:space-between; align-items:center;">'
                f'<div><span class="hub-idx-pill">{idx}</span><span style="font-weight:800; font-size:13.5px; color:#111827;">{hname}</span></div>'
                f'{badge_html}'
                f'</div>'
                f'<div class="metric-grid">'
                f'<div class="metric-box"><div class="metric-lbl">Xe khả dụng</div><div class="metric-num">{counts["veh_avail"]}/{counts["veh_total"]}</div></div>'
                f'<div class="metric-box"><div class="metric-lbl">Chỗ đỗ trống</div><div class="metric-num">{counts["park_avail"]}/{counts["park_total"]}</div></div>'
                f'<div class="metric-box"><div class="metric-lbl">Chỗ sạc trống</div><div class="metric-num">{counts["chg_avail"]}/{counts["chg_total"]}</div></div>'
                f'</div>'
                f'</div>'
            )
            st.markdown(hub_card_html, unsafe_allow_html=True)
            if st.button(" ", key=f"sub01_open_hub_{hid}_{idx}", use_container_width=True):
                st.session_state["sub01_selected_hub"] = hid
                st.session_state["sub01_screen"] = "hub_detail"
                st.rerun()

        if shown_count == 0:
            st.info("Không tìm thấy trạm phù hợp với bộ lọc hiện tại.")

        _render_bottom_nav("explore")

    # =========================================================================
    # MÀN HÌNH 2: CHI TIẾT TRẠM & ĐẶT CHỖ
    # =========================================================================
    elif screen == "hub_detail":
        hid = st.session_state["sub01_selected_hub"]
        hub = hub_map.get(hid, hubs[0])
        hid = _hub_id(hub)
        hname = _hub_name(hub)
        hub_idx = next((i for i, h in enumerate(hubs, 1) if _hub_id(h) == hid), 1)
        counts = _count_hub_resources(state, hid)

        c_back, c_head = st.columns([0.55, 3.45], vertical_alignment="center")
        with c_back:
            if st.button(" ", key="sub01_back_detail"):
                st.session_state["sub01_screen"] = "explore"
                st.rerun()
        with c_head:
            st.markdown(
                "<div style='font-size:17.5px; font-weight:800; color:#111827; line-height:1.25;'>Chi tiết trạm & Đặt chỗ</div>",
                unsafe_allow_html=True,
            )

        is_low = counts["veh_avail"] <= 2
        badge_html = "<span class='badge-pink'>Sắp hết xe</span>" if is_low else "<span class='badge-green'>Còn xe</span>"

        detail_hub_html = (
            f'<div class="figma-hub-card" style="margin-bottom:4px;">'
            f'<div style="display:flex; justify-content:space-between; align-items:center;">'
            f'<div><span class="hub-idx-pill">{hub_idx}</span><span style="font-weight:800; font-size:14px; color:#111827;">{hname}</span></div>'
            f'{badge_html}'
            f'</div>'
            f'<div class="metric-grid">'
            f'<div class="metric-box"><div class="metric-lbl">Xe khả dụng</div><div class="metric-num">{counts["veh_avail"]}/{counts["veh_total"]}</div></div>'
            f'<div class="metric-box"><div class="metric-lbl">Chỗ đỗ trống</div><div class="metric-num">{counts["park_avail"]}/{counts["park_total"]}</div></div>'
            f'<div class="metric-box"><div class="metric-lbl">Chỗ sạc trống</div><div class="metric-num">{counts["chg_avail"]}/{counts["chg_total"]}</div></div>'
            f'</div>'
            f'</div>'
        )
        st.markdown(detail_hub_html, unsafe_allow_html=True)

        st.markdown(
            "<div style='font-size:13.5px; font-weight:800; color:#111827; letter-spacing:0.4px; margin:12px 0 8px 0;'>CHỌN DỊCH VỤ CẦN ĐẶT</div>",
            unsafe_allow_html=True,
        )

        ebike_svg = (
            '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="#475569" '
            'stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">'
            '<circle cx="5.5" cy="17.5" r="3"/><circle cx="18.5" cy="17.5" r="3"/>'
            '<circle cx="14.5" cy="5.5" r="1.5" fill="#475569" stroke="none"/>'
            '<path d="M12 17.5V14l-3-3 4-3 2 3h3"/><path d="M9.5 14 7 17.5"/></svg>'
        )
        escooter_svg = (
            '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="#9A7B0C" '
            'stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">'
            '<circle cx="6" cy="17.5" r="2.8"/><circle cx="18.5" cy="17.5" r="2.8"/>'
            '<path d="M8.8 17.5h6.9"/><path d="M4.5 15c.6-2 2.2-3 4-3H11l1.2 3.5"/>'
            '<path d="M14.5 6.5h2.2l1.8 8.2"/><path d="M13.5 6.5h2"/><path d="M6.2 12h4.2"/></svg>'
        )
        charger_svg = (
            '<svg width="19" height="19" viewBox="0 0 24 24" fill="#FACC15" stroke="#FACC15" '
            'stroke-width="1.2" stroke-linecap="round" stroke-linejoin="round">'
            '<polygon points="13 2 4 14 12 14 11 22 20 10 12 10 13 2"/></svg>'
        )

        services = [
            {
                "icon_svg": ebike_svg,
                "icon_bg": "#EEF2F6",
                "title": "Xe đạp điện",
                "sub_label": "Giá thuê:",
                "price_html": "<b style='color:#111827;'>2.000đ</b> / 15 phút",
                "vtype": "E_BIKE",
            },
            {
                "icon_svg": escooter_svg,
                "icon_bg": "#F8F5E4",
                "title": "Xe máy điện",
                "sub_label": "Giá thuê:",
                "price_html": "<b style='color:#111827;'>5.000đ</b> / 15 phút",
                "vtype": "E_SCOOTER",
            },
            {
                "icon_svg": charger_svg,
                "icon_bg": "#FAF8EC",
                "title": "Trụ sạc xe cá nhân",
                "sub_label": "Đơn giá điện:",
                "price_html": "<b style='color:#111827;'>1.000đ</b> / kWh",
                "vtype": "CHARGER",
            },
        ]

        sel_idx = st.session_state["sub01_service_idx"]
        for i, item in enumerate(services):
            is_active = sel_idx == i
            card_cls = "figma-svc-card figma-svc-active" if is_active else "figma-svc-card figma-svc-inactive"
            radio_html = (
                "<span style='width:20px; height:20px; border-radius:50%; border:2px solid #95D622; display:inline-flex; align-items:center; justify-content:center; flex-shrink:0;'>"
                "<span style='width:9px; height:9px; border-radius:50%; background:#4D7C0F;'></span></span>"
                if is_active
                else "<span style='width:20px; height:20px; border-radius:50%; border:1.5px solid #CBD5E1; display:inline-block; flex-shrink:0;'></span>"
            )
            svc_html = (
                f'<div class="{card_cls}">'
                f'<div style="display:flex; justify-content:space-between; align-items:center;">'
                f'<div style="display:flex; align-items:center;">'
                f'<span style="width:40px; height:40px; border-radius:11px; background:{item["icon_bg"]}; display:inline-flex; align-items:center; justify-content:center; margin-right:12px;">{item["icon_svg"]}</span>'
                f'<span style="font-weight:800; font-size:14.5px; color:#111827;">{item["title"]}</span>'
                f'</div>'
                f'{radio_html}'
                f'</div>'
                f'<div style="display:flex; justify-content:space-between; align-items:center; font-size:12px; color:#9CA3AF;">'
                f'<span>{item["sub_label"]}</span><span>{item["price_html"]}</span>'
                f'</div>'
                f'</div>'
            )
            st.markdown(svc_html, unsafe_allow_html=True)
            if st.button(" ", key=f"sub01_pick_svc_{i}", use_container_width=True):
                if not is_active:
                    st.session_state["sub01_service_idx"] = i
                    st.rerun()

        chosen = services[sel_idx]
        dock_html = (
            f'<div class="figma-detail-dock">'
            f'<div style="display:flex; justify-content:space-between; align-items:center;">'
            f'<div style="line-height:1.2;">'
            f'<div style="font-size:10.5px; color:#9CA3AF; font-weight:600; margin:0;">Dịch vụ đã chọn:</div>'
            f'<div style="font-size:13.5px; font-weight:800; color:#111827; margin-top:2px;">{chosen["title"]}</div>'
            f'</div>'
            f'<div style="text-align:right; line-height:1.2;">'
            f'<div style="font-size:10.5px; color:#9CA3AF; font-weight:600; margin:0;">Tạm giữ chỗ:</div>'
            f'<div style="font-size:13.5px; font-weight:800; color:#16A34A; margin-top:2px;">0đ (Miễn phí 15p)</div>'
            f'</div>'
            f'</div>'
            f'</div>'
        )
        st.markdown(dock_html, unsafe_allow_html=True)

        if chosen["vtype"] == "CHARGER":
            if st.button("Chuyển sang Đỗ & Sạc xe cá nhân  →", key="sub01_goto_sub03", type="primary", use_container_width=True):
                _navigate_to_sub03(hid)
        else:
            if st.button(
                "Xác nhận đặt giữ xe ngay  →",
                key="sub01_confirm_detail",
                type="primary",
                use_container_width=True,
                disabled=bool(active_rsv),
            ):
                ok, msg, rsv_obj = _create_reservation_safe(state, uid, hid, chosen["vtype"])
                if ok:
                    if rsv_obj:
                        st.session_state["sub01_last_rsv"] = rsv_obj
                    st.session_state["sub01_screen"] = "booking_success"
                    st.rerun()
                else:
                    st.error(msg)

        st.markdown("<div style='height:12px;'></div>", unsafe_allow_html=True)

    # =========================================================================
    # MÀN HÌNH 3: TÌM XE PHÙ HỢP
    # =========================================================================
    elif screen == "find_vehicle":
        c_back, c_head = st.columns([0.55, 3.45], vertical_alignment="center")
        with c_back:
            if st.button(" ", key="sub01_back_find"):
                st.session_state["sub01_screen"] = "explore"
                st.rerun()
        with c_head:
            st.markdown(
                "<div style='font-size:18.5px; font-weight:800; color:#111827; line-height:1.25;'>Tìm xe phù hợp</div>",
                unsafe_allow_html=True,
            )

        ebike_svg = (
            '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="#374151" '
            'stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">'
            '<circle cx="5.5" cy="17.5" r="3"/><circle cx="18.5" cy="17.5" r="3"/>'
            '<circle cx="14.5" cy="5.5" r="1.5" fill="#374151" stroke="none"/>'
            '<path d="M12 17.5V14l-3-3 4-3 2 3h3"/><path d="M9.5 14 7 17.5"/></svg>'
        )
        escooter_svg = (
            '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="#9A7B0C" '
            'stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">'
            '<circle cx="6" cy="17.5" r="2.8"/><circle cx="18.5" cy="17.5" r="2.8"/>'
            '<path d="M8.8 17.5h6.9"/><path d="M4.5 15c.6-2 2.2-3 4-3H11l1.2 3.5"/>'
            '<path d="M14.5 6.5h2.2l1.8 8.2"/><path d="M13.5 6.5h2"/><path d="M6.2 12h4.2"/></svg>'
        )
        tick_svg = (
            '<svg width="11" height="11" viewBox="0 0 24 24" fill="none" stroke="#FFFFFF" '
            'stroke-width="3" stroke-linecap="round" stroke-linejoin="round">'
            '<polyline points="20 6 9 17 4 12"/></svg>'
        )

        target_vtype = st.session_state["sub01_find_vtype"]
        vtype_cards = [
            ("E_BIKE", "ebike", "Xe đạp điện", "2.000đ", "/15p", ebike_svg),
            ("E_SCOOTER", "escooter", "Xe máy điện", "5.000đ", "/15p", escooter_svg),
        ]

        vc1, vc2 = st.columns(2)
        for col, (vt_code, vt_key, vt_title, vt_price, vt_unit, vt_svg) in zip([vc1, vc2], vtype_cards):
            with col:
                is_sel = target_vtype == vt_code
                c_cls = "figma-vtype-card figma-vtype-active" if is_sel else "figma-vtype-card figma-vtype-inactive"
                badge_dot = (
                    f"<span style='width:20px; height:20px; border-radius:50%; background:#84CC16; display:inline-flex; align-items:center; justify-content:center;'>{tick_svg}</span>"
                    if is_sel
                    else "<span style='width:20px; height:20px; border-radius:50%; border:1.5px solid #D1D5DB; display:inline-block;'></span>"
                )
                vt_html = (
                    f'<div class="{c_cls}">'
                    f'<div style="display:flex; justify-content:space-between; align-items:center;">'
                    f'<span>{vt_svg}</span>{badge_dot}'
                    f'</div>'
                    f'<div>'
                    f'<div style="font-size:14px; font-weight:800; color:#111827;">{vt_title}</div>'
                    f'<div style="font-size:12px; color:#9CA3AF; margin-top:2px;"><b style="color:#111827;">{vt_price}</b>{vt_unit}</div>'
                    f'</div>'
                    f'</div>'
                )
                st.markdown(vt_html, unsafe_allow_html=True)
                if st.button(" ", key=f"sub01_vtype_{vt_key}", use_container_width=True):
                    if not is_sel:
                        st.session_state["sub01_find_vtype"] = vt_code
                        st.rerun()

        st.markdown(
            "<div style='display:flex; justify-content:space-between; align-items:center; margin:14px 0 8px 0;'>"
            "<span style='font-size:11.5px; font-weight:800; color:#111827; letter-spacing:0.4px;'>HUB CÒN XE</span>"
            "<span class='badge-green'>Gần nhất trước</span>"
            "</div>",
            unsafe_allow_html=True,
        )

        avail_hubs: list[tuple[int, dict[str, Any], int]] = []
        for idx, h in enumerate(hubs, start=1):
            cnt = len(_get_available_vehicles_safe(state, hub_id=_hub_id(h), vehicle_type=target_vtype))
            if cnt > 0:
                avail_hubs.append((idx, h, cnt))

        if not avail_hubs:
            st.warning("Hiện chưa có trạm nào còn loại xe này.")
        else:
            valid_hids = [_hub_id(x[1]) for x in avail_hubs]
            if "sub01_find_hub" not in st.session_state or st.session_state["sub01_find_hub"] not in valid_hids:
                st.session_state["sub01_find_hub"] = valid_hids[0]

            for idx, h, cnt in avail_hubs:
                hid = _hub_id(h)
                hname = _hub_name(h)
                is_sel = st.session_state["sub01_find_hub"] == hid
                card_cls = "figma-fhub-card figma-fhub-active" if is_sel else "figma-fhub-card figma-fhub-inactive"
                idx_bg = "#A3E635" if is_sel else "#F3F4F6"
                radio_dot = (
                    "<span style='width:20px; height:20px; border-radius:50%; border:2px solid #95D622; display:inline-flex; align-items:center; justify-content:center; flex-shrink:0;'>"
                    "<span style='width:9px; height:9px; border-radius:50%; background:#4D7C0F;'></span></span>"
                    if is_sel
                    else "<span style='width:20px; height:20px; border-radius:50%; border:1.5px solid #D1D5DB; display:inline-block; flex-shrink:0;'></span>"
                )
                fhub_html = (
                    f'<div class="{card_cls}">'
                    f'<div style="display:flex; justify-content:space-between; align-items:center;">'
                    f'<div style="display:flex; align-items:center;">'
                    f'<span class="hub-idx-pill" style="background:{idx_bg};">{idx}</span>'
                    f'<span style="font-weight:800; font-size:14px; color:#111827;">{hname}</span>'
                    f'</div>'
                    f'{radio_dot}'
                    f'</div>'
                    f'</div>'
                )
                st.markdown(fhub_html, unsafe_allow_html=True)
                if st.button(" ", key=f"sub01_pick_fhub_{hid}", use_container_width=True):
                    if not is_sel:
                        st.session_state["sub01_find_hub"] = hid
                        st.rerun()

            picked_hid = st.session_state["sub01_find_hub"]
            picked_name = _hub_name(hub_map[picked_hid])

            find_dock_html = (
                f'<div class="figma-detail-dock">'
                f'<div style="display:flex; justify-content:space-between; align-items:center;">'
                f'<div style="line-height:1.2;">'
                f'<div style="font-size:10.5px; color:#9CA3AF; font-weight:600; margin:0;">Trạm đang chọn:</div>'
                f'<div style="font-size:14px; font-weight:800; color:#111827; margin-top:2px;">{picked_name}</div>'
                f'</div>'
                f'<span class="badge-green">Giữ chỗ miễn phí 15p</span>'
                f'</div>'
                f'</div>'
            )
            st.markdown(find_dock_html, unsafe_allow_html=True)

            if st.button(
                "Xác nhận & Nhận mã lấy xe  →",
                key="sub01_confirm_find",
                type="primary",
                use_container_width=True,
                disabled=bool(active_rsv),
            ):
                ok, msg, rsv_obj = _create_reservation_safe(state, uid, picked_hid, target_vtype)
                if ok:
                    if rsv_obj:
                        st.session_state["sub01_last_rsv"] = rsv_obj
                    st.session_state["sub01_screen"] = "booking_success"
                    st.rerun()
                else:
                    st.error(msg)

            st.markdown("<div style='height:12px;'></div>", unsafe_allow_html=True)

    # =========================================================================
    # MÀN HÌNH 3B: ĐẶT CHỖ THÀNH CÔNG
    # =========================================================================
    elif screen == "booking_success":
        rsv = active_rsv or _get_active_reservation_safe(state, uid) or st.session_state.get("sub01_last_rsv") or {}

        rid = _res_id(rsv) or "RSV-0192"
        pickup_code = str(rsv.get("pickup_code") or "482913")
        spaced_code = " ".join(list(pickup_code))
        rsv_hid = str(rsv.get("hub_id") or st.session_state.get("sub01_selected_hub") or "")
        hname = _hub_name(hub_map[rsv_hid]) if rsv_hid in hub_map else rsv_hid

        expires_raw = str(rsv.get("expires_at") or "")
        expires_hhmm = expires_raw[11:16] if len(expires_raw) >= 16 else expires_raw
        deadline_txt = f"{expires_hhmm} hôm nay" if expires_hhmm else "Trong 15 phút"

        c_back, _ = st.columns([0.55, 3.45], vertical_alignment="center")
        with c_back:
            if st.button(" ", key="sub01_back_success"):
                st.session_state["sub01_screen"] = "explore"
                st.rerun()

        check_svg = (
            '<svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="#1F2937" '
            'stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round">'
            '<polyline points="20 6 9 17 4 12"/></svg>'
        )

        success_html = (
            f'<div class="figma-success-body">'
            f'<div style="text-align:center; margin:4px 0 18px 0;">'
            f'<div style="width:54px; height:54px; border-radius:50%; background:#A3E635; margin:0 auto 10px auto; '
            f'display:flex; align-items:center; justify-content:center; box-shadow:0 6px 16px rgba(163,230,53,0.35);">'
            f'{check_svg}'
            f'</div>'
            f'<div style="font-size:20.5px; font-weight:900; color:#111827;">Đặt chỗ thành công</div>'
            f'</div>'
            f'<div class="figma-success-card">'
            f'<div>'
            f'<div style="display:flex; justify-content:space-between; align-items:center;">'
            f'<span style="font-size:10.5px; font-weight:700; color:#9CA3AF; letter-spacing:0.4px;">MÃ RESERVATION</span>'
            f'<span style="font-size:12.5px; font-weight:800; color:#111827;">{rid}</span>'
            f'</div>'
            f'<div style="background:#F8FAFC; border-radius:16px; padding:20px 12px; margin:14px 0 18px 0; text-align:center;">'
            f'<div style="font-size:10px; font-weight:800; color:#6B7280; letter-spacing:0.8px;">MÃ LẤY XE</div>'
            f'<div style="font-size:30px; font-weight:900; color:#111827; letter-spacing:4px; margin:8px 0; font-family:monospace;">{spaced_code}</div>'
            f'<div style="font-size:11px; color:#9CA3AF; font-weight:600;">Nhập mã này hoặc quét QR trên xe khi nhận</div>'
            f'</div>'
            f'</div>'
            f'<div>'
            f'<div style="display:flex; justify-content:space-between; align-items:center; padding:7px 0; font-size:12.5px;">'
            f'<span style="color:#6B7280; font-weight:600;">Hub nhận xe</span>'
            f'<span style="color:#111827; font-weight:800;">{hname}</span>'
            f'</div>'
            f'<div style="display:flex; justify-content:space-between; align-items:center; padding:7px 0; font-size:12.5px;">'
            f'<span style="color:#6B7280; font-weight:600;">Trạng thái</span>'
            f'<span class="badge-green">Đã đặt</span>'
            f'</div>'
            f'<div style="display:flex; justify-content:space-between; align-items:center; padding:7px 0; font-size:12.5px;">'
            f'<span style="color:#6B7280; font-weight:600;">Nhận xe trước</span>'
            f'<span style="color:#111827; font-weight:800;">{deadline_txt}</span>'
            f'</div>'
            f'</div>'
            f'</div>'
            f'</div>'
        )
        st.markdown(success_html, unsafe_allow_html=True)

        if st.button("Đến nhận xe  →", key="sub01_success_goto_pickup", type="primary", use_container_width=True):
            _navigate_to_sub02(rsv, pickup_code, rid)

        if st.button("Xem đặt chỗ của tôi", key="sub01_success_goto_mine", type="secondary", use_container_width=True):
            st.session_state["sub01_screen"] = "mine"
            st.rerun()

        st.markdown("<div style='height:12px;'></div>", unsafe_allow_html=True)

    # =========================================================================
    # MÀN HÌNH 4: ĐẶT CHỖ CỦA TÔI (CỦA TÔI)
    # =========================================================================
    elif screen == "mine":
        st.markdown(
            "<div style='font-size:20.5px; font-weight:900; color:#111827; line-height:1.35; margin-bottom:10px;'>Đặt chỗ của tôi</div>",
            unsafe_allow_html=True,
        )
        if active_rsv:
            _render_figma_mine_card(state, user, active_rsv)
        else:
            st.markdown(
                '<div style="background:#F8FAFC; border:1px solid #F1F5F9; border-radius:18px; padding:24px 16px; text-align:center; margin-top:8px;">'
                '<div style="font-size:14px; font-weight:800; color:#111827;">Chưa có đặt chỗ nào đang hoạt động</div>'
                '<div style="font-size:12px; color:#6B7280; margin-top:4px;">Chọn một trạm ở mục Khám phá để đặt giữ xe miễn phí 15 phút.</div>'
                '</div>',
                unsafe_allow_html=True,
            )
            st.markdown("<div style='height:10px;'></div>", unsafe_allow_html=True)
            if st.button("Tìm & đặt xe ngay", key="sub01_mine_go_explore", type="primary", use_container_width=True):
                st.session_state["sub01_screen"] = "explore"
                st.rerun()

        _render_bottom_nav("mine")

    # =========================================================================
    # MÀN HÌNH 5: ĐỖ & SẠC
    # =========================================================================
    elif screen == "park":
        _navigate_to_sub03(st.session_state.get("sub01_selected_hub"))

    # =========================================================================
    # MÀN HÌNH 6: HỒ SƠ CÁ NHÂN
    # =========================================================================
    elif screen == "profile":
        st.markdown(
            "<div style='font-size:20px; font-weight:900; color:#111827; line-height:1.35; margin-bottom:10px;'>Hồ sơ cá nhân</div>",
            unsafe_allow_html=True,
        )
        email_txt = _user_email(user)
        dob_txt = _user_dob(user)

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
            f'<div style="margin-top:9px;"><span class="badge-green">Sinh viên</span></div>'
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
        if st.button("Đăng xuất", key="sub01_profile_logout", type="secondary", use_container_width=True):
            try:
                from shared.auth import sign_out
                sign_out()
            except Exception:
                st.session_state.pop("auth_current_user", None)
            st.rerun()

        _render_bottom_nav("profile")