from collections.abc import Sequence
from datetime import timezone

import streamlit as st

from src.api.schemas import DetectionEvent
from src.app.event_table import newest_first, render_event_table


def render_detection(events: Sequence[DetectionEvent]) -> None:
    st.subheader("Trạng thái phát hiện")
    st.info("MOCK / DEMO · Hiển thị dữ liệu mẫu. Chưa tích hợp suy luận AI.")

    st.subheader("Kết quả dự đoán mẫu")
    if not events:
        st.info("Chưa có dự đoán mẫu để hiển thị.")
        return

    samples = {event.event_id: event for event in newest_first(events)}
    sample_names = {
        event_id: f"{event.predicted_label} · {event.timestamp.astimezone(timezone.utc):%Y-%m-%d %H:%M:%S} UTC"
        for event_id, event in samples.items()
    }
    sample_id = st.selectbox("Sự kiện mẫu", list(samples), format_func=sample_names.__getitem__)
    sample = samples[sample_id]
    label_column, model_column = st.columns(2)
    confidence = "Không có" if sample.confidence is None else f"{sample.confidence:.0%}"
    label_column.markdown(f"**Nhãn dự đoán mẫu** · {sample.predicted_label}")
    label_column.markdown(f"**Confidence mẫu** · {confidence}")
    model_column.markdown(f"**Mô hình mẫu** · {sample.model_name}")
    model_column.markdown(f"**Phiên bản mẫu** · {sample.model_version}")


def render_evaluation() -> None:
    st.subheader("Đánh giá mô hình AI")
    st.info("Chưa có kết quả đánh giá. Đang chờ báo cáo từ nhóm AI.")

    st.subheader("Chỉ số tổng hợp")
    st.caption("Chưa có số liệu.")
    matrix_column, class_column = st.columns(2)
    matrix_column.subheader("Ma trận nhầm lẫn")
    matrix_column.caption("Chưa có ma trận.")
    class_column.subheader("Kết quả theo lớp")
    class_column.caption("Chưa có báo cáo theo lớp.")


def render_attack_history(events: Sequence[DetectionEvent]) -> None:
    st.subheader("Lịch sử phát hiện (UTC)")
    st.info("MOCK / DEMO · Lịch sử lấy từ dữ liệu mẫu trong bộ nhớ.")
    if not events:
        st.info("Chưa có sự kiện mock để hiển thị.")
        return

    label_column, alert_column = st.columns(2)
    labels = label_column.multiselect("Nhãn dự đoán", sorted({event.predicted_label for event in events}))
    alert_options = {"Tất cả": None, "Có cảnh báo": True, "Không có cảnh báo": False}
    alert_filter = alert_options[alert_column.selectbox("Trạng thái cảnh báo", list(alert_options))]
    matching_events = [
        event
        for event in events
        if (not labels or event.predicted_label in labels)
        and (alert_filter is None or event.alert == alert_filter)
    ]
    st.caption(f"{len(matching_events)} / {len(events)} sự kiện mẫu")
    if not matching_events:
        st.info("Không có sự kiện mẫu khớp bộ lọc.")
        return

    render_event_table(newest_first(matching_events))
