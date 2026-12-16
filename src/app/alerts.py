"""Display persisted detection events flagged as alerts."""

import logging

import httpx
import streamlit as st

from src.app.event_table import render_event_table
from src.app.history import PAGE_SIZES, fetch_history_page


logger = logging.getLogger(__name__)


def render_alerts() -> None:
    st.caption("`alert=true` là cờ cảnh báo của sự kiện. Trạng thái xử lý chưa được theo dõi.")
    page_size = st.selectbox("Cảnh báo mỗi trang", PAGE_SIZES, width=260)
    if st.session_state.get("alerts_page_size") != page_size:
        st.session_state.alerts_page_size = page_size
        st.session_state.alerts_page = 0
    page = st.session_state.alerts_page

    try:
        # The extra row indicates whether the filtered list has a next page.
        with st.spinner("Đang tải cảnh báo đã lưu…"):
            events = fetch_history_page(page_size + 1, page * page_size, None, True)
    except httpx.TimeoutException:
        _report_error("API cảnh báo phản hồi quá thời gian chờ.")
        return
    except httpx.HTTPStatusError as error:
        _report_error(f"API cảnh báo trả lỗi HTTP {error.response.status_code}.")
        return
    except (httpx.RequestError, httpx.InvalidURL):
        _report_error("Không kết nối được API cảnh báo. Kiểm tra địa chỉ API và thử lại.")
        return
    except (ValueError, OverflowError, RecursionError):
        _report_error("API cảnh báo trả dữ liệu không hợp lệ.")
        return

    previous, position, following = st.columns(3)
    previous.button("Trang trước", disabled=page == 0, on_click=_change_page, args=(-1,))
    position.caption(f"Trang {page + 1}")
    following.button(
        "Trang sau", disabled=len(events) <= page_size, on_click=_change_page, args=(1,)
    )
    if not events:
        if page:
            st.info("Trang này không còn cảnh báo. Hãy quay lại trang trước.")
        else:
            st.info("Không có sự kiện đã lưu được đánh dấu cảnh báo.")
        return

    visible = {event.event_id: event for event in events[:page_size]}
    render_event_table(list(visible.values()), persisted=True)
    selected = st.selectbox(
        "Chi tiết cảnh báo", list(visible), index=None, key=f"alerts_detail_{page_size}_{page}"
    )
    if selected is not None:
        st.json(visible[selected].model_dump(mode="json"))


def _change_page(delta: int) -> None:
    st.session_state.alerts_page += delta


def _report_error(message: str) -> None:
    logger.warning("%s", message)
    st.error(message)
