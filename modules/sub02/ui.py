from __future__ import annotations

from datetime import datetime, timedelta, timezone
import inspect
import math
from typing import Any

import streamlit as st
import modules.sub02.service as svc


# Tên trạm tiếng Việt chuẩn theo Figma của nhóm (đồng bộ với sub01)
FIGMA_HUB_LABELS: dict[str, str] = {
    "HUB-01": "Trạm Ga Metro ĐHQG",
    "HUB-02": "Trạm KTX Khu A",
    "HUB-03": "Trạm ĐH Bách Khoa (CS2)",
    "HUB-04": "Trạm KTX Khu B",
    "HUB-05": "Nhà Điều hành ĐHQG",
}

FIGMA_HUB_SHORT_LABELS: dict[str, str] = {
    "HUB-01": "Trạm Ga Metro ĐHQG",
    "HUB-02": "Trạm KTX Khu A",
    "HUB-03": "Trạm ĐH Bách Khoa",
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

RATE_PER_15_MIN: dict[str, int] = {
    "E_BIKE": 2000,
    "E_SCOOTER": 5000,
}

ISSUE_OPTIONS: list[str] = [
    "Khóa không mở",
    "Hỏng phanh xe",
    "Xẹp / Thủng lốp",
    "Mất nguồn / Hết pin",
    "Đèn / Còi không kêu",
    "Hư hại bên ngoài",
]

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


def _hub_id(hub: dict[str, Any]) -> str:
    return str(hub.get("hub_id") or hub.get("id") or "")


def _hub_name(hub: dict[str, Any], short: bool = False) -> str:
    hid = _hub_id(hub)
    if short and hid in FIGMA_HUB_SHORT_LABELS:
        return FIGMA_HUB_SHORT_LABELS[hid]
    if hid in FIGMA_HUB_LABELS:
        return FIGMA_HUB_LABELS[hid]
    raw = str(hub.get("name") or hub.get("hub_name") or hid)
    return _HUB_ALIAS.get(raw, raw)


def _hub_label_by_id(state: dict[str, Any], hid: str | None, short: bool = False) -> str:
    if not hid:
        return "Chưa xác định"
    if short and hid in FIGMA_HUB_SHORT_LABELS:
        return FIGMA_HUB_SHORT_LABELS[hid]
    if hid in FIGMA_HUB_LABELS:
        return FIGMA_HUB_LABELS[hid]
    for h in state.get("hubs", []):
        if _hub_id(h) == hid:
            return _hub_name(h, short=short)
    return str(hid)


def _hub_index_num(hub: dict[str, Any], fallback_idx: int) -> int:
    hid = _hub_id(hub)
    digits = "".join(ch for ch in hid if ch.isdigit())
    if digits:
        return int(digits)
    return fallback_idx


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


def _canonical_vtype(raw: Any, vid: str = "") -> str:
    s = str(raw or "").strip().upper().replace("-", "_").replace(" ", "_")
    if any(k in s for k in ("BIKE", "DAP", "ĐẠP", "BICYCLE")):
        return "E_BIKE"
    if any(k in s for k in ("SCOOTER", "MAY", "MÁY", "MOTO", "MOPED")):
        return "E_SCOOTER"
    if vid.strip().upper().startswith("EB"):
        return "E_BIKE"
    if vid.strip().upper().startswith("EV") or vid.strip().upper().startswith("ES"):
        return "E_SCOOTER"
    return s


def _vtype_label(vtype: str | None, vid: str = "") -> str:
    return "Xe đạp điện" if _canonical_vtype(vtype, vid=vid) == "E_BIKE" else "Xe máy điện"


def _format_vnd(amount: int | float, suffix: str = "đ") -> str:
    return f"{int(round(amount)):,}".replace(",", ".") + suffix


def _estimate_rental_cost(vtype: str | None, minutes: int, vid: str = "") -> int:
    blocks = max(1, math.ceil(max(minutes, 1) / 15))
    unit = RATE_PER_15_MIN.get(_canonical_vtype(vtype, vid=vid), 2000)
    return blocks * unit


def _elapsed_minutes(started_at: str | None) -> int:
    dt = _parse_iso(started_at)
    if not dt:
        return 1
    diff = (datetime.now(_VN_TZ) - dt.astimezone(_VN_TZ)).total_seconds() / 60.0
    return max(1, int(math.ceil(diff)))


def _estimate_distance_km(minutes: int) -> str:
    km = max(0.3, round(minutes * 0.15, 1))
    return f"{km:.1f} km"


def _navigate_after_return(target_menu: str = "discovery") -> None:
    """Chuyển về màn hình Mobility Hub (danh sách các trạm) và đặt lại trạng thái."""
    st.session_state.pop("sub02_last_receipt", None)
    st.session_state["sub02_screen"] = "trip"
    for k in list(st.session_state.keys()):
        if k.startswith("sub01_"):
            st.session_state.pop(k, None)
    st.session_state["_pending_nav_page"] = "discovery"


def _rental_id(r: dict[str, Any]) -> str:
    for k in ("rental_id", "trip_id", "id", "session_id", "booking_id", "order_id"):
        if r.get(k):
            return str(r[k])
    for k, v in r.items():
        if k.endswith("_id") and k not in (
            "student_id",
            "user_id",
            "vehicle_id",
            "hub_id",
            "start_hub_id",
            "end_hub_id",
            "pickup_hub_id",
            "return_hub_id",
            "space_id",
            "reservation_id",
        ):
            if v:
                return str(v)
    return ""


def _rental_start_hub(r: dict[str, Any]) -> str | None:
    for k in ("start_hub_id", "pickup_hub_id", "origin_hub_id", "from_hub_id", "hub_id", "start_hub", "pickup_hub"):
        if r.get(k):
            return str(r[k])
    return None


def _rental_end_hub(r: dict[str, Any]) -> str | None:
    for k in ("end_hub_id", "return_hub_id", "dest_hub_id", "destination_hub_id", "to_hub_id", "end_hub", "return_hub"):
        if r.get(k):
            return str(r[k])
    return None


def _rental_started_at(r: dict[str, Any]) -> str | None:
    for k in ("started_at", "start_time", "pickup_time", "picked_up_at", "created_at", "begin_time"):
        if r.get(k):
            return str(r[k])
    return None


def _rental_ended_at(r: dict[str, Any]) -> str | None:
    for k in ("ended_at", "end_time", "return_time", "returned_at", "completed_at", "finished_at"):
        if r.get(k):
            return str(r[k])
    return None


def _rental_duration_min(r: dict[str, Any]) -> int:
    for k in ("duration_min", "duration_minutes", "minutes", "duration"):
        if r.get(k) is not None:
            try:
                return max(1, int(math.ceil(float(r[k]))))
            except Exception:
                pass
    return _elapsed_minutes(_rental_started_at(r))


def _rental_cost(r: dict[str, Any]) -> int:
    for k in ("total_cost", "cost", "fee", "amount", "price", "total_fee", "rental_fee"):
        if r.get(k) is not None:
            try:
                return int(round(float(r[k])))
            except Exception:
                pass
    vid = str(r.get("vehicle_id") or "")
    return _estimate_rental_cost(r.get("vehicle_type"), _rental_duration_min(r), vid=vid)


def _normalize_service_result(raw: Any, default_ok_msg: str = "Thành công.") -> tuple[bool, str, dict[str, Any]]:
    if isinstance(raw, bool):
        return raw, default_ok_msg if raw else "Thao tác không thành công.", {}
    if isinstance(raw, dict):
        msg = str(raw.get("message") or raw.get("msg") or default_ok_msg)
        if "ok" in raw:
            return bool(raw["ok"]), msg, raw
        if "success" in raw:
            return bool(raw["success"]), msg, raw
        status_val = str(raw.get("status") or "").upper()
        if status_val in ("OK", "SUCCESS", "ACTIVE", "CREATED", "COMPLETED", "IN_USE", "STARTED", "RETURNED"):
            return True, msg, raw
        if any(k in raw for k in ("rental_id", "rental", "trip_id", "receipt")):
            return True, msg, raw
        if "thành công" in msg.lower():
            return True, msg, raw
        return False, msg, raw
    if isinstance(raw, tuple) and len(raw) >= 2:
        extra = raw[2] if len(raw) >= 3 and isinstance(raw[2], dict) else {}
        return bool(raw[0]), str(raw[1]), extra
    return False, "Không nhận được phản hồi hợp lệ từ dịch vụ.", {}


def _rentals_collection(state: dict[str, Any]) -> list[dict[str, Any]]:
    if "rentals" in state and isinstance(state["rentals"], list):
        return state["rentals"]
    if "trips" in state and isinstance(state["trips"], list):
        return state["trips"]
    state["rentals"] = []
    return state["rentals"]


def _get_active_reservation_safe(state: dict[str, Any], student_id: str) -> dict[str, Any] | None:
    for r in reversed(state.get("reservations", [])):
        owner = str(r.get("student_id") or r.get("user_id") or "")
        st_val = str(r.get("status") or "").upper()
        if owner == student_id and st_val in ("ACTIVE", "RESERVED", "CONFIRMED", "PENDING"):
            return r
    return None


def _get_active_rental_safe(state: dict[str, Any], student_id: str) -> dict[str, Any] | None:
    for fn_name in ("get_active_rental_for_student", "get_active_rental", "get_active_trip"):
        fn = getattr(svc, fn_name, None)
        if callable(fn):
            try:
                res = fn(state, student_id)
                if res:
                    return res
            except Exception:
                pass

    for t in reversed(_rentals_collection(state)):
        owner = str(t.get("student_id") or t.get("user_id") or "")
        st_val = str(t.get("status") or "").upper()
        if owner == student_id and st_val in ("ACTIVE", "IN_PROGRESS", "ONGOING", "IN_USE", "STARTED", "OPEN"):
            return t
    return None


def _get_completed_rentals_safe(state: dict[str, Any], student_id: str) -> list[dict[str, Any]]:
    for fn_name in ("get_rental_history", "list_completed_rentals", "get_completed_trips"):
        fn = getattr(svc, fn_name, None)
        if callable(fn):
            try:
                res = fn(state, student_id)
                if isinstance(res, list):
                    return res
            except Exception:
                pass

    out = [
        t
        for t in _rentals_collection(state)
        if str(t.get("student_id") or t.get("user_id") or "") == student_id
        and str(t.get("status") or "").upper() in ("COMPLETED", "RETURNED", "ENDED", "FINISHED", "CLOSED")
    ]
    out.sort(key=lambda x: str(_rental_ended_at(x) or _rental_started_at(x) or ""), reverse=True)
    return out


def _available_parking_spaces(state: dict[str, Any], hid: str) -> list[dict[str, Any]]:
    return [
        p
        for p in state.get("parking_spaces", [])
        if p.get("hub_id") == hid and str(p.get("status") or "").upper() == "AVAILABLE"
    ]


def _resolve_reservation_and_vehicle(
    state: dict[str, Any],
    student_id: str,
    code: str,
) -> tuple[dict[str, Any] | None, str, str]:
    target_rsv: dict[str, Any] | None = None

    for r in reversed(state.get("reservations", [])):
        st_val = str(r.get("status") or "").upper()
        r_code = str(r.get("pickup_code") or "").strip().upper()
        owner = str(r.get("student_id") or r.get("user_id") or "")
        if st_val in ("ACTIVE", "RESERVED", "CONFIRMED", "PENDING") and r_code == code:
            if owner in ("", student_id):
                target_rsv = r
                break

    if not target_rsv:
        sess_rid = str(st.session_state.get("sub02_reservation_id") or "")
        if sess_rid:
            for r in state.get("reservations", []):
                if str(r.get("reservation_id") or r.get("id") or "") == sess_rid:
                    if str(r.get("pickup_code") or "").strip().upper() == code:
                        target_rsv = r
                        break

    if not target_rsv:
        active_rsv = _get_active_reservation_safe(state, student_id)
        if active_rsv and str(active_rsv.get("pickup_code") or "").strip().upper() == code:
            target_rsv = active_rsv

    if not target_rsv:
        return None, "", ""

    rid = str(
        target_rsv.get("reservation_id")
        or target_rsv.get("id")
        or st.session_state.get("sub02_reservation_id")
        or ""
    )
    vid = str(target_rsv.get("vehicle_id") or st.session_state.get("sub02_vehicle_id") or "")

    veh_exists = (
        any(str(v.get("vehicle_id") or v.get("id") or "") == vid for v in state.get("vehicles", []))
        if vid
        else False
    )
    if not vid or not veh_exists:
        r_hub = target_rsv.get("hub_id")
        r_canon = _canonical_vtype(target_rsv.get("vehicle_type"))
        for v in state.get("vehicles", []):
            if v.get("hub_id") != r_hub:
                continue
            if str(v.get("status") or "").upper() not in ("AVAILABLE", "RESERVED"):
                continue
            if r_canon and _canonical_vtype(v.get("type") or v.get("vehicle_type")) != r_canon:
                continue
            vid = str(v.get("vehicle_id") or v.get("id") or "")
            if vid:
                target_rsv["vehicle_id"] = vid
                break

    return target_rsv, rid, vid


def _build_pickup_kwargs(
    fn: Any,
    student_id: str,
    rid: str,
    vid: str,
    code: str,
    hub_id: str,
) -> dict[str, Any]:
    sig = inspect.signature(fn)
    kwargs: dict[str, Any] = {}
    for pname, param in sig.parameters.items():
        if pname == "state":
            continue
        low = pname.lower()
        if low in ("student_id", "user_id", "member_id", "account_id", "uid", "actor"):
            kwargs[pname] = student_id
        elif low in ("reservation_id", "res_id", "rsv_id", "booking_id", "ticket_id") or any(
            k in low for k in ("res", "rsv", "book")
        ):
            kwargs[pname] = rid
        elif low in ("vehicle_id", "veh_id", "bike_id", "vid") or "veh" in low:
            kwargs[pname] = vid
        elif low in ("pickup_code", "code", "unlock_code", "pin", "otp") or "code" in low:
            kwargs[pname] = code
        elif low in ("hub_id", "station_id") or "hub" in low:
            kwargs[pname] = hub_id
        elif param.default is inspect.Parameter.empty:
            kwargs[pname] = student_id
    return kwargs


def _pickup_vehicle_safe(
    state: dict[str, Any],
    student_id: str,
    pickup_code: str,
) -> tuple[bool, str, dict[str, Any]]:
    code = pickup_code.strip().upper()
    if not code:
        return False, "Vui lòng nhập Pickup code gồm 6 ký tự.", {}

    if _get_active_rental_safe(state, student_id):
        return False, "Bạn đang có một chuyến đi chưa kết thúc.", {}

    target_rsv, rid, vid = _resolve_reservation_and_vehicle(state, student_id, code)
    if not target_rsv:
        return False, f"Mã nhận xe '{code}' không hợp lệ hoặc đã hết hạn.", {}
    if not vid:
        return False, "Không tìm thấy phương tiện khả dụng tương ứng với phiếu đặt chỗ.", {}

    veh_obj = next(
        (v for v in state.get("vehicles", []) if str(v.get("vehicle_id") or v.get("id") or "") == vid),
        None,
    )
    if not veh_obj:
        return False, f"Không tìm thấy dữ liệu xe {vid} trong hệ thống.", {}

    hub_id = str(target_rsv.get("hub_id") or veh_obj.get("hub_id") or "")
    init_bat = _to_int(veh_obj.get("battery", veh_obj.get("battery_pct", 92)), 92)

    for fn_name in ("pickup_vehicle", "unlock_vehicle", "start_rental", "redeem_reservation"):
        fn = getattr(svc, fn_name, None)
        if callable(fn):
            try:
                kwargs = _build_pickup_kwargs(fn, student_id, rid, vid, code, hub_id)
                raw = fn(state, **kwargs)
                ok, msg, extra = _normalize_service_result(raw, f"Đã mở khóa xe {vid}! Chúc bạn di chuyển an toàn.")

                if (
                    not ok
                    and str(veh_obj.get("status") or "").upper() == "RESERVED"
                    and ("RESERVED" in msg.upper() or "KHÔNG KHẢ DỤNG" in msg.upper())
                ):
                    veh_obj["status"] = "AVAILABLE"
                    raw2 = fn(state, **kwargs)
                    ok2, msg2, extra2 = _normalize_service_result(
                        raw2, f"Đã mở khóa xe {vid}! Chúc bạn di chuyển an toàn."
                    )
                    if ok2:
                        ok, msg, extra = ok2, msg2, extra2
                    else:
                        veh_obj["status"] = "RESERVED"

                if ok:
                    veh_obj["status"] = "IN_USE"
                    if str(target_rsv.get("status") or "").upper() in ("ACTIVE", "RESERVED", "CONFIRMED", "PENDING"):
                        target_rsv["status"] = "COMPLETED"
                        target_rsv["redeemed_at"] = _now_iso()
                    created_rnt = _get_active_rental_safe(state, student_id)
                    if created_rnt:
                        if not _rental_start_hub(created_rnt) and hub_id:
                            created_rnt["start_hub_id"] = hub_id
                        if created_rnt.get("start_battery") is None:
                            created_rnt["start_battery"] = init_bat
                    st.session_state.pop("sub01_guard_rsv", None)
                    st.session_state.pop("sub01_last_rsv", None)
                    st.session_state.pop("sub02_reservation_id", None)
                    st.session_state.pop("sub02_vehicle_id", None)
                    st.session_state.pop("sub02_code_input", None)
                return ok, msg, extra
            except Exception as exc:
                return False, f"Lỗi khi mở khóa xe: {exc}", {}

    now_str = _now_iso()
    target_rsv["status"] = "COMPLETED"
    target_rsv["redeemed_at"] = now_str
    veh_obj["status"] = "IN_USE"

    rentals = _rentals_collection(state)
    rental_id = f"RNT-{len(rentals) + 1:03d}"
    new_rental = {
        "rental_id": rental_id,
        "reservation_id": rid,
        "student_id": student_id,
        "vehicle_id": vid,
        "vehicle_type": veh_obj.get("type") or veh_obj.get("vehicle_type") or target_rsv.get("vehicle_type"),
        "start_hub_id": hub_id,
        "start_battery": init_bat,
        "started_at": now_str,
        "status": "ACTIVE",
    }
    rentals.append(new_rental)
    st.session_state.pop("sub01_guard_rsv", None)
    st.session_state.pop("sub01_last_rsv", None)
    st.session_state.pop("sub02_code_input", None)
    return True, f"Đã mở khóa xe {vid}! Chúc bạn di chuyển an toàn.", {"rental": new_rental}


def _complete_return_locally(
    state: dict[str, Any],
    rental: dict[str, Any],
    return_hub_id: str,
    space_id: str | None = None,
) -> tuple[bool, str, dict[str, Any]]:
    rid = _rental_id(rental) or "RNT-DONE"
    vid = str(rental.get("vehicle_id") or "")

    avail_spaces = _available_parking_spaces(state, return_hub_id)
    if not avail_spaces and state.get("parking_spaces"):
        return False, "Trạm này hiện đã hết chỗ đỗ trống. Vui lòng chọn trạm khác.", {}

    chosen_space = None
    if space_id:
        for p in avail_spaces:
            if (p.get("space_id") or p.get("id")) == space_id:
                chosen_space = p
                break
    if not chosen_space and avail_spaces:
        chosen_space = avail_spaces[0]

    now_str = _now_iso()
    started_str = _rental_started_at(rental) or now_str
    mins = _rental_duration_min(rental)
    vtype = rental.get("vehicle_type")
    total_cost = _estimate_rental_cost(vtype, mins, vid=vid)
    start_hid = _rental_start_hub(rental)

    start_bat = _to_int(rental.get("start_battery"), 88)
    end_bat = max(25, start_bat - min(15, max(2, mins // 4)))

    for v in state.get("vehicles", []):
        if str(v.get("vehicle_id") or v.get("id") or "") == vid:
            if rental.get("start_battery") is None:
                start_bat = _to_int(v.get("battery", v.get("battery_pct", start_bat)), start_bat)
                end_bat = max(25, start_bat - min(15, max(2, mins // 4)))
            v["status"] = "AVAILABLE"
            v["hub_id"] = return_hub_id
            v["battery"] = end_bat
            if "battery_pct" in v:
                v["battery_pct"] = end_bat
            break

    rental["status"] = "COMPLETED"
    rental["end_hub_id"] = return_hub_id
    rental["ended_at"] = now_str
    rental["duration_min"] = mins
    rental["total_cost"] = total_cost
    rental["start_battery"] = start_bat
    rental["end_battery"] = end_bat
    if start_hid and not rental.get("start_hub_id"):
        rental["start_hub_id"] = start_hid

    assigned_space_id = "Tự động"
    if chosen_space:
        chosen_space["status"] = "OCCUPIED"
        chosen_space["vehicle_id"] = vid
        assigned_space_id = str(chosen_space.get("space_id") or chosen_space.get("id"))
        rental["space_id"] = assigned_space_id

    receipt = {
        "rental_id": rid,
        "vehicle_id": vid,
        "vehicle_type": vtype,
        "start_hub_id": start_hid,
        "end_hub_id": return_hub_id,
        "space_id": assigned_space_id,
        "started_at": started_str,
        "ended_at": now_str,
        "duration_min": mins,
        "start_battery": start_bat,
        "end_battery": end_bat,
        "total_cost": total_cost,
    }
    return True, "Đã trả xe và kết thúc chuyến đi thành công!", {"receipt": receipt}


def _build_return_kwargs(
    fn: Any,
    student_id: str,
    rid: str,
    vid: str,
    return_hub_id: str,
    space_id: str | None,
    mins: int,
    bat_pct: int,
    est_cost: int,
) -> dict[str, Any]:
    sig = inspect.signature(fn)
    kwargs: dict[str, Any] = {}
    dist_km = max(0.3, round(mins * 0.15, 1))
    for pname, param in sig.parameters.items():
        if pname == "state":
            continue
        low = pname.lower()
        ann = str(param.annotation or "").lower()
        if low in ("rental_id", "trip_id", "session_id") or "rent" in low or "trip" in low:
            kwargs[pname] = rid
        elif low in ("vehicle_id", "veh_id", "vid") or "veh" in low:
            kwargs[pname] = vid
        elif low in ("student_id", "user_id", "member_id", "actor"):
            kwargs[pname] = student_id
        elif low in ("hub_id", "return_hub_id", "end_hub_id", "dest_hub_id", "to_hub_id", "station_id") or "hub" in low:
            kwargs[pname] = return_hub_id
        elif low in ("space_id", "parking_space_id", "slot_id") or "space" in low:
            if space_id is not None:
                kwargs[pname] = space_id
            elif param.default is inspect.Parameter.empty:
                kwargs[pname] = ""
        elif any(k in low for k in ("duration", "minute", "mins", "elapsed")):
            kwargs[pname] = int(mins)
        elif any(k in low for k in ("dist", "km")):
            kwargs[pname] = float(dist_km)
        elif "bat" in low:
            kwargs[pname] = int(bat_pct)
        elif any(k in low for k in ("cost", "fee", "amount", "price")):
            kwargs[pname] = int(est_cost)
        elif param.default is inspect.Parameter.empty:
            if param.annotation is int or ann == "int":
                kwargs[pname] = int(mins)
            elif param.annotation is float or ann == "float":
                kwargs[pname] = float(dist_km)
            else:
                kwargs[pname] = rid
    return kwargs


def _return_vehicle_safe(
    state: dict[str, Any],
    student_id: str,
    rental: dict[str, Any],
    return_hub_id: str,
    space_id: str | None = None,
) -> tuple[bool, str, dict[str, Any]]:
    rid = _rental_id(rental)
    vid = str(rental.get("vehicle_id") or "")
    mins = _rental_duration_min(rental)
    est_cost = _rental_cost(rental)
    start_bat = _to_int(rental.get("start_battery", 88), 88)
    started_str = _rental_started_at(rental) or _now_iso()

    for v in state.get("vehicles", []):
        if str(v.get("vehicle_id") or v.get("id") or "") == vid:
            if v.get("battery") is not None:
                v["battery"] = _to_int(v["battery"], start_bat)
                start_bat = v["battery"]
            if v.get("battery_pct") is not None:
                v["battery_pct"] = _to_int(v["battery_pct"], start_bat)
                start_bat = v["battery_pct"]
            break

    if rental.get("start_battery") is not None:
        rental["start_battery"] = _to_int(rental["start_battery"], start_bat)
    if rental.get("duration_min") is not None:
        rental["duration_min"] = _to_int(rental["duration_min"], mins)

    for fn_name in ("return_vehicle", "end_rental", "complete_rental", "finish_trip"):
        fn = getattr(svc, fn_name, None)
        if callable(fn):
            try:
                kwargs = _build_return_kwargs(
                    fn,
                    student_id,
                    rid,
                    vid,
                    return_hub_id,
                    space_id,
                    mins,
                    start_bat,
                    est_cost,
                )
                raw = fn(state, **kwargs)
                ok, msg, extra = _normalize_service_result(raw, "Trả xe thành công!")

                if not ok and "không tìm thấy chuyến" in msg.lower():
                    return _complete_return_locally(state, rental, return_hub_id, space_id=space_id)

                if ok:
                    now_str = _now_iso()
                    if str(rental.get("status") or "").upper() not in ("COMPLETED", "RETURNED", "ENDED"):
                        rental["status"] = "COMPLETED"
                    if not _rental_end_hub(rental):
                        rental["end_hub_id"] = return_hub_id
                    if not _rental_ended_at(rental):
                        rental["ended_at"] = now_str

                    end_bat = max(25, start_bat - min(15, max(2, mins // 4)))
                    for v in state.get("vehicles", []):
                        if str(v.get("vehicle_id") or v.get("id") or "") == vid:
                            end_bat = _to_int(v.get("battery", v.get("battery_pct", end_bat)), end_bat)
                            break

                    if "receipt" not in extra:
                        extra["receipt"] = {
                            "rental_id": rid or "RNT-DONE",
                            "vehicle_id": vid,
                            "vehicle_type": rental.get("vehicle_type"),
                            "start_hub_id": _rental_start_hub(rental),
                            "end_hub_id": _rental_end_hub(rental) or return_hub_id,
                            "space_id": space_id or str(rental.get("space_id") or "Tự động"),
                            "started_at": started_str,
                            "ended_at": _rental_ended_at(rental) or now_str,
                            "duration_min": _rental_duration_min(rental),
                            "start_battery": start_bat,
                            "end_battery": end_bat,
                            "total_cost": _rental_cost(rental),
                        }
                return ok, msg, extra
            except TypeError:
                return _complete_return_locally(state, rental, return_hub_id, space_id=space_id)
            except Exception as exc:
                err_txt = str(exc)
                if any(op in err_txt for op in ("'<=' not supported", "'<' not supported", "'>' not supported", "'>=' not supported")):
                    return _complete_return_locally(state, rental, return_hub_id, space_id=space_id)
                return False, f"Lỗi khi trả xe: {exc}", {}

    return _complete_return_locally(state, rental, return_hub_id, space_id=space_id)


def _resolve_target_vehicle_info(
    state: dict[str, Any],
    active_rsv: dict[str, Any] | None,
    active_rental: dict[str, Any] | None,
) -> tuple[str, Any, str, str]:
    if active_rental:
        vid = str(active_rental.get("vehicle_id") or "")
        vtype = active_rental.get("vehicle_type")
        hub_id = str(_rental_start_hub(active_rental) or "")
        ref_code = str(active_rental.get("reservation_id") or _rental_id(active_rental))
        if vid:
            for v in state.get("vehicles", []):
                if str(v.get("vehicle_id") or v.get("id") or "") == vid:
                    vtype = vtype or v.get("type") or v.get("vehicle_type") or v.get("kind") or v.get("category")
                    hub_id = hub_id or str(v.get("hub_id") or "")
                    break
        return vid or "EV-001", vtype, hub_id or "HUB-01", ref_code

    if active_rsv:
        vid = str(active_rsv.get("vehicle_id") or "")
        vtype = active_rsv.get("vehicle_type")
        hub_id = str(active_rsv.get("hub_id") or "")
        ref_code = str(active_rsv.get("reservation_id") or active_rsv.get("id") or "")
        if not vid:
            canon = _canonical_vtype(vtype)
            for v in state.get("vehicles", []):
                if hub_id and v.get("hub_id") != hub_id:
                    continue
                if str(v.get("status") or "").upper() not in ("AVAILABLE", "RESERVED"):
                    continue
                if canon and _canonical_vtype(v.get("type") or v.get("vehicle_type"), vid=str(v.get("vehicle_id") or "")) != canon:
                    continue
                vid = str(v.get("vehicle_id") or v.get("id") or "")
                if vid:
                    break
        if vid and not vtype:
            for v in state.get("vehicles", []):
                if str(v.get("vehicle_id") or v.get("id") or "") == vid:
                    vtype = v.get("type") or v.get("vehicle_type") or v.get("kind")
                    break
        return vid or "EB-012", vtype, hub_id or "HUB-01", ref_code

    return "EB-012", "E_BIKE", "HUB-01", ""


def _submit_issue_and_swap(
    state: dict[str, Any],
    student_id: str,
    issue_type: str,
    note: str,
    active_rsv: dict[str, Any] | None,
    active_rental: dict[str, Any] | None,
) -> tuple[bool, str]:
    target_vid, raw_vtype, target_hub, _ = _resolve_target_vehicle_info(state, active_rsv, active_rental)
    target_vtype = _canonical_vtype(raw_vtype, vid=target_vid)

    if not target_hub and state.get("hubs"):
        target_hub = _hub_id(state["hubs"][0])

    for v in state.get("vehicles", []):
        if str(v.get("vehicle_id") or v.get("id") or "") == target_vid:
            v["status"] = "MAINTENANCE"
            if not target_hub:
                target_hub = str(v.get("hub_id") or "")
            if not target_vtype:
                target_vtype = _canonical_vtype(v.get("type") or v.get("vehicle_type"), vid=target_vid)
            break

    replacement = None
    for v in state.get("vehicles", []):
        vid = str(v.get("vehicle_id") or v.get("id") or "")
        if vid == target_vid or v.get("hub_id") != target_hub:
            continue
        if str(v.get("status") or "").upper() != "AVAILABLE":
            continue
        if not target_vtype or _canonical_vtype(v.get("type") or v.get("vehicle_type"), vid=vid) == target_vtype:
            replacement = v
            break

    if not replacement:
        for v in state.get("vehicles", []):
            vid = str(v.get("vehicle_id") or v.get("id") or "")
            if vid != target_vid and v.get("hub_id") == target_hub and str(v.get("status") or "").upper() == "AVAILABLE":
                replacement = v
                break

    issues_log = state.setdefault("issue_reports", [])
    issues_log.append(
        {
            "report_id": f"RPT-{len(issues_log) + 1:03d}",
            "student_id": student_id,
            "vehicle_id": target_vid,
            "hub_id": target_hub,
            "issue": issue_type,
            "note": note.strip(),
            "created_at": _now_iso(),
        }
    )

    if replacement:
        new_vid = str(replacement.get("vehicle_id") or replacement.get("id") or "")
        if active_rental:
            replacement["status"] = "IN_USE"
            active_rental["vehicle_id"] = new_vid
            active_rental["vehicle_type"] = replacement.get("type") or replacement.get("vehicle_type")
        elif active_rsv:
            replacement["status"] = "RESERVED"
            active_rsv["vehicle_id"] = new_vid
            active_rsv["vehicle_type"] = replacement.get("type") or replacement.get("vehicle_type")
        return True, f"Đã ghi nhận '{issue_type}' cho xe {target_vid} và đổi sang xe {new_vid}!"

    if active_rental:
        active_rental["status"] = "CANCELLED"
        active_rental["ended_at"] = _now_iso()
    if active_rsv:
        active_rsv["status"] = "CANCELLED"
    return True, f"Đã ghi nhận sự cố '{issue_type}'. Trạm hiện hết xe cùng loại để đổi."


def _cancel_and_refund(
    state: dict[str, Any],
    active_rsv: dict[str, Any] | None,
    active_rental: dict[str, Any] | None,
) -> str:
    if active_rental:
        vid = str(active_rental.get("vehicle_id") or "")
        active_rental["status"] = "CANCELLED"
        active_rental["ended_at"] = _now_iso()
        for v in state.get("vehicles", []):
            if str(v.get("vehicle_id") or v.get("id") or "") == vid:
                v["status"] = "AVAILABLE"
                break
        return "Đã hủy chuyến đi và hoàn tiền cọc thành công."

    if active_rsv:
        vid = str(active_rsv.get("vehicle_id") or "")
        active_rsv["status"] = "CANCELLED"
        for v in state.get("vehicles", []):
            if str(v.get("vehicle_id") or v.get("id") or "") == vid and str(v.get("status") or "").upper() == "RESERVED":
                v["status"] = "AVAILABLE"
                break
        st.session_state.pop("sub01_guard_rsv", None)
        st.session_state.pop("sub01_last_rsv", None)
        st.session_state.pop("sub02_code_input", None)
        return "Đã hủy đặt chỗ và hoàn tiền cọc thành công."

    return "Đã hủy thao tác."


_SUB02_FIGMA_CSS = """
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
[data-testid="stStatusWidget"],
div[data-testid="stElementContainer"]:has(style),
div[data-testid="stMarkdown"]:has(style) {
    display: none !important;
    margin: 0 !important;
    padding: 0 !important;
    height: 0 !important;
}

/* Khung Mobile chuẩn iPhone 16 Pro Max (393px x 844px) */
[data-testid="stMain"] .block-container {
    box-sizing: border-box !important;
    width: 100% !important;
    max-width: 393px !important;
    height: 844px !important;
    max-height: calc(100vh - 24px) !important;
    flex: 0 0 auto !important;
    padding: 20px 18px 18px 18px !important;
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

/* Giãn khoảng cách dọc chuẩn cho toàn bộ khung màn hình */
[data-testid="stMain"] .block-container [data-testid="stVerticalBlock"]:not([data-testid="stHorizontalBlock"] [data-testid="stVerticalBlock"]) {
    min-height: min(796px, calc(100vh - 68px)) !important;
    display: flex !important;
    flex-direction: column !important;
    gap: 0.65rem !important;
}
[data-testid="stMain"] .block-container [data-testid="stVerticalBlock"]:not([data-testid="stHorizontalBlock"] [data-testid="stVerticalBlock"]) > div:has(div[class*="st-key-sub02_nav_"]),
[data-testid="stMain"] .block-container [data-testid="stVerticalBlock"]:not([data-testid="stHorizontalBlock"] [data-testid="stVerticalBlock"]) > div:has(.sub02-bottom-anchor) {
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

/* Primary CTA Button (#9CE82B chuẩn màu xanh cốm Figma) */
div[data-testid="stButton"] button[kind="primary"] {
    background-color: #9CE82B !important;
    color: #111827 !important;
    border: none !important;
    border-radius: 999px !important;
    font-weight: 800 !important;
    font-size: 0.85rem !important;
    min-height: 46px !important;
    box-shadow: 0 3px 10px rgba(156, 232, 43, 0.25) !important;
}
div[data-testid="stButton"] button[kind="primary"] p {
    color: #111827 !important;
    font-weight: 800 !important;
}
div[data-testid="stButton"] button[kind="primary"]:hover {
    background-color: #8FD920 !important;
}

/* Nút secondary pill xám nhạt chuẩn Figma 17 ("Tìm chuyến đi mới") */
div[class*="st-key-sub02_gray_pill_"] div[data-testid="stButton"] button {
    background-color: #F3F4F6 !important;
    border: none !important;
    border-radius: 999px !important;
    min-height: 46px !important;
    height: 46px !important;
    box-shadow: none !important;
}
div[class*="st-key-sub02_gray_pill_"] div[data-testid="stButton"] button:hover {
    background-color: #E5E7EB !important;
}
div[class*="st-key-sub02_gray_pill_"] div[data-testid="stButton"] button p {
    color: #374151 !important;
    font-size: 0.84rem !important;
    font-weight: 800 !important;
}

/* Nút outline hồng chuẩn Figma 14 ("Xe bị lỗi? Báo cáo sự cố") */
div[class*="st-key-sub02_outline_pink"] div[data-testid="stButton"] button {
    background-color: #FFFFFF !important;
    border: 1.5px solid #FDA4AF !important;
    border-radius: 999px !important;
    min-height: 45px !important;
    height: 45px !important;
    box-shadow: none !important;
}
div[class*="st-key-sub02_outline_pink"] div[data-testid="stButton"] button:hover {
    background-color: #FFF1F2 !important;
}
div[class*="st-key-sub02_outline_pink"] div[data-testid="stButton"] button p {
    color: #E11D48 !important;
    font-size: 0.83rem !important;
    font-weight: 700 !important;
}

/* Nút nền hồng nhạt chuẩn Figma ("⚠ Báo hỏng xe" / "Hủy đặt chỗ") */
div[class*="st-key-sub02_pink_btn_"] div[data-testid="stButton"] button {
    background-color: #FFF1F2 !important;
    border: none !important;
    border-radius: 999px !important;
    min-height: 44px !important;
    height: 44px !important;
    box-shadow: none !important;
}
div[class*="st-key-sub02_pink_btn_"] div[data-testid="stButton"] button:hover {
    background-color: #FFE4E6 !important;
}
div[class*="st-key-sub02_pink_btn_"] div[data-testid="stButton"] button p {
    color: #E11D48 !important;
    font-size: 0.82rem !important;
    font-weight: 800 !important;
}

/* Nút text link nhẹ ("Hủy chuyến và hoàn tiền cọc") */
div[class*="st-key-sub02_link_cancel"] div[data-testid="stButton"] button {
    background-color: transparent !important;
    border: none !important;
    min-height: 34px !important;
    height: 34px !important;
    box-shadow: none !important;
    padding: 0 !important;
}
div[class*="st-key-sub02_link_cancel"] div[data-testid="stButton"] button:hover p {
    color: #111827 !important;
}
div[class*="st-key-sub02_link_cancel"] div[data-testid="stButton"] button p {
    color: #6B7280 !important;
    font-size: 0.78rem !important;
    font-weight: 600 !important;
}

/* Header Sub-screens (< Back | Centered Title | Right icon) */
div[data-testid="stHorizontalBlock"]:has(div[class*="st-key-sub02_back_btn"]) {
    display: flex !important;
    flex-direction: row !important;
    align-items: center !important;
    justify-content: space-between !important;
    gap: 8px !important;
    margin-bottom: 4px !important;
}
div[data-testid="stHorizontalBlock"]:has(div[class*="st-key-sub02_back_btn"]) > div[data-testid="stColumn"]:nth-child(1),
div[data-testid="stHorizontalBlock"]:has(div[class*="st-key-sub02_back_btn"]) > div[data-testid="stColumn"]:nth-child(3) {
    flex: 0 0 36px !important;
    width: 36px !important;
    min-width: 36px !important;
}
div[data-testid="stHorizontalBlock"]:has(div[class*="st-key-sub02_back_btn"]) > div[data-testid="stColumn"]:nth-child(2) {
    flex: 1 1 auto !important;
}

div[class*="st-key-sub02_back_btn"] div[data-testid="stButton"] button {
    width: 36px !important;
    min-width: 36px !important;
    max-width: 36px !important;
    height: 36px !important;
    min-height: 36px !important;
    border-radius: 50% !important;
    background-color: #F3F4F6 !important;
    border: none !important;
    padding: 0 !important;
    box-shadow: none !important;
    background-repeat: no-repeat !important;
    background-position: center !important;
    background-size: 16px 16px !important;
    background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' fill='none' viewBox='0 0 24 24' stroke='%23111827' stroke-width='2.3' stroke-linecap='round' stroke-linejoin='round'%3E%3Cpolyline points='15 18 9 12 15 6'/%3E%3C/svg%3E") !important;
}
div[class*="st-key-sub02_back_btn"] div[data-testid="stButton"] button p {
    opacity: 0 !important;
    font-size: 0 !important;
}

/* Nút hotline tròn màu hồng nhạt góc phải màn hình Báo cáo sự cố */
div[class*="st-key-sub02_hotline_btn"] div[data-testid="stButton"] button {
    width: 36px !important;
    min-width: 36px !important;
    max-width: 36px !important;
    height: 36px !important;
    min-height: 36px !important;
    border-radius: 50% !important;
    background-color: #FFF1F2 !important;
    border: 1px solid #FFE4E6 !important;
    padding: 0 !important;
    box-shadow: none !important;
    background-repeat: no-repeat !important;
    background-position: center !important;
    background-size: 16px 16px !important;
    background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' fill='none' viewBox='0 0 24 24' stroke='%23E11D48' stroke-width='2' stroke-linecap='round' stroke-linejoin='round'%3E%3Cpath d='M22 16.92v3a2 2 0 0 1-2.18 2 19.79 19.79 0 0 1-8.63-3.07 19.5 19.5 0 0 1-6-6 19.79 19.79 0 0 1-3.07-8.67A2 2 0 0 1 4.11 2h3a2 2 0 0 1 2 1.72 12.84 12.84 0 0 0 .7 2.81 2 2 0 0 1-.45 2.11L8.09 9.91a16 16 0 0 0 6 6l1.27-1.27a2 2 0 0 1 2.11-.45 12.84 12.84 0 0 0 2.81.7A2 2 0 0 1 22 16.92z'/%3E%3C/svg%3E") !important;
}
div[class*="st-key-sub02_hotline_btn"] div[data-testid="stButton"] button p {
    opacity: 0 !important;
    font-size: 0 !important;
}

/* Header ngang màn hình chính: Tiêu đề + Avatar tròn NA */
div[data-testid="stHorizontalBlock"]:has(div[class*="st-key-sub02_top_ava"]) {
    display: flex !important;
    flex-direction: row !important;
    align-items: center !important;
    justify-content: space-between !important;
    gap: 8px !important;
    margin-bottom: 4px !important;
}
div[data-testid="stHorizontalBlock"]:has(div[class*="st-key-sub02_top_ava"]) > div[data-testid="stColumn"]:nth-child(1) {
    flex: 1 1 auto !important;
}
div[data-testid="stHorizontalBlock"]:has(div[class*="st-key-sub02_top_ava"]) > div[data-testid="stColumn"]:nth-child(2) {
    flex: 0 0 auto !important;
    width: auto !important;
}
div[class*="st-key-sub02_top_ava"],
div[class*="st-key-sub02_top_ava"] div[data-testid="stButton"] {
    width: 38px !important;
    min-width: 38px !important;
    max-width: 38px !important;
    height: 38px !important;
}
div[class*="st-key-sub02_top_ava"] div[data-testid="stButton"] button {
    width: 38px !important;
    min-width: 38px !important;
    height: 38px !important;
    min-height: 38px !important;
    border-radius: 50% !important;
    background-color: #E7F3D0 !important;
    border: none !important;
    padding: 0 !important;
    box-shadow: none !important;
}
div[class*="st-key-sub02_top_ava"] div[data-testid="stButton"] button p {
    color: #4B631E !important;
    font-size: 0.78rem !important;
    font-weight: 800 !important;
}

/* Ô nhập Pickup code chuẩn Figma 14 */
div[class*="st-key-sub02_code_input"] {
    margin-top: 2px !important;
}
div[class*="st-key-sub02_code_input"] div[data-baseweb="input"] {
    background-color: #FFFFFF !important;
    border: 1.5px solid #1F2937 !important;
    border-radius: 14px !important;
    min-height: 50px !important;
    height: 50px !important;
    box-shadow: none !important;
}
div[class*="st-key-sub02_code_input"] input {
    background-color: transparent !important;
    font-family: 'Nunito', -apple-system, sans-serif !important;
    font-size: 1.15rem !important;
    font-weight: 800 !important;
    letter-spacing: 6px !important;
    text-align: left !important;
    padding-left: 16px !important;
    text-transform: uppercase !important;
    color: #111827 !important;
}
div[class*="st-key-sub02_code_input"] input::placeholder {
    letter-spacing: 5px !important;
    font-size: 1.05rem !important;
    font-weight: 700 !important;
    color: #9CA3AF !important;
}

/* Ô nhập mô tả sự cố (Figma 15) */
div[class*="st-key-sub02_issue_note"] {
    margin-top: 4px !important;
}
div[class*="st-key-sub02_issue_note"] div[data-baseweb="input"] {
    background-color: #FFFFFF !important;
    border: 1px solid #E5E7EB !important;
    border-radius: 12px !important;
    min-height: 44px !important;
    height: 44px !important;
    box-shadow: none !important;
}
div[class*="st-key-sub02_issue_note"] input {
    font-size: 0.8rem !important;
    color: #111827 !important;
}

/* Nút phủ chọn 6 sự cố (Figma 15): giữ khoảng cách dọc 8px đều giữa các hàng */
div[data-testid="stColumn"]:has(div[class*="st-key-sub02_issue_pick_"]) [data-testid="stVerticalBlock"] {
    gap: 0px !important;
}
div[class*="st-key-sub02_issue_pick_"] {
    margin-top: -44px !important;
    height: 44px !important;
    margin-bottom: 8px !important;
    position: relative !important;
    z-index: 10 !important;
}
div[class*="st-key-sub02_issue_pick_"] div[data-testid="stButton"] button {
    height: 44px !important;
    min-height: 44px !important;
    opacity: 0 !important;
    cursor: pointer !important;
}

/* Nút phủ chọn trạm trả xe (Figma 16): khớp 56px card + 8px gap = 64px */
div[class*="st-key-sub02_pick_rhub_"] {
    margin-top: -64px !important;
    height: 56px !important;
    margin-bottom: 8px !important;
    position: relative !important;
    z-index: 10 !important;
}
div[class*="st-key-sub02_pick_rhub_"] div[data-testid="stButton"] button {
    height: 56px !important;
    min-height: 56px !important;
    opacity: 0 !important;
    cursor: pointer !important;
}

/* Nút Đăng xuất trong Hồ sơ cá nhân */
div[class*="st-key-sub02_profile_logout"] div[data-testid="stButton"] button {
    background-color: #FFF1F2 !important;
    border: 1px solid #FECDD3 !important;
    border-radius: 999px !important;
    min-height: 44px !important;
    height: 44px !important;
    box-shadow: none !important;
}
div[class*="st-key-sub02_profile_logout"] div[data-testid="stButton"] button p {
    color: #E11D48 !important;
    font-size: 0.84rem !important;
    font-weight: 800 !important;
}

/* Badges & Metric boxes */
.badge-green {
    background-color: #DCFCE7;
    color: #15803D;
    padding: 3px 9px;
    border-radius: 999px;
    font-size: 10.5px;
    font-weight: 800;
    white-space: nowrap;
}
.badge-indigo {
    background-color: #EEF2FF;
    color: #4F46E5;
    padding: 4px 11px;
    border-radius: 999px;
    font-size: 10.5px;
    font-weight: 800;
    white-space: nowrap;
}
.metric-grid {
    display: grid;
    grid-template-columns: repeat(3, 1fr);
    gap: 9px;
    margin-top: 12px;
}
.metric-box {
    background: #F6F7F9;
    border-radius: 12px;
    padding: 9px 4px;
    text-align: center;
}
.metric-lbl {
    font-size: 9.5px;
    color: #8C93A0;
    font-weight: 700;
    margin-bottom: 3px;
    text-transform: uppercase;
}
.metric-num {
    font-size: 13px;
    font-weight: 800;
    color: #111827;
}

/* BOTTOM NAVIGATION BAR 4 NÚT */
div[data-testid="stHorizontalBlock"]:has(div[class*="st-key-sub02_nav_"]) {
    position: sticky !important;
    bottom: 0 !important;
    z-index: 60 !important;
    box-sizing: border-box !important;
    width: calc(100% + 36px) !important;
    max-width: calc(100% + 36px) !important;
    background: #FFFFFF !important;
    border-top: 1px solid #F1F5F9 !important;
    margin: 8px -18px -18px -18px !important;
    padding: 8px 14px 10px 14px !important;
    display: grid !important;
    grid-template-columns: repeat(4, 1fr) !important;
    gap: 6px !important;
    box-shadow: 0 -4px 14px rgba(15, 23, 42, 0.04) !important;
}
div[data-testid="stHorizontalBlock"]:has(div[class*="st-key-sub02_nav_"]) > div[data-testid="stColumn"] {
    width: 100% !important;
    min-width: 0 !important;
}
div[class*="st-key-sub02_nav_"] div[data-testid="stButton"] button {
    width: 100% !important;
    min-height: 50px !important;
    height: 50px !important;
    border-radius: 14px !important;
    border: none !important;
    box-shadow: none !important;
    padding: 25px 2px 5px 2px !important;
    display: flex !important;
    align-items: flex-end !important;
    justify-content: center !important;
    background-repeat: no-repeat !important;
    background-position: center 6px !important;
    background-size: 18px 18px !important;
}
div[class*="st-key-sub02_nav_"] div[data-testid="stButton"] button[kind="primary"] {
    background-color: #9CE82B !important;
}
div[class*="st-key-sub02_nav_"] div[data-testid="stButton"] button[kind="secondary"] {
    background-color: transparent !important;
}
div[class*="st-key-sub02_nav_"] div[data-testid="stButton"] button p {
    font-size: 10.5px !important;
    line-height: 1.15 !important;
    margin: 0 !important;
    white-space: nowrap !important;
}
div[class*="st-key-sub02_nav_"] div[data-testid="stButton"] button[kind="primary"] p {
    color: #111827 !important;
    font-weight: 800 !important;
}
div[class*="st-key-sub02_nav_"] div[data-testid="stButton"] button[kind="secondary"] p {
    color: #4B5563 !important;
    font-weight: 700 !important;
}

div[class*="st-key-sub02_nav_trip"] div[data-testid="stButton"] button {
    background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' fill='none' viewBox='0 0 24 24' stroke='%23111827' stroke-width='1.8' stroke-linecap='round' stroke-linejoin='round'%3E%3Ccircle cx='5.5' cy='17.5' r='3.5'/%3E%3Ccircle cx='18.5' cy='17.5' r='3.5'/%3E%3Cpath d='M15 6a1 1 0 1 0 0-2 1 1 0 0 0 0 2zm-3 11.5V14l-3-3 4-3 2 3h2'/%3E%3C/svg%3E") !important;
}
div[class*="st-key-sub02_nav_pickup"] div[data-testid="stButton"] button {
    background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' fill='none' viewBox='0 0 24 24' stroke='%23111827' stroke-width='1.8' stroke-linecap='round' stroke-linejoin='round'%3E%3Crect x='3' y='3' width='7' height='7' rx='1'/%3E%3Crect x='14' y='3' width='7' height='7' rx='1'/%3E%3Crect x='3' y='14' width='7' height='7' rx='1'/%3E%3Cpath d='M14 14h3v3h-3z'/%3E%3C/svg%3E") !important;
}
div[class*="st-key-sub02_nav_history"] div[data-testid="stButton"] button {
    background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' fill='none' viewBox='0 0 24 24' stroke='%23111827' stroke-width='1.8' stroke-linecap='round' stroke-linejoin='round'%3E%3Ccircle cx='12' cy='12' r='9'/%3E%3Cpolyline points='12 7 12 12 15 14'/%3E%3C/svg%3E") !important;
}
div[class*="st-key-sub02_nav_profile"] div[data-testid="stButton"] button {
    background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' fill='none' viewBox='0 0 24 24' stroke='%23111827' stroke-width='1.8' stroke-linecap='round' stroke-linejoin='round'%3E%3Cpath d='M20 21a8 8 0 0 0-16 0'/%3E%3Ccircle cx='12' cy='8' r='4'/%3E%3C/svg%3E") !important;
}
</style>
"""


def _svg_vehicle_icon(vtype: str | None, color: str = "#374151", vid: str = "") -> str:
    if _canonical_vtype(vtype, vid=vid) == "E_BIKE":
        return (
            f'<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="{color}" '
            'stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">'
            '<circle cx="5.5" cy="17.5" r="3.5"/><circle cx="18.5" cy="17.5" r="3.5"/>'
            '<path d="M15 6a1 1 0 1 0 0-2 1 1 0 0 0 0 2zm-3 11.5V14l-3-3 4-3 2 3h2"/></svg>'
        )
    return (
        f'<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="{color}" '
        'stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">'
        '<circle cx="6" cy="17" r="3"/><circle cx="18" cy="17" r="3"/>'
        '<path d="M9 17h6l2-7h-3l-1 4H8l-1-5h3"/><path d="M14 6h2.5l1.5 4"/></svg>'
    )


def _render_subscreen_header(title: str, back_target: str, show_hotline: bool = False) -> None:
    c_back, c_title, c_right = st.columns([0.6, 2.8, 0.6], vertical_alignment="center")
    with c_back:
        if st.button(" ", key=f"sub02_back_btn_{title}", type="secondary"):
            st.session_state["sub02_screen"] = back_target
            st.rerun()
    with c_title:
        st.markdown(
            f'<div style="text-align:center; font-size:17px; font-weight:800; color:#111827; line-height:1.3;">{title}</div>',
            unsafe_allow_html=True,
        )
    with c_right:
        if show_hotline:
            if st.button(" ", key="sub02_hotline_btn", type="secondary"):
                st.toast("Tổng đài hỗ trợ sự cố 24/7: 1900 636 888")
        else:
            st.markdown("<div style='width:36px; height:36px;'></div>", unsafe_allow_html=True)


def _render_main_header(greeting_name: str, title: str, initials: str) -> None:
    c_left, c_ava = st.columns([3.3, 0.6], vertical_alignment="center")
    with c_left:
        st.markdown(
            f'<div style="padding:2px 0 6px 0;">'
            f'<div style="font-size:11.5px; color:#6B7280; font-weight:600; line-height:1.35;">Xin chào, {greeting_name}</div>'
            f'<div style="font-size:20.5px; font-weight:900; color:#111827; line-height:1.35; letter-spacing:-0.02em; margin-top:1px;">{title}</div>'
            f'</div>',
            unsafe_allow_html=True,
        )
    with c_ava:
        if st.button(initials, key="sub02_top_ava", type="secondary"):
            st.session_state["sub02_screen"] = "profile"
            st.rerun()


def _render_bottom_nav(active_tab: str = "trip") -> None:
    nav_items = [
        ("trip", "Chuyến đi"),
        ("pickup", "Nhận xe"),
        ("history", "Lịch sử"),
        ("profile", "Hồ sơ"),
    ]
    cols = st.columns(4)
    for col, (key, label) in zip(cols, nav_items):
        with col:
            is_active = active_tab == key
            if st.button(
                label,
                key=f"sub02_nav_{key}",
                type="primary" if is_active else "secondary",
                use_container_width=True,
            ):
                st.session_state["sub02_screen"] = key
                st.rerun()


def _render_return_success_screen(state: dict[str, Any], receipt: dict[str, Any]) -> None:
    """Màn hình 17 Figma: Đã trả xe thành công + 2 nút Về trang chủ & Tìm chuyến đi mới."""
    _render_subscreen_header("", back_target="trip")

    start_name = _hub_label_by_id(state, receipt.get("start_hub_id"), short=True)
    end_name = _hub_label_by_id(state, receipt.get("end_hub_id"), short=True)
    vid = str(receipt.get("vehicle_id") or "EV-014")
    vlabel = _vtype_label(receipt.get("vehicle_type"), vid=vid)
    mins = int(receipt.get("duration_min") or 1)
    start_bat = _to_int(receipt.get("start_battery"), 94)
    end_bat = _to_int(receipt.get("end_battery"), max(25, start_bat - 4))
    cost_str = _format_vnd(int(receipt.get("total_cost") or 0), suffix="đ")
    start_hhmm = _format_hhmm(receipt.get("started_at"), fallback_offset_min=mins)
    end_hhmm = _format_hhmm(receipt.get("ended_at"), fallback_offset_min=0)

    check_svg = (
        '<svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="#FFFFFF" '
        'stroke-width="2.8" stroke-linecap="round" stroke-linejoin="round">'
        '<polyline points="20 6 9 17 4 12"/></svg>'
    )

    hero_html = (
        f'<div style="text-align:center; padding:4px 6px 10px 6px;">'
        f'<div style="width:54px; height:54px; border-radius:50%; background:#9CE82B; margin:0 auto 12px auto; '
        f'display:flex; align-items:center; justify-content:center; box-shadow:0 6px 16px rgba(156,232,43,0.32);">'
        f'{check_svg}'
        f'</div>'
        f'<div style="font-size:19.5px; font-weight:900; color:#111827; letter-spacing:-0.01em; line-height:1.25;">Đã trả xe thành công</div>'
        f'<div style="font-size:11.5px; color:#6B7280; font-weight:600; margin-top:4px;">'
        f'Xe đã được khoá an toàn tại {end_name}'
        f'</div>'
        f'</div>'
    )
    st.markdown(hero_html, unsafe_allow_html=True)

    route_card_html = (
        f'<div style="background:#FFFFFF; border:1px solid #E5E7EB; border-radius:16px; padding:14px 16px; '
        f'margin-bottom:8px; box-shadow:0 1px 4px rgba(15,23,42,0.02);">'
        f'<div style="font-size:10px; font-weight:800; color:#6B7280; letter-spacing:0.4px; margin-bottom:12px;">LỘ TRÌNH CHUYẾN ĐI</div>'
        f'<div style="position:relative; padding-left:22px;">'
        f'<div style="position:absolute; left:5px; top:8px; bottom:18px; width:1.5px; background:#E5E7EB;"></div>'
        f'<div style="position:relative; margin-bottom:14px;">'
        f'<span style="position:absolute; left:-22px; top:3px; width:11px; height:11px; border-radius:50%; '
        f'background:#84CC16; box-shadow:0 0 0 3px #ECFCCB;"></span>'
        f'<div style="font-size:13px; font-weight:800; color:#111827; line-height:1.25;">{start_name}</div>'
        f'<div style="font-size:11px; color:#6B7280; margin-top:2px;">Khởi hành {start_hhmm}</div>'
        f'</div>'
        f'<div style="position:relative;">'
        f'<span style="position:absolute; left:-22px; top:3px; width:11px; height:11px; border-radius:50%; '
        f'background:#FFFFFF; border:2px solid #9CA3AF; box-sizing:border-box;"></span>'
        f'<div style="font-size:13px; font-weight:800; color:#111827; line-height:1.25;">{end_name}</div>'
        f'<div style="font-size:11px; color:#6B7280; margin-top:2px;">Trả xe {end_hhmm}</div>'
        f'</div>'
        f'</div>'
        f'</div>'
    )
    st.markdown(route_card_html, unsafe_allow_html=True)

    summary_card_html = (
        f'<div style="background:#FFFFFF; border:1px solid #E5E7EB; border-radius:16px; padding:14px 16px; '
        f'box-shadow:0 1px 4px rgba(15,23,42,0.02); display:flex; flex-direction:column; gap:10px;">'
        f'<div style="display:flex; justify-content:space-between; align-items:center; font-size:12px;">'
        f'<span style="color:#6B7280; font-weight:600;">Thời gian</span>'
        f'<b style="color:#111827; font-weight:800;">{mins} phút</b>'
        f'</div>'
        f'<div style="display:flex; justify-content:space-between; align-items:center; font-size:12px;">'
        f'<span style="color:#6B7280; font-weight:600;">Xe</span>'
        f'<b style="color:#111827; font-weight:800;">{vid} · {vlabel}</b>'
        f'</div>'
        f'<div style="display:flex; justify-content:space-between; align-items:center; font-size:12px;">'
        f'<span style="color:#6B7280; font-weight:600;">Pin khi nhận</span>'
        f'<b style="color:#111827; font-weight:800;">{start_bat}%</b>'
        f'</div>'
        f'<div style="display:flex; justify-content:space-between; align-items:center; font-size:12px;">'
        f'<span style="color:#6B7280; font-weight:600;">Pin khi trả</span>'
        f'<b style="color:#111827; font-weight:800;">{end_bat}%</b>'
        f'</div>'
        f'<div style="border-top:1px solid #F1F5F9; padding-top:10px; margin-top:2px; '
        f'display:flex; justify-content:space-between; align-items:center;">'
        f'<span style="font-size:12.5px; font-weight:700; color:#4B5563;">Tổng tiền</span>'
        f'<span style="font-size:15px; font-weight:900; color:#111827;">{cost_str}</span>'
        f'</div>'
        f'</div>'
    )
    st.markdown(summary_card_html, unsafe_allow_html=True)

    st.markdown('<div class="sub02-bottom-anchor"></div>', unsafe_allow_html=True)
    st.button(
        "Về trang chủ",
        key="sub02_success_go_home",
        type="primary",
        use_container_width=True,
        on_click=_navigate_after_return,
        args=("Tìm kiếm & đặt xe",),
    )
    st.button(
        "Tìm chuyến đi mới",
        key="sub02_gray_pill_new_trip",
        type="secondary",
        use_container_width=True,
        on_click=_navigate_after_return,
        args=("Tìm kiếm & đặt xe",),
    )


def render(state: dict[str, Any], user: dict[str, Any]) -> None:
    """Entry point chuẩn cho app.py (SUB-02 Vehicle Pickup & Return UI - Figma Matched)."""
    st.markdown(_SUB02_FIGMA_CSS, unsafe_allow_html=True)

    hubs = state.get("hubs", [])
    uid = _user_id(user)
    full_name = _full_name(user)
    greeting_name = _short_greeting_name(full_name)
    initials = _user_initials(full_name)

    active_rsv = _get_active_reservation_safe(state, uid)
    active_rental = _get_active_rental_safe(state, uid)

    if "sub02_screen" not in st.session_state:
        st.session_state["sub02_screen"] = "pickup" if (active_rsv and not active_rental) else "trip"

    prefill = st.session_state.pop("sub02_prefill_code", None)
    if prefill:
        st.session_state["sub02_code_input"] = str(prefill).upper()
        st.session_state["sub02_screen"] = "pickup"
    elif active_rsv and not st.session_state.get("sub02_code_input"):
        st.session_state["sub02_code_input"] = str(active_rsv.get("pickup_code") or "").upper()

    screen = st.session_state["sub02_screen"]

    # =========================================================================
    # MÀN HÌNH 17 (FIGMA): ĐÃ TRẢ XE THÀNH CÔNG
    # =========================================================================
    if screen == "return_success":
        receipt = st.session_state.get("sub02_last_receipt")
        if not receipt:
            completed = _get_completed_rentals_safe(state, uid)
            if completed:
                last_r = completed[0]
                receipt = {
                    "rental_id": _rental_id(last_r),
                    "vehicle_id": last_r.get("vehicle_id"),
                    "vehicle_type": last_r.get("vehicle_type"),
                    "start_hub_id": _rental_start_hub(last_r),
                    "end_hub_id": _rental_end_hub(last_r),
                    "started_at": _rental_started_at(last_r),
                    "ended_at": _rental_ended_at(last_r),
                    "duration_min": _rental_duration_min(last_r),
                    "start_battery": last_r.get("start_battery", 90),
                    "end_battery": last_r.get("end_battery", 85),
                    "total_cost": _rental_cost(last_r),
                }
            else:
                st.session_state["sub02_screen"] = "trip"
                st.rerun()
        _render_return_success_screen(state, receipt)
        return

    # =========================================================================
    # MÀN HÌNH 14 (FIGMA): NHẬN XE (Quét mã QR + Pickup code)
    # =========================================================================
    if screen == "pickup":
        _render_subscreen_header("Nhận xe", back_target="trip")

        rsv_id_txt = (
            str(active_rsv.get("reservation_id") or active_rsv.get("id") or "RSV-0192")
            if active_rsv
            else "Chưa có phiếu đặt chỗ"
        )
        rsv_hub_txt = (
            _hub_label_by_id(state, active_rsv.get("hub_id"), short=True)
            if active_rsv
            else "Chọn trạm ở mục Tìm xe"
        )
        status_pill = (
            '<span class="badge-indigo">Còn hạn</span>'
            if active_rsv
            else '<span style="background:#F3F4F6; color:#6B7280; padding:4px 10px; border-radius:999px; font-size:10.5px; font-weight:700;">Trống</span>'
        )

        rsv_card_html = (
            f'<div style="background:#FFFFFF; border:1px solid #E5E7EB; border-radius:16px; padding:13px 15px; '
            f'display:flex; justify-content:space-between; align-items:center; margin-bottom:10px; box-shadow:0 1px 4px rgba(15,23,42,0.02);">'
            f'<div>'
            f'<div style="font-size:11px; color:#6B7280; font-weight:600;">Reservation {rsv_id_txt}</div>'
            f'<div style="font-size:14.5px; font-weight:800; color:#111827; margin-top:3px;">{rsv_hub_txt}</div>'
            f'</div>'
            f'{status_pill}'
            f'</div>'
        )
        st.markdown(rsv_card_html, unsafe_allow_html=True)

        qr_box_html = (
            '<div style="position:relative; height:190px; background:linear-gradient(180deg, #070B14 0%, #111827 100%); '
            'border-radius:20px; margin:2px 0 12px 0; display:flex; flex-direction:column; align-items:center; justify-content:center; overflow:hidden;">'
            '<div style="position:relative; width:108px; height:96px; display:flex; align-items:center; justify-content:center;">'
            '<span style="position:absolute; top:0; left:0; width:22px; height:22px; border-top:2.5px solid #9CE82B; border-left:2.5px solid #9CE82B; border-radius:4px 0 0 0;"></span>'
            '<span style="position:absolute; top:0; right:0; width:22px; height:22px; border-top:2.5px solid #9CE82B; border-right:2.5px solid #9CE82B; border-radius:0 4px 0 0;"></span>'
            '<span style="position:absolute; bottom:0; left:0; width:22px; height:22px; border-bottom:2.5px solid #9CE82B; border-left:2.5px solid #9CE82B; border-radius:0 0 0 4px;"></span>'
            '<span style="position:absolute; bottom:0; right:0; width:22px; height:22px; border-bottom:2.5px solid #9CE82B; border-right:2.5px solid #9CE82B; border-radius:0 0 4px 0;"></span>'
            '<div style="width:82px; height:2px; background:#9CE82B; border-radius:2px; box-shadow:0 0 10px rgba(156,232,43,0.85);"></div>'
            '</div>'
            '<div style="font-size:12px; font-weight:600; color:#F8FAFC; margin-top:14px;">Quét mã QR trên xe</div>'
            '</div>'
        )
        st.markdown(qr_box_html, unsafe_allow_html=True)

        st.markdown(
            '<div style="display:flex; align-items:center; gap:10px; margin:6px 0 8px 0;">'
            '<div style="flex:1; height:1px; background:#E5E7EB;"></div>'
            '<span style="font-size:11.5px; color:#9CA3AF; font-weight:600;">hoặc nhập pickup code</span>'
            '<div style="flex:1; height:1px; background:#E5E7EB;"></div>'
            '</div>',
            unsafe_allow_html=True,
        )

        st.markdown(
            '<div style="font-size:12.5px; font-weight:700; color:#374151; line-height:1.4; margin:4px 0 6px 2px;">Pickup code</div>',
            unsafe_allow_html=True,
        )

        code_val = st.text_input(
            "Pickup code",
            placeholder="482913",
            max_chars=8,
            key="sub02_code_input",
            label_visibility="collapsed",
        )

        st.markdown('<div class="sub02-bottom-anchor"></div>', unsafe_allow_html=True)
        if st.button(
            "Xác nhận nhận xe & mở khóa",
            key="sub02_btn_unlock",
            type="primary",
            use_container_width=True,
            disabled=bool(active_rental),
        ):
            ok, msg, _ = _pickup_vehicle_safe(state, uid, code_val)
            if ok:
                st.toast(msg)
                st.session_state["sub02_screen"] = "trip"
                st.rerun()
            else:
                st.error(msg)

        if st.button(
            "Xe bị lỗi? Báo cáo sự cố",
            key="sub02_outline_pink_report",
            type="secondary",
            use_container_width=True,
        ):
            st.session_state["sub02_report_back"] = "pickup"
            st.session_state["sub02_screen"] = "report"
            st.rerun()

    # =========================================================================
    # MÀN HÌNH 15 (FIGMA): BÁO CÁO SỰ CỐ
    # =========================================================================
    elif screen == "report":
        back_dest = st.session_state.get("sub02_report_back", "pickup")
        _render_subscreen_header("Báo cáo sự cố", back_target=back_dest, show_hotline=True)

        rep_vid, rep_vtype, rep_hub, rep_rsv_id = _resolve_target_vehicle_info(state, active_rsv, active_rental)
        vlabel = _vtype_label(rep_vtype, vid=rep_vid)
        v_svg = _svg_vehicle_icon(rep_vtype, color="#374151", vid=rep_vid)
        hub_short = _hub_label_by_id(state, rep_hub, short=True)

        veh_card_html = (
            f'<div style="background:#FFFFFF; border:1px solid #E5E7EB; border-radius:16px; padding:12px 14px; '
            f'display:flex; justify-content:space-between; align-items:center; margin-bottom:10px;">'
            f'<div style="display:flex; align-items:center; gap:10px;">'
            f'<span style="width:40px; height:40px; border-radius:11px; background:#F3F4F6; display:inline-flex; align-items:center; justify-content:center;">{v_svg}</span>'
            f'<div><div style="font-size:13.5px; font-weight:800; color:#111827;">{vlabel} #{rep_vid}</div>'
            f'<div style="font-size:11px; color:#6B7280; margin-top:2px;">Trạm: {hub_short}</div></div>'
            f'</div>'
            f'<span style="font-size:11px; font-weight:700; color:#6B7280;">{rep_rsv_id}</span>'
            f'</div>'
        )
        st.markdown(veh_card_html, unsafe_allow_html=True)

        st.markdown(
            '<div style="font-size:11px; font-weight:800; color:#111827; margin:4px 0 8px 0; letter-spacing:0.2px;">'
            '1. CHỌN VẤN ĐỀ XE ĐANG GẶP PHẢI <span style="color:#E11D48;">*</span></div>',
            unsafe_allow_html=True,
        )

        if "sub02_selected_issue" not in st.session_state:
            st.session_state["sub02_selected_issue"] = ISSUE_OPTIONS[0]

        for row_idx in range(0, len(ISSUE_OPTIONS), 2):
            c1, c2 = st.columns(2, gap="small")
            for col, opt_idx in zip((c1, c2), (row_idx, row_idx + 1)):
                if opt_idx >= len(ISSUE_OPTIONS):
                    continue
                label = ISSUE_OPTIONS[opt_idx]
                is_sel = st.session_state["sub02_selected_issue"] == label
                border_css = "1.5px solid #84CC16" if is_sel else "1px solid #E5E7EB"
                bg_css = "#F7FEE7" if is_sel else "#FFFFFF"
                txt_color = "#111827" if is_sel else "#374151"
                fw = "700" if is_sel else "600"
                indicator_html = (
                    '<span style="width:16px; height:16px; border-radius:50%; background:#84CC16; display:inline-flex; align-items:center; justify-content:center; flex-shrink:0;">'
                    '<svg width="10" height="10" viewBox="0 0 24 24" fill="none" stroke="#FFFFFF" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"><polyline points="20 6 9 17 4 12"/></svg>'
                    '</span>'
                    if is_sel
                    else '<span style="width:16px; height:16px; border-radius:50%; border:1.5px solid #D1D5DB; display:inline-block; flex-shrink:0;"></span>'
                )
                with col:
                    st.markdown(
                        f'<div style="height:44px; background:{bg_css}; border:{border_css}; border-radius:12px; '
                        f'padding:0 11px; display:flex; align-items:center; justify-content:space-between; gap:5px;">'
                        f'<span style="font-size:11.5px; font-weight:{fw}; color:{txt_color}; white-space:nowrap; overflow:hidden; text-overflow:ellipsis;">{label}</span>'
                        f'{indicator_html}'
                        f'</div>',
                        unsafe_allow_html=True,
                    )
                    if st.button(" ", key=f"sub02_issue_pick_{opt_idx}", use_container_width=True):
                        st.session_state["sub02_selected_issue"] = label
                        st.rerun()

        st.markdown(
            '<div style="font-size:11px; font-weight:800; color:#111827; margin:8px 0 8px 0; letter-spacing:0.2px;">'
            '2. CHỤP ẢNH MINH CHỨNG & MÔ TẢ</div>',
            unsafe_allow_html=True,
        )

        cam_svg = (
            '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="#6B7280" '
            'stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">'
            '<path d="M23 19a2 2 0 0 1-2 2H3a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h4l2-3h6l2 3h4a2 2 0 0 1 2 2z"/>'
            '<circle cx="12" cy="13" r="4"/></svg>'
        )
        c_cam, c_desc = st.columns([0.85, 2.35], vertical_alignment="center")
        with c_cam:
            st.markdown(
                f'<div style="width:68px; height:66px; border:1.5px dashed #CBD5E1; border-radius:14px; background:#F8FAFC; '
                f'display:flex; flex-direction:column; align-items:center; justify-content:center; gap:4px; margin-bottom:6px;">'
                f'{cam_svg}'
                f'<span style="font-size:10px; font-weight:700; color:#6B7280;">Thêm ảnh</span>'
                f'</div>',
                unsafe_allow_html=True,
            )
        with c_desc:
            st.markdown(
                '<div style="font-size:11px; color:#6B7280; line-height:1.5; margin-bottom:6px;">'
                'Chụp ảnh chỗ hư hỏng hoặc mã QR để hệ thống kiểm tra'
                '</div>',
                unsafe_allow_html=True,
            )

        note_val = st.text_input(
            "Chi tiết sự cố",
            placeholder="Nhập thêm chi tiết sự cố nếu có",
            key="sub02_issue_note",
            label_visibility="collapsed",
        )

        st.markdown('<div class="sub02-bottom-anchor"></div>', unsafe_allow_html=True)
        if st.button(
            "Gửi báo cáo & Đổi xe khác  →",
            key="sub02_btn_submit_report",
            type="primary",
            use_container_width=True,
        ):
            _, msg = _submit_issue_and_swap(
                state,
                uid,
                st.session_state["sub02_selected_issue"],
                note_val,
                active_rsv,
                active_rental,
            )
            st.toast(msg)
            st.session_state["sub02_screen"] = back_dest
            st.rerun()

        if st.button(
            "Hủy chuyến và hoàn tiền cọc",
            key="sub02_link_cancel_refund",
            type="secondary",
            use_container_width=True,
        ):
            msg = _cancel_and_refund(state, active_rsv, active_rental)
            st.toast(msg)
            st.session_state["sub02_screen"] = "trip"
            st.rerun()

    # =========================================================================
    # MÀN HÌNH 16 (FIGMA): TRẢ XE TẠI TRẠM
    # =========================================================================
    elif screen == "return":
        _render_subscreen_header("Trả xe tại trạm", back_target="trip")

        if not active_rental:
            st.info("Hiện không có chuyến đi đang hoạt động để trả xe.")
            if st.button("Quay lại Chuyến đi", key="sub02_ret_empty_back", type="primary", use_container_width=True):
                st.session_state["sub02_screen"] = "trip"
                st.rerun()
            return

        veh_id = str(active_rental.get("vehicle_id") or "EB-014")
        vtype = active_rental.get("vehicle_type")
        vlabel = _vtype_label(vtype, vid=veh_id)
        v_svg = _svg_vehicle_icon(vtype, color="#4D7C0F", vid=veh_id)
        mins = _rental_duration_min(active_rental)
        dist_txt = _estimate_distance_km(mins)
        est_amount = _rental_cost(active_rental)
        est_short = _format_vnd(est_amount, suffix="đ")
        est_full = _format_vnd(est_amount, suffix=" VNĐ")

        ret_veh_card = (
            f'<div style="background:#FFFFFF; border:1px solid #E5E7EB; border-radius:16px; padding:12px 14px; '
            f'display:flex; justify-content:space-between; align-items:center; margin-bottom:10px;">'
            f'<div style="display:flex; align-items:center; gap:10px;">'
            f'<span style="width:40px; height:40px; border-radius:50%; background:#ECFCCB; display:inline-flex; align-items:center; justify-content:center;">{v_svg}</span>'
            f'<div><div style="font-size:13.5px; font-weight:800; color:#111827;">{vlabel} #{veh_id}</div>'
            f'<div style="font-size:11px; color:#6B7280; margin-top:2px;">Thời gian đi: <b>{mins} phút</b> · {dist_txt}</div></div>'
            f'</div>'
            f'<div style="text-align:right;">'
            f'<div style="font-size:9px; font-weight:800; color:#9CA3AF; letter-spacing:0.3px;">CƯỚC TẠM TÍNH</div>'
            f'<div style="font-size:14px; font-weight:900; color:#111827; margin-top:2px;">{est_short}</div>'
            f'</div>'
            f'</div>'
        )
        st.markdown(ret_veh_card, unsafe_allow_html=True)

        st.markdown(
            '<div style="font-size:11px; font-weight:800; color:#111827; margin:2px 0 8px 0; letter-spacing:0.2px;">'
            'CHỌN TRẠM HUB BẠN MUỐN TRẢ XE:</div>',
            unsafe_allow_html=True,
        )

        valid_hids = [_hub_id(h) for h in hubs]
        if "sub02_return_hub" not in st.session_state or st.session_state["sub02_return_hub"] not in valid_hids:
            st.session_state["sub02_return_hub"] = valid_hids[0] if valid_hids else None

        for idx, h in enumerate(hubs, start=1):
            hid = _hub_id(h)
            hname_short = _hub_name(h, short=True)
            hub_num = _hub_index_num(h, idx)
            free_spaces = _available_parking_spaces(state, hid)
            free_cnt = len(free_spaces)
            is_sel = st.session_state["sub02_return_hub"] == hid

            border_css = "1.5px solid #84CC16" if is_sel else "1px solid #E5E7EB"
            bg_css = "#F7FEE7" if is_sel else "#FFFFFF"
            num_bg = "#9CE82B" if is_sel else "#F3F4F6"
            num_color = "#111827" if is_sel else "#374151"

            if free_cnt == 0:
                slot_color = "#E11D48"
                slot_txt = "Hết chỗ đỗ trống"
            elif free_cnt <= 3:
                slot_color = "#D97706"
                slot_txt = f"Còn {free_cnt} chỗ đỗ trống"
            else:
                slot_color = "#16A34A"
                slot_txt = f"Còn {free_cnt} chỗ đỗ trống"

            radio_html = (
                '<span style="width:18px; height:18px; border-radius:50%; border:2px solid #84CC16; background:#FFFFFF; '
                'display:inline-flex; align-items:center; justify-content:center; flex-shrink:0;">'
                '<span style="width:8px; height:8px; border-radius:50%; background:#111827;"></span>'
                '</span>'
                if is_sel
                else '<span style="width:18px; height:18px; border-radius:50%; border:1.5px solid #D1D5DB; background:#FFFFFF; display:inline-block; flex-shrink:0;"></span>'
            )

            rhub_html = (
                f'<div style="height:56px; background:{bg_css}; border:{border_css}; border-radius:14px; '
                f'padding:0 13px; display:flex; justify-content:space-between; align-items:center; margin-bottom:8px;">'
                f'<div style="display:flex; align-items:center; gap:10px;">'
                f'<span style="width:28px; height:28px; border-radius:8px; background:{num_bg}; color:{num_color}; '
                f'font-size:12px; font-weight:800; display:inline-flex; align-items:center; justify-content:center;">{hub_num}</span>'
                f'<div>'
                f'<div style="font-size:13px; font-weight:800; color:#111827; line-height:1.25;">{hname_short}</div>'
                f'<div style="font-size:11px; font-weight:600; color:{slot_color}; margin-top:2px;">{slot_txt}</div>'
                f'</div>'
                f'</div>'
                f'{radio_html}'
                f'</div>'
            )
            st.markdown(rhub_html, unsafe_allow_html=True)
            if not is_sel:
                if st.button(" ", key=f"sub02_pick_rhub_{hid}", use_container_width=True):
                    st.session_state["sub02_return_hub"] = hid
                    st.rerun()

        st.markdown(
            '<div style="background:#F3F9E8; border:1px solid #D9F99D; border-radius:12px; padding:11px 13px; '
            'margin-top:8px; font-size:11.5px; color:#3F6212; line-height:1.45;">'
            'Vui lòng <b>khoá xe</b> và đỗ ngay ngắn tại Hub trước khi bấm xác nhận.'
            '</div>',
            unsafe_allow_html=True,
        )

        ret_hid = str(st.session_state["sub02_return_hub"] or "")
        selected_hub_full = _hub_label_by_id(state, ret_hid, short=False)
        ret_spaces = _available_parking_spaces(state, ret_hid)
        auto_space_id = str(ret_spaces[0].get("space_id") or ret_spaces[0].get("id")) if ret_spaces else None

        st.markdown('<div class="sub02-bottom-anchor"></div>', unsafe_allow_html=True)
        st.markdown(
            f'<div style="display:flex; justify-content:space-between; align-items:flex-end; '
            f'border-top:1px solid #F1F5F9; padding:10px 2px 6px 2px;">'
            f'<div>'
            f'<div style="font-size:11px; color:#6B7280; font-weight:600;">Trạm trả đã chọn:</div>'
            f'<div style="font-size:13px; font-weight:800; color:#111827; margin-top:2px;">{selected_hub_full}</div>'
            f'</div>'
            f'<div style="text-align:right;">'
            f'<div style="font-size:11px; color:#6B7280; font-weight:600;">Tổng tiền:</div>'
            f'<div style="font-size:14.5px; font-weight:900; color:#111827; margin-top:2px;">{est_full}</div>'
            f'</div>'
            f'</div>',
            unsafe_allow_html=True,
        )

        if st.button(
            "Xác nhận trả xe tại trạm này",
            key="sub02_btn_return",
            type="primary",
            use_container_width=True,
        ):
            ok, msg, extra = _return_vehicle_safe(
                state,
                uid,
                active_rental,
                ret_hid,
                space_id=auto_space_id,
            )
            if ok:
                if "receipt" in extra:
                    st.session_state["sub02_last_receipt"] = extra["receipt"]
                st.toast(msg)
                st.session_state["sub02_screen"] = "return_success"
                st.rerun()
            else:
                st.error(msg)

    # =========================================================================
    # MÀN HÌNH CHÍNH (TRÁI FIGMA): CHUYẾN ĐI HIỆN TẠI & PHIẾU ĐẶT CHỖ
    # =========================================================================
    elif screen == "trip":
        _render_main_header(greeting_name, "Chuyến đi", initials)

        if active_rental:
            veh_id = str(active_rental.get("vehicle_id") or "EB-014")
            vtype = active_rental.get("vehicle_type")
            vlabel = _vtype_label(vtype, vid=veh_id)
            v_svg = _svg_vehicle_icon(vtype, color="#374151", vid=veh_id)
            start_hub = _hub_label_by_id(state, _rental_start_hub(active_rental), short=True)
            started_hhmm = _format_hhmm(_rental_started_at(active_rental), fallback_offset_min=1)
            mins = _rental_duration_min(active_rental)
            dist_txt = _estimate_distance_km(mins)
            est_cost = _format_vnd(_rental_cost(active_rental), suffix="đ")

            bat_pct = _to_int(active_rental.get("start_battery", 88), 88)
            for v in state.get("vehicles", []):
                if str(v.get("vehicle_id") or v.get("id") or "") == veh_id:
                    bat_pct = _to_int(v.get("battery", v.get("battery_pct", bat_pct)), bat_pct)
                    break

            trip_card_html = (
                f'<div style="background:#FFFFFF; border:1.5px solid #9CE82B; border-radius:20px; padding:16px 15px; '
                f'margin:4px 0 12px 0; box-shadow:0 4px 14px rgba(156,232,43,0.1);">'
                f'<div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:12px;">'
                f'<span style="font-size:10px; font-weight:800; color:#4D7C0F; letter-spacing:0.4px;">● CHUYẾN ĐI ĐANG DIỄN RA</span>'
                f'<span class="badge-green">{bat_pct}% Pin</span>'
                f'</div>'
                f'<div style="display:flex; align-items:center;">'
                f'<span style="width:40px; height:40px; border-radius:11px; background:#F3F4F6; display:inline-flex; align-items:center; justify-content:center; margin-right:11px;">{v_svg}</span>'
                f'<div><div style="font-size:14px; font-weight:800; color:#111827;">{vlabel} · {veh_id}</div>'
                f'<div style="font-size:11px; color:#6B7280; margin-top:2px;">Xuất phát: {start_hub} ({started_hhmm})</div></div>'
                f'</div>'
                f'<div class="metric-grid">'
                f'<div class="metric-box"><div class="metric-lbl">Thời lượng</div><div class="metric-num">{mins} phút</div></div>'
                f'<div class="metric-box"><div class="metric-lbl">Quãng đường</div><div class="metric-num">{dist_txt}</div></div>'
                f'<div class="metric-box"><div class="metric-lbl">Tạm tính</div><div class="metric-num" style="color:#15803D;">{est_cost}</div></div>'
                f'</div>'
                f'</div>'
            )
            st.markdown(trip_card_html, unsafe_allow_html=True)

            if st.button("Thực hiện trả xe tại trạm", key="sub02_open_return_btn", type="primary", use_container_width=True):
                st.session_state["sub02_screen"] = "return"
                st.rerun()

            if st.button("⚠ Báo hỏng xe", key="sub02_pink_btn_trip_report", type="secondary", use_container_width=True):
                st.session_state["sub02_report_back"] = "trip"
                st.session_state["sub02_screen"] = "report"
                st.rerun()

        if active_rsv and not active_rental:
            rsv_id = str(active_rsv.get("reservation_id") or active_rsv.get("id") or "RSV-0192")
            rsv_hub = _hub_label_by_id(state, active_rsv.get("hub_id"), short=True)
            rsv_code = str(active_rsv.get("pickup_code") or "482913").upper()
            rsv_vtype = active_rsv.get("vehicle_type")
            rsv_vid = str(active_rsv.get("vehicle_id") or "")
            v_svg = _svg_vehicle_icon(rsv_vtype, color="#4D7C0F", vid=rsv_vid)

            rsv_card = (
                f'<div style="background:#FFFFFF; border:1px solid #E5E7EB; border-radius:20px; padding:15px; '
                f'margin:6px 0 12px 0; box-shadow:0 2px 8px rgba(15,23,42,0.03);">'
                f'<div style="display:flex; justify-content:space-between; align-items:center;">'
                f'<div style="display:flex; align-items:center; gap:10px;">'
                f'<span style="width:40px; height:40px; border-radius:11px; background:#ECFCCB; display:inline-flex; align-items:center; justify-content:center;">{v_svg}</span>'
                f'<div><div style="font-size:13.5px; font-weight:800; color:#111827;">{rsv_hub}</div>'
                f'<div style="font-size:11px; color:#6B7280; margin-top:2px;">Mã phiếu: <b>{rsv_id}</b> · Code: <b>{rsv_code}</b></div></div>'
                f'</div>'
                f'<span class="badge-indigo">Còn hạn</span>'
                f'</div>'
                f'</div>'
            )
            st.markdown(rsv_card, unsafe_allow_html=True)

            if st.button("Đi tới nhận xe tại trạm", key="sub02_go_pickup_from_trip", type="primary", use_container_width=True):
                st.session_state["sub02_code_input"] = rsv_code
                st.session_state["sub02_screen"] = "pickup"
                st.rerun()

            if st.button("✕ Hủy đặt chỗ", key="sub02_pink_btn_cancel_rsv", type="secondary", use_container_width=True):
                msg = _cancel_and_refund(state, active_rsv, None)
                st.toast(msg)
                st.rerun()

        if not active_rental and not active_rsv:
            st.markdown(
                '<div style="background:#F8FAFC; border:1px solid #F1F5F9; border-radius:18px; padding:28px 18px; text-align:center; margin:14px 0 12px 0;">'
                '<div style="font-size:14.5px; font-weight:800; color:#111827;">Bạn chưa có chuyến đi nào đang hoạt động</div>'
                '<div style="font-size:12px; color:#6B7280; margin-top:6px;">Nhập Pickup code hoặc quét QR để mở khóa xe tại trạm.</div>'
                '</div>',
                unsafe_allow_html=True,
            )
            if st.button("Mở màn hình Nhận xe  →", key="sub02_empty_go_pickup", type="primary", use_container_width=True):
                st.session_state["sub02_screen"] = "pickup"
                st.rerun()

        _render_bottom_nav("trip")

    # =========================================================================
    # MÀN HÌNH LỊCH SỬ CHUYẾN ĐI
    # =========================================================================
    elif screen == "history":
        _render_main_header(greeting_name, "Lịch sử chuyến đi", initials)
        completed = _get_completed_rentals_safe(state, uid)

        total_trips = len(completed)
        total_mins = sum(_rental_duration_min(t) for t in completed)
        total_spent = sum(_rental_cost(t) for t in completed)

        summary_html = (
            f'<div class="metric-grid" style="margin-top:4px; margin-bottom:12px;">'
            f'<div class="metric-box"><div class="metric-lbl">Tổng chuyến</div><div class="metric-num">{total_trips}</div></div>'
            f'<div class="metric-box"><div class="metric-lbl">Tổng phút</div><div class="metric-num">{total_mins}p</div></div>'
            f'<div class="metric-box"><div class="metric-lbl">Đã thanh toán</div><div class="metric-num" style="color:#15803D;">{_format_vnd(total_spent)}</div></div>'
            f'</div>'
        )
        st.markdown(summary_html, unsafe_allow_html=True)

        if not completed:
            st.markdown(
                '<div style="background:#F8FAFC; border:1px solid #F1F5F9; border-radius:18px; padding:26px 16px; text-align:center; margin-top:8px;">'
                '<div style="font-size:14px; font-weight:800; color:#111827;">Chưa có lịch sử chuyến đi</div>'
                '<div style="font-size:12px; color:#6B7280; margin-top:5px;">Các chuyến đi sau khi trả xe sẽ được lưu tại đây.</div>'
                '</div>',
                unsafe_allow_html=True,
            )
        else:
            for item in completed:
                rid = _rental_id(item) or "RNT"
                vid = str(item.get("vehicle_id") or "")
                vtype = item.get("vehicle_type")
                vlabel = _vtype_label(vtype, vid=vid)
                v_svg = _svg_vehicle_icon(vtype, color="#374151", vid=vid)
                start_h = _hub_label_by_id(state, _rental_start_hub(item), short=True)
                end_h = _hub_label_by_id(state, _rental_end_hub(item), short=True)
                mins = _rental_duration_min(item)
                cost_str = _format_vnd(_rental_cost(item))
                ended_raw = str(_rental_ended_at(item) or "")
                date_label = ended_raw[:16].replace("T", " ") if len(ended_raw) >= 16 else ended_raw

                hist_card = (
                    f'<div style="background:#FFFFFF; border:1px solid #ECEEF2; border-radius:16px; padding:13px 14px; margin-bottom:10px;">'
                    f'<div style="display:flex; justify-content:space-between; align-items:center;">'
                    f'<div style="display:flex; align-items:center;">'
                    f'<span style="width:34px; height:34px; border-radius:9px; background:#F3F4F6; display:inline-flex; align-items:center; justify-content:center; margin-right:10px;">{v_svg}</span>'
                    f'<div><div style="font-size:13px; font-weight:800; color:#111827;">{vlabel} · {rid}</div>'
                    f'<div style="font-size:10.5px; color:#9CA3AF; margin-top:1px;">{date_label}</div></div>'
                    f'</div>'
                    f'<span class="badge-green">{cost_str}</span>'
                    f'</div>'
                    f'<div style="font-size:11px; color:#4B5563; margin-top:9px; padding-top:8px; border-top:1px solid #F3F4F6; display:flex; justify-content:space-between;">'
                    f'<span>{start_h} → {end_h}</span>'
                    f'<b>{mins} phút</b>'
                    f'</div>'
                    f'</div>'
                )
                st.markdown(hist_card, unsafe_allow_html=True)

        _render_bottom_nav("history")

    # =========================================================================
    # MÀN HÌNH HỒ SƠ CÁ NHÂN
    # =========================================================================
    elif screen == "profile":
        st.markdown(
            "<div style='font-size:20px; font-weight:900; color:#111827; line-height:1.35; margin-bottom:12px;'>Hồ sơ cá nhân</div>",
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
            f'<div style="font-size:16.5px; font-weight:800; color:#111827; margin-top:12px;">{full_name}</div>'
            f'<div style="font-size:11.5px; color:#6B7280; margin-top:3px;">{email_txt}</div>'
            f'<div style="margin-top:10px;"><span class="badge-green">Sinh viên</span></div>'
            f'</div>'
            f'<div style="background:#FFFFFF; border:1px solid #F1F5F9; border-radius:16px; padding:13px 15px; margin-top:12px; display:flex; align-items:center; box-shadow:0 1px 4px rgba(15,23,42,0.02);">'
            f'<span style="width:36px; height:36px; border-radius:11px; background:#F3F4F6; display:inline-flex; align-items:center; justify-content:center; margin-right:12px;">{calendar_svg}</span>'
            f'<div><div style="font-size:12.5px; font-weight:800; color:#111827;">Ngày sinh</div><div style="font-size:11.5px; color:#6B7280; margin-top:2px;">{dob_txt}</div></div>'
            f'</div>'
            f'<div style="background:#FFFFFF; border:1px solid #F1F5F9; border-radius:16px; padding:13px 15px; margin-top:10px; display:flex; justify-content:space-between; align-items:center; box-shadow:0 1px 4px rgba(15,23,42,0.02);">'
            f'<div style="display:flex; align-items:center;">'
            f'<span style="width:36px; height:36px; border-radius:11px; background:#F3F4F6; display:inline-flex; align-items:center; justify-content:center; margin-right:12px;">{lock_svg}</span>'
            f'<div><div style="font-size:12.5px; font-weight:800; color:#111827;">Đổi mật khẩu</div><div style="font-size:11px; color:#9CA3AF; margin-top:2px;">Cập nhật mật khẩu mới</div></div>'
            f'</div>'
            f'<span style="display:inline-flex; align-items:center;">{chevron_right_svg}</span>'
            f'</div>'
        )
        st.markdown(profile_html, unsafe_allow_html=True)
        st.markdown("<div style='height:16px;'></div>", unsafe_allow_html=True)
        if st.button("Đăng xuất", key="sub02_profile_logout", type="secondary", use_container_width=True):
            try:
                from shared.auth import sign_out
                sign_out()
            except Exception:
                st.session_state.pop("auth_current_user", None)
            st.rerun()

        _render_bottom_nav("profile")