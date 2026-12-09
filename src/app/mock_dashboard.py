from collections import Counter
from collections.abc import Sequence
from datetime import timezone

import streamlit as st

from src.api.schemas import DetectionEvent


def render_mock_overview(events: Sequence[DetectionEvent]) -> None:
    st.subheader("Tổng quan hệ thống")
    st.info("MOCK / DEMO · Dữ liệu tổng hợp dùng để minh họa giao diện. Kết quả AWID3 chưa được tích hợp.")

    events_column, alerts_column = st.columns(2)
    events_column.metric("Tổng số sự kiện", len(events))
    alerts_column.metric("Cảnh báo", sum(event.alert for event in events))

    if not events:
        st.info("Chưa có sự kiện mock để hiển thị.")
        return

    label_counts = Counter(event.predicted_label for event in events)
    st.subheader("Phân bố nhãn dự đoán")
    st.bar_chart(
        [{"Nhãn dự đoán": label, "Sự kiện": count} for label, count in sorted(label_counts.items())],
        x="Nhãn dự đoán",
        y="Sự kiện",
    )

    timeline_counts = Counter(event.timestamp.astimezone(timezone.utc) for event in events)
    st.subheader("Dòng thời gian sự kiện (UTC)")
    st.vega_lite_chart(
        [
            {"timestamp": timestamp.isoformat(), "count": count}
            for timestamp, count in sorted(timeline_counts.items())
        ],
        {
            "mark": {"type": "line", "point": True, "tooltip": True},
            "encoding": {
                "x": {
                    "field": "timestamp",
                    "type": "temporal",
                    "title": "Thời gian (UTC)",
                    "scale": {"type": "utc"},
                },
                "y": {"field": "count", "type": "quantitative", "title": "Sự kiện"},
            },
        },
    )

    st.subheader("Sự kiện gần đây")
    recent_events = sorted(events, key=lambda event: (event.timestamp, event.event_id), reverse=True)[:10]
    st.dataframe([event.model_dump(mode="json", exclude={"details"}) for event in recent_events], hide_index=True)
