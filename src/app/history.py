"""Read persisted detection history through the Application API."""

import json
import os
from datetime import timezone

import httpx
import streamlit as st
from pydantic import TypeAdapter

from src.api.schemas import DetectionEvent
from src.app.event_table import newest_first, render_event_table


PAGE_SIZES = (10, 25, 50)
EVENT_LIST = TypeAdapter(list[DetectionEvent])
ALERT_OPTIONS = {"Tất cả": None, "Có cảnh báo": True, "Không có cảnh báo": False}


def fetch_history_page(
    limit: int, offset: int, predicted_label: str | None, alert: bool | None
) -> list[DetectionEvent]:
    base_url = os.environ.get("WIFI_AI_API_BASE_URL", "http://127.0.0.1:8000")
    params = {"limit": limit, "offset": offset}
    if predicted_label is not None:
        params["predicted_label"] = predicted_label
    if alert is not None:
        params["alert"] = alert

    response = httpx.get(f"{base_url.rstrip('/')}/events", params=params, timeout=5.0)
    response.raise_for_status()
    payload = response.json()
    json.dumps(payload, allow_nan=False)
    events = EVENT_LIST.validate_python(payload)
    if len(events) > limit or len({event.event_id for event in events}) != len(events):
        raise ValueError("Invalid event page")
    for event in events:
        event.timestamp = event.timestamp.astimezone(timezone.utc)
        if (predicted_label is not None and event.predicted_label != predicted_label) or (
            alert is not None and event.alert != alert
        ):
            raise ValueError("Event does not match the requested filters")
    if events != newest_first(events):
        raise ValueError("Invalid event order")
    return events


def render_history() -> None:
    st.info(
        "Dữ liệu đã lưu qua API · Có thể bao gồm sự kiện MOCK / DEMO hoặc tổng hợp. "
        "Xem trường source để biết nguồn được khai báo."
    )
    label_column, alert_column, size_column = st.columns(3)
    label = label_column.text_input("Nhãn dự đoán (khớp chính xác)")
    label = label if label.strip() else None
    alert = ALERT_OPTIONS[alert_column.selectbox("Trạng thái cảnh báo", list(ALERT_OPTIONS))]
    page_size = size_column.selectbox("Sự kiện mỗi trang", PAGE_SIZES)

    filters = (label, alert, page_size)
    if st.session_state.get("history_filters") != filters:
        st.session_state.history_filters = filters
        st.session_state.history_page = 0
    page = st.session_state.history_page

    try:
        # One extra row identifies a following page without a separate count.
        events = fetch_history_page(page_size + 1, page * page_size, label, alert)
    except httpx.TimeoutException:
        st.error("API lịch sử phản hồi quá thời gian chờ.")
        return
    except httpx.HTTPStatusError as error:
        st.error(f"API lịch sử trả lỗi HTTP {error.response.status_code}.")
        return
    except (httpx.RequestError, httpx.InvalidURL):
        st.error("Không kết nối được API lịch sử. Kiểm tra địa chỉ API và thử lại.")
        return
    except (ValueError, OverflowError, RecursionError):
        st.error("API lịch sử trả dữ liệu không hợp lệ.")
        return

    previous, position, following = st.columns(3)
    previous.button("Trang trước", disabled=page == 0, on_click=_change_page, args=(-1,))
    position.caption(f"Trang {page + 1}")
    following.button(
        "Trang sau", disabled=len(events) <= page_size, on_click=_change_page, args=(1,)
    )
    if not events:
        if page:
            st.info("Trang này không còn sự kiện. Hãy quay lại trang trước.")
        elif label or alert is not None:
            st.info("Không có sự kiện đã lưu khớp bộ lọc.")
        else:
            st.info("Chưa có sự kiện nào trong cơ sở dữ liệu.")
        return

    visible = {event.event_id: event for event in events[:page_size]}
    render_event_table(list(visible.values()))
    selected = st.selectbox(
        "Chi tiết sự kiện", list(visible), index=None, key=f"history_detail_{filters!r}_{page}"
    )
    if selected is not None:
        st.json(visible[selected].model_dump(mode="json"))


def _change_page(delta: int) -> None:
    st.session_state.history_page += delta
