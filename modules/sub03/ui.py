from __future__ import annotations
from shared.student_components import render_shared_mine, render_shared_profile

from datetime import datetime, timedelta, timezone
import inspect
import random
from typing import Any

import streamlit as st
import modules.sub03.service as svc


FIGMA_HUB_SHORT: dict[str, str] = {
    "HUB-03": "ĐH Bách Khoa (CS2)",
    "HUB-02": "KTX Khu A",
    "HUB-01": "Ga Metro ĐHQG",
    "HUB-04": "KTX Khu B",
    "HUB-05": "Nhà Điều hành ĐHQG",
}

FIGMA_HUB_FULL: dict[str, str] = {
    "HUB-03": "Trạm ĐH Bách Khoa (CS2)",
    "HUB-02": "Trạm KTX Khu A",
    "HUB-01": "Trạm Ga Metro ĐHQG",
    "HUB-04": "Trạm KTX Khu B",
    "HUB-05": "Nhà Điều hành ĐHQG",
}

PREFERRED_HUB_ORDER: list[str] = ["HUB-03", "HUB-02", "HUB-01", "HUB-04", "HUB-05"]

PARKING_SHIFTS: list[dict[str, str]] = [
    {"id": "MORNING", "title": "Ca sáng", "short_time": "07h - 12h", "receipt_time": "07:00 - 12:00 (Hôm nay)"},
    {"id": "AFTERNOON", "title": "Ca chiều", "short_time": "12h - 18h", "receipt_time": "12:00 - 18:00 (Hôm nay)"},
    {"id": "FULL_DAY", "title": "Cả ngày", "short_time": "07h - 22h", "receipt_time": "07:00 - 22:00 (Hôm nay)"},
]

CHARGING_SLOTS: list[dict[str, Any]] = [
    {"id": "S1", "time": "11:30 - 13:00", "avail": 2, "full": False},
    {"id": "S2", "time": "13:30 - 15:00", "avail": 5, "full": False},
    {"id": "S3", "time": "15:30 - 17:00", "avail": 0, "full": True},
    {"id": "S4", "time": "17:30 - 19:00", "avail": 3, "full": False},
]

_VN_TZ = timezone(timedelta(hours=7))


def _now_iso() -> str:
    return datetime.now(_VN_TZ).isoformat(timespec="seconds")


def _hub_id(hub: dict[str, Any]) -> str:
    return str(hub.get("hub_id") or hub.get("id") or "")


def _hub_short_name(hub: dict[str, Any]) -> str:
    hid = _hub_id(hub)
    if hid in FIGMA_HUB_SHORT:
        return FIGMA_HUB_SHORT[hid]
    raw = str(hub.get("name") or hid)
    return raw.replace("Trạm ", "")


def _hub_full_name(hub: dict[str, Any]) -> str:
    hid = _hub_id(hub)
    if hid in FIGMA_HUB_FULL:
        return FIGMA_HUB_FULL[hid]
    raw = str(hub.get("name") or hid)
    return raw if raw.startswith("Trạm") else f"Trạm {raw}"


def _hub_short_by_id(state: dict[str, Any], hid: str) -> str:
    if hid in FIGMA_HUB_SHORT:
        return FIGMA_HUB_SHORT[hid]
    for h in state.get("hubs", []):
        if _hub_id(h) == hid:
            return _hub_short_name(h)
    return hid


def _hub_full_by_id(state: dict[str, Any], hid: str) -> str:
    if hid in FIGMA_HUB_FULL:
        return FIGMA_HUB_FULL[hid]
    for h in state.get("hubs", []):
        if _hub_id(h) == hid:
            return _hub_full_name(h)
    return hid


def _ordered_hubs(state: dict[str, Any]) -> list[dict[str, Any]]:
    hubs = list(state.get("hubs", []))
    order_map = {hid: idx for idx, hid in enumerate(PREFERRED_HUB_ORDER)}
    hubs.sort(key=lambda h: order_map.get(_hub_id(h), 99))
    return hubs


def _user_id(user: dict[str, Any]) -> str:
    return str(user.get("user_id") or user.get("id") or "STU-001")


def _full_name(user: dict[str, Any]) -> str:
    return str(user.get("display_name") or user.get("name") or "Nguyễn Văn A")


def _user_email(user: dict[str, Any]) -> str:
    raw = str(user.get("username") or user.get("email") or "2410xxx@hcmut.edu.vn")
    return raw if "@" in raw else "2410xxx@hcmut.edu.vn"


def _user_initials(full_name: str) -> str:
    parts = [p for p in full_name.strip().split() if p]
    if len(parts) >= 2:
        return (parts[0][0] + parts[-1][0]).upper()
    return (full_name[:2] if full_name else "NA").upper()


def _format_slot_code(raw_id: str, idx: int) -> str:
    digits = "".join(ch for ch in raw_id if ch.isdigit())
    if digits:
        return f"P-{int(digits):02d}"
    return f"P-{idx:02d}"


def _format_charger_code(raw_id: str, idx: int) -> str:
    digits = "".join(ch for ch in raw_id if ch.isdigit())
    if digits:
        return f"Trụ #{int(digits):02d}"
    return f"Trụ #{idx:02d}"


def _spaced_pin(pin: Any) -> str:
    raw = "".join(ch for ch in str(pin or "544284") if not ch.isspace())
    return " ".join(list(raw))


def _hub_parking_slots(state: dict[str, Any], hid: str) -> list[dict[str, Any]]:
    raw_list = [p for p in state.get("parking_spaces", []) if p.get("hub_id") == hid]
    if not raw_list:
        return [
            {"raw_id": f"PS-{i:03d}", "code": f"P-{i:02d}", "available": i != 2, "ref": None}
            for i in range(1, 7)
        ]
    slots: list[dict[str, Any]] = []
    for idx, p in enumerate(raw_list[:6], start=1):
        rid = str(p.get("space_id") or p.get("id") or f"PS-{idx:03d}")
        st_val = str(p.get("status") or "AVAILABLE").upper()
        slots.append(
            {
                "raw_id": rid,
                "code": _format_slot_code(rid, idx),
                "available": st_val == "AVAILABLE",
                "ref": p,
            }
        )
    return slots


def _hub_charging_points(state: dict[str, Any], hid: str) -> list[dict[str, Any]]:
    raw_list = [c for c in state.get("charging_points", []) if c.get("hub_id") == hid]
    if not raw_list:
        return [
            {"raw_id": "CP-01", "code": "Trụ #01", "status": "OCCUPIED", "ref": None},
            {"raw_id": "CP-02", "code": "Trụ #02", "status": "AVAILABLE", "ref": None},
            {"raw_id": "CP-03", "code": "Trụ #03", "status": "MAINTENANCE", "ref": None},
            {"raw_id": "CP-04", "code": "Trụ #04", "status": "AVAILABLE", "ref": None},
        ]
    points: list[dict[str, Any]] = []
    for idx, c in enumerate(raw_list[:4], start=1):
        rid = str(c.get("point_id") or c.get("charger_id") or c.get("id") or f"CP-{idx:02d}")
        st_val = str(c.get("status") or "AVAILABLE").upper()
        points.append(
            {
                "raw_id": rid,
                "code": _format_charger_code(rid, idx),
                "status": st_val,
                "ref": c,
            }
        )
    return points


def _count_free_parking(state: dict[str, Any], hid: str) -> int:
    spaces = [p for p in state.get("parking_spaces", []) if p.get("hub_id") == hid]
    if not spaces:
        return 5
    return sum(1 for p in spaces if str(p.get("status") or "").upper() == "AVAILABLE")


def _count_free_chargers(state: dict[str, Any], hid: str) -> int:
    chargers = [c for c in state.get("charging_points", []) if c.get("hub_id") == hid]
    if not chargers:
        return 4
    return sum(1 for c in chargers if str(c.get("status") or "").upper() == "AVAILABLE")


def _book_parking_safe(
    state: dict[str, Any],
    student_id: str,
    hub_id: str,
    slot_info: dict[str, Any],
    shift_info: dict[str, str],
) -> tuple[bool, str, dict[str, Any]]:
    raw_space_id = slot_info["raw_id"]
    display_code = slot_info["code"]
    gate_pin = f"{random.randint(100000, 999999)}"

    for fn_name in ("reserve_parking", "book_parking", "create_parking_session", "park_vehicle"):
        fn = getattr(svc, fn_name, None)
        if callable(fn):
            try:
                sig = inspect.signature(fn)
                kwargs: dict[str, Any] = {}
                for pname, param in sig.parameters.items():
                    if pname == "state":
                        continue
                    low = pname.lower()
                    if any(k in low for k in ("student", "user", "member")):
                        kwargs[pname] = student_id
                    elif "hub" in low or "station" in low:
                        kwargs[pname] = hub_id
                    elif "space" in low or "slot" in low:
                        kwargs[pname] = raw_space_id
                    elif "plate" in low or "license" in low:
                        kwargs[pname] = "59-MĐ1 246.80"
                    elif "shift" in low or "time" in low or "window" in low:
                        kwargs[pname] = shift_info["receipt_time"]
                    elif param.default is inspect.Parameter.empty:
                        kwargs[pname] = student_id
                fn(state, **kwargs)
                break
            except Exception:
                pass

    if slot_info.get("ref") is not None:
        slot_info["ref"]["status"] = "OCCUPIED"
        slot_info["ref"]["occupied_by"] = student_id

    bookings = state.setdefault("sub03_bookings", [])
    booking_id = f"PRK-{len(bookings) + 1:03d}"
    record = {
        "booking_id": booking_id,
        "kind": "PARKING",
        "student_id": student_id,
        "hub_id": hub_id,
        "hub_short": _hub_short_by_id(state, hub_id),
        "code": display_code,
        "raw_id": raw_space_id,
        "shift_title": shift_info["title"],
        "time_window": shift_info["receipt_time"],
        "price_text": "2.000 VNĐ",
        "pin_code": gate_pin,
        "checked_in": False,
        "status": "ACTIVE",
        "created_at": _now_iso(),
    }
    bookings.append(record)
    return True, "Đặt chỗ đỗ thành công!", record


def _book_charging_safe(
    state: dict[str, Any],
    student_id: str,
    hub_id: str,
    charger_info: dict[str, Any],
    time_slot: dict[str, Any],
) -> tuple[bool, str, dict[str, Any]]:
    raw_point_id = charger_info["raw_id"]
    display_code = charger_info["code"].upper()
    pin_code = f"{random.randint(100000, 999999)}"

    for fn_name in ("schedule_charging", "book_charging", "create_charging_request", "request_charging"):
        fn = getattr(svc, fn_name, None)
        if callable(fn):
            try:
                sig = inspect.signature(fn)
                kwargs: dict[str, Any] = {}
                for pname, param in sig.parameters.items():
                    if pname == "state":
                        continue
                    low = pname.lower()
                    if any(k in low for k in ("student", "user", "member")):
                        kwargs[pname] = student_id
                    elif "hub" in low or "station" in low:
                        kwargs[pname] = hub_id
                    elif any(k in low for k in ("point", "charger", "port")):
                        kwargs[pname] = raw_point_id
                    elif "time" in low or "slot" in low or "window" in low:
                        kwargs[pname] = time_slot["time"]
                    elif param.default is inspect.Parameter.empty:
                        kwargs[pname] = student_id
                fn(state, **kwargs)
                break
            except Exception:
                pass

    if charger_info.get("ref") is not None:
        charger_info["ref"]["status"] = "OCCUPIED"

    bookings = state.setdefault("sub03_bookings", [])
    booking_id = f"CHG-{len(bookings) + 1:03d}"
    record = {
        "booking_id": booking_id,
        "kind": "CHARGING",
        "student_id": student_id,
        "hub_id": hub_id,
        "hub_short": _hub_short_by_id(state, hub_id),
        "code": display_code,
        "raw_id": raw_point_id,
        "time_window": f"{time_slot['time']} (Hôm nay)",
        "price_text": "1.000 VNĐ/kWh",
        "pin_code": pin_code,
        "checked_in": False,
        "status": "ACTIVE",
        "created_at": _now_iso(),
    }
    bookings.append(record)
    return True, "Đăng ký lịch sạc thành công!", record


def _release_resource(state: dict[str, Any], booking: dict[str, Any]) -> None:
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


def _complete_booking(state: dict[str, Any], booking: dict[str, Any]) -> None:
    booking["status"] = "COMPLETED"
    booking["ended_at"] = _now_iso()
    _release_resource(state, booking)


def _cancel_booking(state: dict[str, Any], booking: dict[str, Any]) -> None:
    booking["status"] = "CANCELLED"
    booking["ended_at"] = _now_iso()
    _release_resource(state, booking)


_SUB03_FIGMA_CSS = """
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

/* Khung Mobile chuẩn iPhone 16 & 17 Pro Max (393px x 844px) */
[data-testid="stMain"] .block-container {
    box-sizing: border-box !important;
    width: 100% !important;
    max-width: 393px !important;
    height: 844px !important;
    max-height: calc(100vh - 24px) !important;
    flex: 0 0 auto !important;
    display: flex !important;
    flex-direction: column !important;
    padding: 22px 20px 16px 20px !important;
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

/* Kéo giãn wrapper gốc của Streamlit để đẩy footer/nút xác nhận xuống sát đáy khung */
[data-testid="stMain"] .block-container > div[data-testid="stVerticalBlockBorderWrapper"],
[data-testid="stMain"] .block-container > div[data-testid="stVerticalBlockBorderWrapper"] > div {
    flex: 1 1 auto !important;
    display: flex !important;
    flex-direction: column !important;
    min-height: 100% !important;
}
[data-testid="stMain"] .block-container [data-testid="stVerticalBlock"]:not([data-testid="stHorizontalBlock"] [data-testid="stVerticalBlock"]):not([data-testid="stVerticalBlock"] [data-testid="stVerticalBlock"]) {
    flex: 1 1 auto !important;
    display: flex !important;
    flex-direction: column !important;
    min-height: 100% !important;
    gap: 0.85rem !important;
}

/* Đẩy Bottom Nav & Cụm nút xác nhận xuống sát đáy màn hình như Figma */
[data-testid="stMain"] .block-container [data-testid="stVerticalBlock"]:not([data-testid="stHorizontalBlock"] [data-testid="stVerticalBlock"]):not([data-testid="stVerticalBlock"] [data-testid="stVerticalBlock"]) > div:has(div[class*="st-key-sub03_nav_"]),
[data-testid="stMain"] .block-container [data-testid="stVerticalBlock"]:not([data-testid="stHorizontalBlock"] [data-testid="stVerticalBlock"]):not([data-testid="stVerticalBlock"] [data-testid="stVerticalBlock"]) > div:has(div[class*="st-key-sub03_bottom_dock"]) {
    margin-top: auto !important;
}

/* Cụm footer tóm tắt + nút xác nhận ở cuối trang */
div[class*="st-key-sub03_bottom_dock"] {
    margin-top: auto !important;
    position: sticky !important;
    bottom: -16px !important;
    z-index: 50 !important;
    background-color: #FFFFFF !important;
    padding-top: 6px !important;
    padding-bottom: 14px !important;
    margin-bottom: -14px !important;
}
div[class*="st-key-sub03_bottom_dock"] [data-testid="stVerticalBlock"] {
    gap: 0.65rem !important;
    min-height: 0 !important;
}

/* Primary CTA Button (#9CE82B chuẩn Figma) */
div[data-testid="stButton"] button[kind="primary"] {
    background-color: #9CE82B !important;
    color: #111827 !important;
    border: none !important;
    border-radius: 999px !important;
    font-weight: 800 !important;
    font-size: 1rem !important;
    min-height: 52px !important;
    box-shadow: 0 4px 12px rgba(156, 232, 43, 0.28) !important;
}
div[data-testid="stButton"] button[kind="primary"] p {
    color: #111827 !important;
    font-weight: 800 !important;
    font-size: 1rem !important;
}
div[data-testid="stButton"] button[kind="primary"]:hover {
    background-color: #8FD920 !important;
}

/* =========================================================================
   THẺ "CỦA TÔI" (ĐẶT CHỖ & CHUYẾN ĐI)
   ========================================================================= */
div[class*="st-key-sub03_active_card_"] {
    background-color: #FFFFFF !important;
    border: 2px solid #9CE82B !important;
    border-radius: 20px !important;
    padding: 16px 15px !important;
    box-shadow: 0 4px 16px rgba(156, 232, 43, 0.14) !important;
}
div[class*="st-key-sub03_ticket_card_"] {
    background-color: #FFFFFF !important;
    border: 1px solid #E5E7EB !important;
    border-radius: 20px !important;
    padding: 16px 15px !important;
    box-shadow: 0 2px 10px rgba(15, 23, 42, 0.03) !important;
}
div[class*="st-key-sub03_active_card_"] > [data-testid="stVerticalBlock"],
div[class*="st-key-sub03_ticket_card_"] > [data-testid="stVerticalBlock"] {
    gap: 0.55rem !important;
    min-height: 0 !important;
}

/* Hộp xám chứa Mã PIN / Pickup code + Nút Sao chép */
div[data-testid="stHorizontalBlock"]:has(div[class*="st-key-sub03_copy_"]) {
    background-color: #F8FAFC !important;
    border: 1px solid #F1F5F9 !important;
    border-radius: 14px !important;
    padding: 10px 12px !important;
    align-items: center !important;
    margin: 2px 0 !important;
}
div[class*="st-key-sub03_copy_"] div[data-testid="stButton"] button {
    background-color: #FFFFFF !important;
    border: 1px solid #E5E7EB !important;
    border-radius: 10px !important;
    min-height: 34px !important;
    height: 34px !important;
    padding: 0 10px !important;
    box-shadow: 0 1px 2px rgba(15, 23, 42, 0.04) !important;
}
div[class*="st-key-sub03_copy_"] div[data-testid="stButton"] button p {
    color: #374151 !important;
    font-size: 12px !important;
    font-weight: 700 !important;
    white-space: nowrap !important;
}
div[class*="st-key-sub03_copy_"] div[data-testid="stButton"] button:hover {
    background-color: #F9FAFB !important;
    border-color: #D1D5DB !important;
}

/* Nút xanh chính trong thẻ "Của tôi" */
div[class*="st-key-sub03_checkin_"] div[data-testid="stButton"] button[kind="primary"],
div[class*="st-key-sub03_finish_"] div[data-testid="stButton"] button[kind="primary"] {
    min-height: 44px !important;
    height: 44px !important;
    border-radius: 999px !important;
    box-shadow: 0 3px 10px rgba(156, 232, 43, 0.25) !important;
}
div[class*="st-key-sub03_checkin_"] div[data-testid="stButton"] button[kind="primary"] p,
div[class*="st-key-sub03_finish_"] div[data-testid="stButton"] button[kind="primary"] p {
    font-size: 13.5px !important;
    font-weight: 800 !important;
}

/* Nút hồng nhạt Hủy đặt chỗ / Báo sự cố */
div[class*="st-key-sub03_cancel_"] div[data-testid="stButton"] button,
div[class*="st-key-sub03_report_"] div[data-testid="stButton"] button {
    background-color: #FEF2F2 !important;
    border: none !important;
    border-radius: 999px !important;
    min-height: 40px !important;
    height: 40px !important;
    box-shadow: none !important;
}
div[class*="st-key-sub03_cancel_"] div[data-testid="stButton"] button p,
div[class*="st-key-sub03_report_"] div[data-testid="stButton"] button p {
    color: #E11D48 !important;
    font-size: 13px !important;
    font-weight: 700 !important;
}
div[class*="st-key-sub03_cancel_"] div[data-testid="stButton"] button:hover,
div[class*="st-key-sub03_report_"] div[data-testid="stButton"] button:hover {
    background-color: #FEE2E2 !important;
}

/* Hub selector pills (Màn hình 18) */
div[data-testid="stHorizontalBlock"]:has(div[class*="st-key-sub03_hub_pill_"]) {
    display: flex !important;
    flex-direction: row !important;
    gap: 8px !important;
    overflow-x: auto !important;
    scrollbar-width: none !important;
}
div[data-testid="stHorizontalBlock"]:has(div[class*="st-key-sub03_hub_pill_"])::-webkit-scrollbar {
    display: none !important;
}
div[data-testid="stHorizontalBlock"]:has(div[class*="st-key-sub03_hub_pill_"]) > div[data-testid="stColumn"] {
    flex: 0 0 auto !important;
    width: auto !important;
    min-width: fit-content !important;
}
div[class*="st-key-sub03_hub_pill_"] div[data-testid="stButton"] button {
    border-radius: 999px !important;
    min-height: 38px !important;
    height: 38px !important;
    padding: 0 15px !important;
    box-shadow: none !important;
}
div[class*="st-key-sub03_hub_pill_"] div[data-testid="stButton"] button[kind="primary"] {
    background-color: #111827 !important;
}
div[class*="st-key-sub03_hub_pill_"] div[data-testid="stButton"] button[kind="primary"] p {
    color: #FFFFFF !important;
    font-size: 13px !important;
    font-weight: 700 !important;
    white-space: nowrap !important;
}
div[class*="st-key-sub03_hub_pill_"] div[data-testid="stButton"] button[kind="secondary"] {
    background-color: #F3F4F6 !important;
    border: none !important;
}
div[class*="st-key-sub03_hub_pill_"] div[data-testid="stButton"] button[kind="secondary"] p {
    color: #4B5563 !important;
    font-size: 13px !important;
    font-weight: 700 !important;
    white-space: nowrap !important;
}

/* Nút phủ thẻ chọn dịch vụ (Màn hình 18) */
div[class*="st-key-sub03_svc_card_"] {
    margin-top: -126px !important;
    height: 112px !important;
    margin-bottom: 6px !important;
    position: relative !important;
    z-index: 10 !important;
}
div[class*="st-key-sub03_svc_card_"] div[data-testid="stButton"] button {
    height: 112px !important;
    min-height: 112px !important;
    opacity: 0 !important;
    cursor: pointer !important;
}

/* Header Sub-screens (< Back | Centered Title | Right action) */
div[data-testid="stHorizontalBlock"]:has(div[class*="st-key-sub03_back_btn"]) {
    display: flex !important;
    flex-direction: row !important;
    align-items: center !important;
    justify-content: space-between !important;
    gap: 8px !important;
    margin-bottom: 4px !important;
}
div[data-testid="stHorizontalBlock"]:has(div[class*="st-key-sub03_back_btn"]) > div[data-testid="stColumn"]:nth-child(1),
div[data-testid="stHorizontalBlock"]:has(div[class*="st-key-sub03_back_btn"]) > div[data-testid="stColumn"]:nth-child(3) {
    flex: 0 0 40px !important;
    width: 40px !important;
    min-width: 40px !important;
}
div[data-testid="stHorizontalBlock"]:has(div[class*="st-key-sub03_back_btn"]) > div[data-testid="stColumn"]:nth-child(2) {
    flex: 1 1 auto !important;
}
div[class*="st-key-sub03_back_btn"] div[data-testid="stButton"] button {
    width: 40px !important;
    min-width: 40px !important;
    max-width: 40px !important;
    height: 40px !important;
    min-height: 40px !important;
    border-radius: 50% !important;
    background-color: #F3F4F6 !important;
    border: none !important;
    padding: 0 !important;
    box-shadow: none !important;
    background-repeat: no-repeat !important;
    background-position: center !important;
    background-size: 18px 18px !important;
    background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' fill='none' viewBox='0 0 24 24' stroke='%23111827' stroke-width='2.3' stroke-linecap='round' stroke-linejoin='round'%3E%3Cpolyline points='15 18 9 12 15 6'/%3E%3C/svg%3E") !important;
}
div[class*="st-key-sub03_back_btn"] div[data-testid="stButton"] button p {
    opacity: 0 !important;
    font-size: 0 !important;
}

/* Nút "Đổi trạm" trong banner màn hình Đăng ký lịch sạc (Figma 20) */
div[data-testid="stHorizontalBlock"]:has(div[class*="st-key-sub03_change_hub"]) {
    background-color: #F8FAFC !important;
    border: 1px solid #F1F5F9 !important;
    border-radius: 16px !important;
    padding: 13px 16px !important;
    align-items: center !important;
}
div[class*="st-key-sub03_change_hub"] div[data-testid="stButton"] button {
    background: transparent !important;
    border: none !important;
    box-shadow: none !important;
    min-height: 32px !important;
    height: 32px !important;
    padding: 0 4px !important;
}
div[class*="st-key-sub03_change_hub"] div[data-testid="stButton"] button p {
    color: #4D7C0F !important;
    font-size: 13.5px !important;
    font-weight: 800 !important;
}

/* Nút phủ chọn ô đỗ xe (Màn hình 19) */
div[class*="st-key-sub03_pslot_"] {
    margin-top: -88px !important;
    height: 72px !important;
    margin-bottom: 6px !important;
    position: relative !important;
    z-index: 10 !important;
}
div[class*="st-key-sub03_pslot_"] div[data-testid="stButton"] button {
    height: 72px !important;
    min-height: 72px !important;
    opacity: 0 !important;
    cursor: pointer !important;
}

/* Nút phủ chọn ca gửi xe (Màn hình 19) */
div[class*="st-key-sub03_pshift_"] {
    margin-top: -90px !important;
    height: 74px !important;
    margin-bottom: 4px !important;
    position: relative !important;
    z-index: 10 !important;
}
div[class*="st-key-sub03_pshift_"] div[data-testid="stButton"] button {
    height: 74px !important;
    min-height: 74px !important;
    opacity: 0 !important;
    cursor: pointer !important;
}

/* Nút phủ chọn trụ sạc (Màn hình 20) */
div[class*="st-key-sub03_cpoint_"] {
    margin-top: -86px !important;
    height: 70px !important;
    margin-bottom: 4px !important;
    position: relative !important;
    z-index: 10 !important;
}
div[class*="st-key-sub03_cpoint_"] div[data-testid="stButton"] button {
    height: 70px !important;
    min-height: 70px !important;
    opacity: 0 !important;
    cursor: pointer !important;
}

/* Nút phủ chọn khung giờ sạc (Màn hình 20) */
div[class*="st-key-sub03_cslot_"] {
    margin-top: -90px !important;
    height: 74px !important;
    margin-bottom: 6px !important;
    position: relative !important;
    z-index: 10 !important;
}
div[class*="st-key-sub03_cslot_"] div[data-testid="stButton"] button {
    height: 74px !important;
    min-height: 74px !important;
    opacity: 0 !important;
    cursor: pointer !important;
}

/* BOTTOM NAVIGATION BAR 4 NÚT (Khám phá | Của tôi | Đỗ & Sạc | Hồ sơ) */
div[data-testid="stHorizontalBlock"]:has(div[class*="st-key-sub03_nav_"]) {
    position: sticky !important;
    bottom: -16px !important;
    z-index: 60 !important;
    box-sizing: border-box !important;
    width: calc(100% + 40px) !important;
    max-width: calc(100% + 40px) !important;
    background: #FFFFFF !important;
    border-top: 1px solid #F1F5F9 !important;
    margin: 12px -20px -16px -20px !important;
    padding: 10px 14px 12px 14px !important;
    display: grid !important;
    grid-template-columns: repeat(4, 1fr) !important;
    gap: 6px !important;
    box-shadow: 0 -4px 14px rgba(15, 23, 42, 0.04) !important;
}
div[data-testid="stHorizontalBlock"]:has(div[class*="st-key-sub03_nav_"]) > div[data-testid="stColumn"] {
    width: 100% !important;
    min-width: 0 !important;
}
div[class*="st-key-sub03_nav_"] div[data-testid="stButton"] button {
    width: 100% !important;
    min-height: 56px !important;
    height: 56px !important;
    border-radius: 14px !important;
    border: none !important;
    box-shadow: none !important;
    padding: 28px 2px 6px 2px !important;
    display: flex !important;
    align-items: flex-end !important;
    justify-content: center !important;
    background-repeat: no-repeat !important;
    background-position: center 7px !important;
    background-size: 20px 20px !important;
}
div[class*="st-key-sub03_nav_"] div[data-testid="stButton"] button[kind="primary"] {
    background-color: #9CE82B !important;
}
div[class*="st-key-sub03_nav_"] div[data-testid="stButton"] button[kind="secondary"] {
    background-color: transparent !important;
}
div[class*="st-key-sub03_nav_"] div[data-testid="stButton"] button p {
    font-size: 11.5px !important;
    line-height: 1.15 !important;
    margin: 0 !important;
    white-space: nowrap !important;
}
div[class*="st-key-sub03_nav_"] div[data-testid="stButton"] button[kind="primary"] p {
    color: #111827 !important;
    font-weight: 800 !important;
}
div[class*="st-key-sub03_nav_"] div[data-testid="stButton"] button[kind="secondary"] p {
    color: #4B5563 !important;
    font-weight: 700 !important;
}

div[class*="st-key-sub03_nav_discover"] div[data-testid="stButton"] button {
    background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' fill='none' viewBox='0 0 24 24' stroke='%23111827' stroke-width='1.8' stroke-linecap='round' stroke-linejoin='round'%3E%3Cpath d='M12 21s-6-5.33-6-10a6 6 0 1 1 12 0c0 4.67-6 10-6 10z'/%3E%3Ccircle cx='12' cy='11' r='2.5'/%3E%3C/svg%3E") !important;
}
div[class*="st-key-sub03_nav_mine"] div[data-testid="stButton"] button {
    background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' fill='none' viewBox='0 0 24 24' stroke='%23111827' stroke-width='1.8' stroke-linecap='round' stroke-linejoin='round'%3E%3Cpath d='M19 21l-7-5-7 5V5a2 2 0 0 1 2-2h10a2 2 0 0 1 2 2z'/%3E%3C/svg%3E") !important;
}
div[class*="st-key-sub03_nav_hub_select"] div[data-testid="stButton"] button {
    background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' fill='none' viewBox='0 0 24 24' stroke='%23111827' stroke-width='1.8' stroke-linecap='round' stroke-linejoin='round'%3E%3Crect x='5' y='3' width='14' height='18' rx='2'/%3E%3Cpath d='M13 8l-3 5h4l-3 5'/%3E%3C/svg%3E") !important;
}
div[class*="st-key-sub03_nav_profile"] div[data-testid="stButton"] button {
    background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' fill='none' viewBox='0 0 24 24' stroke='%23111827' stroke-width='1.8' stroke-linecap='round' stroke-linejoin='round'%3E%3Cpath d='M20 21a8 8 0 0 0-16 0'/%3E%3Ccircle cx='12' cy='8' r='4'/%3E%3C/svg%3E") !important;
}
</style>
"""


def _render_subscreen_header(title: str, back_target: str) -> None:
    c_back, c_title, c_right = st.columns([0.6, 2.8, 0.6], vertical_alignment="center")
    with c_back:
        if st.button(" ", key=f"sub03_back_btn_{title}_{back_target}", type="secondary"):
            st.session_state.pop("sub03_last_receipt", None)
            st.session_state["sub03_screen"] = back_target
            st.rerun()
    with c_title:
        st.markdown(
            f'<div style="text-align:center; font-size:21px; font-weight:800; color:#111827; line-height:1.3;">{title}</div>',
            unsafe_allow_html=True,
        )
    with c_right:
        st.markdown("<div style='width:40px; height:40px;'></div>", unsafe_allow_html=True)


def _render_bottom_nav(active_tab: str) -> None:
    nav_items = [
        ("discover", "Khám phá"),
        ("mine", "Của tôi"),
        ("hub_select", "Đỗ & Sạc"),
        ("profile", "Hồ sơ"),
    ]
    cols = st.columns(4)
    for col, (key, label) in zip(cols, nav_items):
        with col:
            is_active = active_tab == key
            if st.button(
                label,
                key=f"sub03_nav_{key}",
                type="primary" if is_active else "secondary",
                use_container_width=True,
            ):
                if key == "discover":
                    st.session_state["sub01_screen"] = "explore"
                    st.session_state["_pending_nav_page"] = "discovery"
                    st.rerun()
                else:
                    st.session_state["sub03_screen"] = key
                    st.rerun()


def render(state: dict[str, Any], user: dict[str, Any]) -> None:
    """Entry point chuẩn cho app.py (SUB-03 Parking & Charging UI - Figma Matched)."""
    st.markdown(_SUB03_FIGMA_CSS, unsafe_allow_html=True)

    uid = _user_id(user)
    hubs = _ordered_hubs(state)
    valid_hids = [_hub_id(h) for h in hubs]

    incoming_hid = st.session_state.pop("sub03_selected_hub", None)
    if incoming_hid and incoming_hid in valid_hids:
        st.session_state["sub03_hub_id"] = incoming_hid
    elif "sub03_hub_id" not in st.session_state or st.session_state["sub03_hub_id"] not in valid_hids:
        st.session_state["sub03_hub_id"] = valid_hids[0] if valid_hids else "HUB-03"

    if "sub03_screen" not in st.session_state:
        st.session_state["sub03_screen"] = "hub_select"

    screen = st.session_state["sub03_screen"]
    selected_hid = str(st.session_state["sub03_hub_id"])
    selected_hub_full = _hub_full_by_id(state, selected_hid)
    selected_hub_short = _hub_short_by_id(state, selected_hid)

    # =========================================================================
    # MÀN HÌNH 21 & 22 (FIGMA): ĐẶT CHỖ ĐỖ THÀNH CÔNG / ĐĂNG KÝ LỊCH SẠC THÀNH CÔNG
    # =========================================================================
    if screen in ("parking_success", "charging_success"):
        _render_subscreen_header("", back_target="hub_select")

        receipt = st.session_state.get("sub03_last_receipt") or {}
        is_parking = screen == "parking_success"

        title_text = "Đặt chỗ đỗ thành công" if is_parking else "Đăng ký lịch sạc thành công"
        top_label = "VỊ TRÍ Ô ĐỖ" if is_parking else "CỔNG SẠC ĐĂNG KÝ"
        big_code = str(receipt.get("code") or ("P-03" if is_parking else "TRỤ #02"))
        hub_label = str(receipt.get("hub_short") or selected_hub_short)
        time_window = str(
            receipt.get("time_window")
            or ("12:00 - 18:00 (Hôm nay)" if is_parking else "13:30 - 15:00 (Hôm nay)")
        )
        row1_label = "Trạm Hub" if is_parking else "Trạm sạc"
        row3_label = "Tổng tiền" if is_parking else "Đơn giá điện"
        row3_value = str(receipt.get("price_text") or ("2.000 VNĐ" if is_parking else "1.000 VNĐ/kWh"))

        check_svg = (
            '<svg width="30" height="30" viewBox="0 0 24 24" fill="none" stroke="#111827" '
            'stroke-width="2.8" stroke-linecap="round" stroke-linejoin="round">'
            '<polyline points="20 6 9 17 4 12"/></svg>'
        )

        st.markdown(
            f'<div style="text-align:center; padding:18px 6px 22px 6px;">'
            f'<div style="width:66px; height:66px; border-radius:50%; background:#9CE82B; margin:0 auto 18px auto; '
            f'display:flex; align-items:center; justify-content:center; box-shadow:0 6px 18px rgba(156,232,43,0.34);">'
            f'{check_svg}'
            f'</div>'
            f'<div style="font-size:24px; font-weight:900; color:#111827; letter-spacing:-0.01em;">{title_text}</div>'
            f'</div>',
            unsafe_allow_html=True,
        )

        receipt_html = (
            f'<div style="background:#FFFFFF; border:1px solid #E5E7EB; border-radius:20px; padding:24px 22px 22px 22px; '
            f'box-shadow:0 2px 12px rgba(15,23,42,0.03);">'
            f'<div style="font-size:12px; font-weight:800; color:#9CA3AF; letter-spacing:0.5px;">{top_label}</div>'
            f'<div style="text-align:center; font-size:36px; font-weight:900; color:#111827; margin:18px 0 22px 0; letter-spacing:0.5px;">{big_code}</div>'
            f'<div style="border-top:1px solid #F1F5F9; padding-top:18px; display:flex; flex-direction:column; gap:16px;">'
            f'<div style="display:flex; justify-content:space-between; align-items:center; font-size:15px;">'
            f'<span style="color:#9CA3AF; font-weight:600;">{row1_label}</span>'
            f'<b style="color:#111827; font-weight:800;">{hub_label}</b>'
            f'</div>'
            f'<div style="display:flex; justify-content:space-between; align-items:center; font-size:15px;">'
            f'<span style="color:#9CA3AF; font-weight:600;">Khung giờ</span>'
            f'<b style="color:#111827; font-weight:800;">{time_window}</b>'
            f'</div>'
            f'</div>'
            f'<div style="border-top:1px solid #F1F5F9; margin-top:18px; padding-top:16px; '
            f'display:flex; justify-content:space-between; align-items:center; font-size:15.5px;">'
            f'<span style="color:#9CA3AF; font-weight:600;">{row3_label}</span>'
            f'<b style="color:#111827; font-weight:900; font-size:16.5px;">{row3_value}</b>'
            f'</div>'
            f'</div>'
        )
        st.markdown(receipt_html, unsafe_allow_html=True)

        with st.container(key="sub03_bottom_dock"):
            if st.button("Về trang chủ", key="sub03_success_go_home", type="primary", use_container_width=True):
                st.session_state.pop("sub03_last_receipt", None)
                st.session_state["sub03_screen"] = "hub_select"
                st.rerun()
        return

    # =========================================================================
    # MÀN HÌNH 19 (FIGMA): ĐẶT CHỖ ĐỖ XE
    # =========================================================================
    if screen == "parking_book":
        _render_subscreen_header("Đặt chỗ đỗ xe", back_target="hub_select")

        slots = _hub_parking_slots(state, selected_hid)
        free_cnt = _count_free_parking(state, selected_hid)

        avail_codes = [s["code"] for s in slots if s["available"]]
        if (
            st.session_state.get("sub03_pslot_hub") != selected_hid
            or "sub03_selected_pslot" not in st.session_state
            or st.session_state["sub03_selected_pslot"] not in avail_codes
        ):
            st.session_state["sub03_pslot_hub"] = selected_hid
            st.session_state["sub03_selected_pslot"] = (
                "P-03" if "P-03" in avail_codes else (avail_codes[0] if avail_codes else "P-01")
            )

        if "sub03_selected_pshift" not in st.session_state:
            st.session_state["sub03_selected_pshift"] = "AFTERNOON"

        banner_html = (
            f'<div style="background:#F8FAFC; border:1px solid #F1F5F9; border-radius:18px; padding:15px 16px; '
            f'display:flex; justify-content:space-between; align-items:center; margin:2px 0 4px 0;">'
            f'<div>'
            f'<div style="font-size:11px; font-weight:800; color:#9CA3AF; letter-spacing:0.3px;">BÃI ĐỖ XE ĐÃ CHỌN</div>'
            f'<div style="font-size:16px; font-weight:800; color:#111827; margin-top:4px;">{selected_hub_full}</div>'
            f'</div>'
            f'<span style="background:#DCFCE7; color:#15803D; font-size:12px; font-weight:800; padding:6px 12px; border-radius:999px; white-space:nowrap;">Còn {free_cnt} chỗ trống</span>'
            f'</div>'
        )
        st.markdown(banner_html, unsafe_allow_html=True)

        st.markdown(
            '<div style="display:flex; justify-content:space-between; align-items:center; margin:6px 0 2px 0;">'
            '<span style="font-size:13.5px; font-weight:800; color:#111827;">SƠ ĐỒ Ô ĐỖ XE</span>'
            '<span style="font-size:12px; color:#6B7280; font-weight:700;">'
            '<span style="color:#84CC16;">●</span> Đang chọn &nbsp;'
            '<span style="color:#9CA3AF;">●</span> Trống &nbsp;'
            '<span style="color:#E11D48;">●</span> Đã kín'
            '</span>'
            '</div>',
            unsafe_allow_html=True,
        )

        for row_idx in range(0, len(slots), 3):
            cols = st.columns(3, gap="small")
            for col, slot in zip(cols, slots[row_idx : row_idx + 3]):
                code = slot["code"]
                is_avail = slot["available"]
                is_sel = is_avail and (st.session_state["sub03_selected_pslot"] == code)

                if is_sel:
                    bg = "#F7FEE7"
                    border = "1.5px solid #84CC16"
                    title_c = "#111827"
                    sub_c = "#4D7C0F"
                    sub_t = "Đang chọn"
                    badge = (
                        '<span style="position:absolute; top:-7px; right:-7px; width:20px; height:20px; border-radius:50%; '
                        'background:#84CC16; color:#FFFFFF; font-size:11px; font-weight:900; display:flex; align-items:center; justify-content:center;">✓</span>'
                    )
                elif is_avail:
                    bg = "#FFFFFF"
                    border = "1px solid #E5E7EB"
                    title_c = "#111827"
                    sub_c = "#16A34A"
                    sub_t = "Trống"
                    badge = ""
                else:
                    bg = "#F3F4F6"
                    border = "1px solid #E5E7EB"
                    title_c = "#9CA3AF"
                    sub_c = "#9CA3AF"
                    sub_t = "Đã kín"
                    badge = ""

                with col:
                    st.markdown(
                        f'<div style="position:relative; height:72px; background:{bg}; border:{border}; border-radius:16px; '
                        f'display:flex; flex-direction:column; align-items:center; justify-content:center;">'
                        f'{badge}'
                        f'<div style="font-size:15.5px; font-weight:800; color:{title_c}; line-height:1.2;">{code}</div>'
                        f'<div style="font-size:12.5px; font-weight:700; color:{sub_c}; margin-top:4px;">{sub_t}</div>'
                        f'</div>',
                        unsafe_allow_html=True,
                    )
                    if is_avail and not is_sel:
                        if st.button(" ", key=f"sub03_pslot_{selected_hid}_{code}", use_container_width=True):
                            st.session_state["sub03_selected_pslot"] = code
                            st.rerun()

        st.markdown(
            '<div style="font-size:13.5px; font-weight:800; color:#111827; margin:8px 0 2px 0;">CHỌN KHUNG GIỜ GỬI XE HÔM NAY:</div>',
            unsafe_allow_html=True,
        )

        shift_cols = st.columns(3, gap="small")
        for col, sh in zip(shift_cols, PARKING_SHIFTS):
            is_sel = st.session_state["sub03_selected_pshift"] == sh["id"]
            bg = "#F7FEE7" if is_sel else "#FFFFFF"
            border = "1.5px solid #84CC16" if is_sel else "1px solid #E5E7EB"
            badge = (
                '<span style="position:absolute; top:-7px; right:-7px; width:20px; height:20px; border-radius:50%; '
                'background:#84CC16; color:#FFFFFF; font-size:11px; font-weight:900; display:flex; align-items:center; justify-content:center;">✓</span>'
                if is_sel
                else ""
            )
            with col:
                st.markdown(
                    f'<div style="position:relative; height:74px; background:{bg}; border:{border}; border-radius:16px; '
                    f'display:flex; flex-direction:column; align-items:center; justify-content:center;">'
                    f'{badge}'
                    f'<div style="font-size:15px; font-weight:800; color:#111827;">{sh["title"]}</div>'
                    f'<div style="font-size:12.5px; font-weight:600; color:#6B7280; margin-top:4px;">({sh["short_time"]})</div>'
                    f'</div>',
                    unsafe_allow_html=True,
                )
                if not is_sel:
                    if st.button(" ", key=f"sub03_pshift_{sh['id']}", use_container_width=True):
                        st.session_state["sub03_selected_pshift"] = sh["id"]
                        st.rerun()

        chosen_slot_code = st.session_state["sub03_selected_pslot"]
        chosen_slot_obj = next((s for s in slots if s["code"] == chosen_slot_code), slots[0])
        chosen_shift_obj = next(
            (sh for sh in PARKING_SHIFTS if sh["id"] == st.session_state["sub03_selected_pshift"]),
            PARKING_SHIFTS[1],
        )

        with st.container(key="sub03_bottom_dock"):
            st.markdown(
                f'<div style="display:flex; justify-content:space-between; align-items:flex-end; '
                f'border-top:1px solid #F1F5F9; padding:12px 2px 2px 2px;">'
                f'<div>'
                f'<div style="font-size:12.5px; color:#6B7280; font-weight:600;">Vị trí đỗ:</div>'
                f'<div style="font-size:15.5px; font-weight:800; color:#111827; margin-top:3px;">Ô {chosen_slot_code} ({chosen_shift_obj["title"]})</div>'
                f'</div>'
                f'<div style="text-align:right;">'
                f'<div style="font-size:12.5px; color:#6B7280; font-weight:600;">Tổng tiền:</div>'
                f'<div style="font-size:16px; font-weight:900; color:#111827; margin-top:3px;">2.000 VNĐ / buổi</div>'
                f'</div>'
                f'</div>',
                unsafe_allow_html=True,
            )
            if st.button(
                f"Xác nhận giữ chỗ đỗ {chosen_slot_code} →",
                key="sub03_confirm_parking_btn",
                type="primary",
                use_container_width=True,
                disabled=not avail_codes,
            ):
                ok, msg, receipt = _book_parking_safe(state, uid, selected_hid, chosen_slot_obj, chosen_shift_obj)
                if ok:
                    st.session_state["sub03_last_receipt"] = receipt
                    st.session_state["sub03_screen"] = "parking_success"
                    st.rerun()
                else:
                    st.error(msg)
        return

    # =========================================================================
    # MÀN HÌNH 20 (FIGMA): ĐĂNG KÝ LỊCH SẠC
    # =========================================================================
    if screen == "charging_book":
        _render_subscreen_header("Đăng ký lịch sạc", back_target="hub_select")

        chargers = _hub_charging_points(state, selected_hid)
        avail_chargers = [c["code"] for c in chargers if c["status"] == "AVAILABLE"]
        if (
            st.session_state.get("sub03_cpoint_hub") != selected_hid
            or "sub03_selected_cpoint" not in st.session_state
            or st.session_state["sub03_selected_cpoint"] not in avail_chargers
        ):
            st.session_state["sub03_cpoint_hub"] = selected_hid
            st.session_state["sub03_selected_cpoint"] = (
                "Trụ #02" if "Trụ #02" in avail_chargers else (avail_chargers[0] if avail_chargers else "Trụ #02")
            )

        if "sub03_selected_cslot" not in st.session_state:
            st.session_state["sub03_selected_cslot"] = "S2"

        c_info, c_btn = st.columns([2.55, 1.05], vertical_alignment="center")
        with c_info:
            st.markdown(
                f'<div>'
                f'<div style="font-size:11px; font-weight:800; color:#9CA3AF; letter-spacing:0.3px;">TRẠM SẠC ĐÃ CHỌN</div>'
                f'<div style="font-size:16px; font-weight:800; color:#111827; margin-top:4px;">{selected_hub_full}</div>'
                f'</div>',
                unsafe_allow_html=True,
            )
        with c_btn:
            if st.button("Đổi trạm", key="sub03_change_hub_btn", type="secondary", use_container_width=True):
                st.session_state["sub03_screen"] = "hub_select"
                st.rerun()

        st.markdown(
            '<div style="font-size:13.5px; font-weight:800; color:#111827; margin:8px 0 2px 0;">CHỌN TRỤ SẠC TẠI HUB:</div>',
            unsafe_allow_html=True,
        )

        cp_cols = st.columns(4, gap="small")
        for col, cp in zip(cp_cols, chargers):
            code = cp["code"]
            st_val = cp["status"]
            is_avail = st_val == "AVAILABLE"
            is_sel = is_avail and (st.session_state["sub03_selected_cpoint"] == code)

            if is_sel:
                bg = "#F7FEE7"
                border = "1.5px solid #84CC16"
                title_c = "#111827"
                sub_c = "#16A34A"
                sub_t = "Trống"
                badge = (
                    '<span style="position:absolute; top:-7px; right:-7px; width:20px; height:20px; border-radius:50%; '
                    'background:#84CC16; color:#FFFFFF; font-size:11px; font-weight:900; display:flex; align-items:center; justify-content:center;">✓</span>'
                )
            elif is_avail:
                bg = "#FFFFFF"
                border = "1px solid #E5E7EB"
                title_c = "#111827"
                sub_c = "#16A34A"
                sub_t = "Trống"
                badge = ""
            elif st_val == "MAINTENANCE":
                bg = "#F8FAFC"
                border = "1px solid #F1F5F9"
                title_c = "#9CA3AF"
                sub_c = "#F43F5E"
                sub_t = "Bảo trì"
                badge = ""
            else:
                bg = "#F3F4F6"
                border = "1px solid #E5E7EB"
                title_c = "#9CA3AF"
                sub_c = "#9CA3AF"
                sub_t = "Bận"
                badge = ""

            with col:
                st.markdown(
                    f'<div style="position:relative; height:70px; background:{bg}; border:{border}; border-radius:16px; '
                    f'display:flex; flex-direction:column; align-items:center; justify-content:center;">'
                    f'{badge}'
                    f'<div style="font-size:14px; font-weight:800; color:{title_c};">{code}</div>'
                    f'<div style="font-size:12px; font-weight:700; color:{sub_c}; margin-top:4px;">{sub_t}</div>'
                    f'</div>',
                    unsafe_allow_html=True,
                )
                if is_avail and not is_sel:
                    if st.button(" ", key=f"sub03_cpoint_{selected_hid}_{code}", use_container_width=True):
                        st.session_state["sub03_selected_cpoint"] = code
                        st.rerun()

        st.markdown(
            '<div style="font-size:13.5px; font-weight:800; color:#111827; margin:10px 0 2px 0;">CHỌN KHUNG GIỜ SẠC HÔM NAY:</div>',
            unsafe_allow_html=True,
        )

        for row_idx in range(0, len(CHARGING_SLOTS), 2):
            c1, c2 = st.columns(2, gap="small")
            for col, ts in zip((c1, c2), CHARGING_SLOTS[row_idx : row_idx + 2]):
                is_full = ts["full"]
                is_sel = (not is_full) and (st.session_state["sub03_selected_cslot"] == ts["id"])

                if is_sel:
                    bg = "#F7FEE7"
                    border = "1.5px solid #84CC16"
                    title_c = "#111827"
                    sub_c = "#16A34A"
                    sub_t = f"Còn {ts['avail']} trụ trống"
                    badge = (
                        '<span style="position:absolute; top:-7px; right:-7px; width:20px; height:20px; border-radius:50%; '
                        'background:#84CC16; color:#FFFFFF; font-size:11px; font-weight:900; display:flex; align-items:center; justify-content:center;">✓</span>'
                    )
                elif is_full:
                    bg = "#F8FAFC"
                    border = "1px solid #F1F5F9"
                    title_c = "#9CA3AF"
                    sub_c = "#F43F5E"
                    sub_t = "Đã kín chỗ"
                    badge = ""
                else:
                    bg = "#FFFFFF"
                    border = "1px solid #E5E7EB"
                    title_c = "#111827"
                    sub_c = "#16A34A"
                    sub_t = f"Còn {ts['avail']} trụ trống"
                    badge = ""

                with col:
                    st.markdown(
                        f'<div style="position:relative; height:74px; background:{bg}; border:{border}; border-radius:16px; '
                        f'padding:0 14px; display:flex; flex-direction:column; justify-content:center;">'
                        f'{badge}'
                        f'<div style="font-size:14.5px; font-weight:800; color:{title_c};">{ts["time"]}</div>'
                        f'<div style="font-size:12.5px; font-weight:700; color:{sub_c}; margin-top:4px;">{sub_t}</div>'
                        f'</div>',
                        unsafe_allow_html=True,
                    )
                    if not is_full and not is_sel:
                        if st.button(" ", key=f"sub03_cslot_{ts['id']}", use_container_width=True):
                            st.session_state["sub03_selected_cslot"] = ts["id"]
                            st.rerun()

        chosen_cp_code = st.session_state["sub03_selected_cpoint"]
        chosen_cp_obj = next((c for c in chargers if c["code"] == chosen_cp_code), chargers[0])
        chosen_ts_obj = next(
            (ts for ts in CHARGING_SLOTS if ts["id"] == st.session_state["sub03_selected_cslot"]),
            CHARGING_SLOTS[1],
        )

        with st.container(key="sub03_bottom_dock"):
            st.markdown(
                f'<div style="display:flex; justify-content:space-between; align-items:flex-end; '
                f'border-top:1px solid #F1F5F9; padding:12px 2px 2px 2px;">'
                f'<div>'
                f'<div style="font-size:12.5px; color:#6B7280; font-weight:600;">Vị trí sạc đã chọn:</div>'
                f'<div style="font-size:15px; font-weight:800; color:#111827; margin-top:3px;">{chosen_cp_code} ({chosen_ts_obj["time"]})</div>'
                f'</div>'
                f'<div style="text-align:right;">'
                f'<div style="font-size:12.5px; color:#6B7280; font-weight:600;">Đơn giá điện:</div>'
                f'<div style="font-size:16px; font-weight:900; color:#111827; margin-top:3px;">1.000đ / kWh</div>'
                f'</div>'
                f'</div>',
                unsafe_allow_html=True,
            )
            if st.button(
                f"Xác nhận đặt lịch sạc ({chosen_cp_code}) →",
                key="sub03_confirm_charging_btn",
                type="primary",
                use_container_width=True,
                disabled=not avail_chargers,
            ):
                ok, msg, receipt = _book_charging_safe(state, uid, selected_hid, chosen_cp_obj, chosen_ts_obj)
                if ok:
                    st.session_state["sub03_last_receipt"] = receipt
                    st.session_state["sub03_screen"] = "charging_success"
                    st.rerun()
                else:
                    st.error(msg)
        return

    # =========================================================================
    # MÀN HÌNH 18 (FIGMA): ĐỖ & SẠC XE (CHỌN TRẠM HUB & DỊCH VỤ)
    # =========================================================================
    if screen == "hub_select":
        st.markdown(
            '<div style="font-size:27px; font-weight:900; color:#111827; letter-spacing:-0.02em; margin:6px 0 12px 0;">Đỗ &amp; Sạc xe</div>',
            unsafe_allow_html=True,
        )

        st.markdown(
            '<div style="font-size:14px; font-weight:800; color:#111827; letter-spacing:0.2px; margin-bottom:4px;">1. CHỌN TRẠM HUB</div>',
            unsafe_allow_html=True,
        )

        display_hubs = hubs[:3] if len(hubs) >= 3 else hubs
        pill_cols = st.columns(len(display_hubs))
        for col, h in zip(pill_cols, display_hubs):
            hid = _hub_id(h)
            is_sel = hid == selected_hid
            with col:
                if st.button(
                    _hub_short_name(h),
                    key=f"sub03_hub_pill_{hid}",
                    type="primary" if is_sel else "secondary",
                ):
                    st.session_state["sub03_hub_id"] = hid
                    st.rerun()

        free_p = _count_free_parking(state, selected_hid)
        free_c = _count_free_chargers(state, selected_hid)

        hub_status_html = (
            f'<div style="background:#FFFFFF; border:1px solid #E5E7EB; border-radius:20px; padding:20px 18px; '
            f'margin:6px 0 14px 0; box-shadow:0 2px 10px rgba(15,23,42,0.03);">'
            f'<div style="font-size:17.5px; font-weight:800; color:#111827; margin-bottom:16px;">{selected_hub_full}</div>'
            f'<div style="display:grid; grid-template-columns:1fr 1fr; gap:12px;">'
            f'<div style="background:#F8FAFC; border-radius:14px; padding:16px 10px; text-align:center;">'
            f'<div style="font-size:12px; font-weight:800; color:#9CA3AF; letter-spacing:0.3px;">CHỖ ĐỖ XE</div>'
            f'<div style="font-size:16px; font-weight:800; color:#16A34A; margin-top:6px;">Còn {free_p} ô trống</div>'
            f'</div>'
            f'<div style="background:#F8FAFC; border-radius:14px; padding:16px 10px; text-align:center;">'
            f'<div style="font-size:12px; font-weight:800; color:#9CA3AF; letter-spacing:0.3px;">TRỤ SẠC ĐIỆN</div>'
            f'<div style="font-size:16px; font-weight:800; color:#16A34A; margin-top:6px;">Còn {free_c} trụ trống</div>'
            f'</div>'
            f'</div>'
            f'</div>'
        )
        st.markdown(hub_status_html, unsafe_allow_html=True)

        st.markdown(
            '<div style="font-size:14px; font-weight:800; color:#111827; letter-spacing:0.2px; margin:4px 0 6px 0;">2. CHỌN DỊCH VỤ BẠN CẦN SỬ DỤNG:</div>',
            unsafe_allow_html=True,
        )

        chevron_badge = (
            '<div style="width:32px; height:32px; border-radius:50%; background:#F3F4F6; '
            'display:flex; align-items:center; justify-content:center; flex-shrink:0;">'
            '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="#9CA3AF" '
            'stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round">'
            '<polyline points="9 18 15 12 9 6"/></svg>'
            '</div>'
        )

        st.markdown(
            f'<div style="box-sizing:border-box; height:112px; background:#FFFFFF; border:1px solid #E5E7EB; border-radius:20px; '
            f'padding:18px 20px; display:flex; flex-direction:column; justify-content:space-between; '
            f'box-shadow:0 2px 8px rgba(15,23,42,0.025);">'
            f'<div style="display:flex; justify-content:space-between; align-items:center;">'
            f'<span style="font-size:18px; font-weight:800; color:#111827;">Đặt chỗ đỗ xe</span>'
            f'{chevron_badge}'
            f'</div>'
            f'<div style="text-align:right; font-size:14.5px; font-weight:600; color:#6B7280;">'
            f'Giá: <b style="color:#111827; font-weight:800;">2.000đ/buổi</b>'
            f'</div>'
            f'</div>',
            unsafe_allow_html=True,
        )
        if st.button(" ", key="sub03_svc_card_parking", use_container_width=True):
            st.session_state["sub03_screen"] = "parking_book"
            st.rerun()

        st.markdown(
            f'<div style="box-sizing:border-box; height:112px; background:#FFFFFF; border:1px solid #E5E7EB; border-radius:20px; '
            f'padding:18px 20px; display:flex; flex-direction:column; justify-content:space-between; '
            f'box-shadow:0 2px 8px rgba(15,23,42,0.025);">'
            f'<div style="display:flex; justify-content:space-between; align-items:center;">'
            f'<span style="font-size:18px; font-weight:800; color:#111827;">Đăng ký lịch sạc</span>'
            f'{chevron_badge}'
            f'</div>'
            f'<div style="text-align:right; font-size:14.5px; font-weight:600; color:#6B7280;">'
            f'Đơn giá điện: <b style="color:#111827; font-weight:800;">1.000đ/kWh</b>'
            f'</div>'
            f'</div>',
            unsafe_allow_html=True,
        )
        if st.button(" ", key="sub03_svc_card_charging", use_container_width=True):
            st.session_state["sub03_screen"] = "charging_book"
            st.rerun()

        _render_bottom_nav("hub_select")
        return

    # =========================================================================
    # TAB "CỦA TÔI": ĐẶT CHỖ & CHUYẾN ĐI (ĐỒNG BỘ VỚI SUB-01 & SUB-02)
    # =========================================================================
    if screen == "mine":
        render_shared_mine(state, user, prefix="sub03")
        _render_bottom_nav("mine")
        return

    # =========================================================================
    # TAB "HỒ SƠ" (ĐỒNG BỘ GIAO DIỆN VỚI SUB-01 & SUB-02)
    # =========================================================================
    render_shared_profile(state, user, prefix="sub03")
    _render_bottom_nav("profile")