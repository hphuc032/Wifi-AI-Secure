"""Read and display persisted event aggregates on the Overview page."""

import httpx
import plotly.graph_objects as go
import streamlit as st

from src.api.event_summary import EventSummary
from src.app.api_config import API_TIMEOUT_SECONDS, api_url


def fetch_event_summary() -> EventSummary:
    response = httpx.get(api_url("/dashboard/event-summary"), timeout=API_TIMEOUT_SECONDS)
    response.raise_for_status()
    return EventSummary.model_validate_json(response.content)


def render_persisted_metrics() -> None:
    st.subheader("Thống kê sự kiện đã lưu")
    st.caption(
        "Statistics represent persisted events, including sources indicated in the source "
        "distribution. They are not official real-world attack statistics."
    )
    try:
        with st.spinner("Đang tải thống kê…"):
            summary = fetch_event_summary()
    except httpx.TimeoutException:
        st.error("API thống kê phản hồi quá thời gian chờ.")
        return
    except httpx.HTTPStatusError as error:
        st.error(f"API thống kê trả lỗi HTTP {error.response.status_code}.")
        return
    except (httpx.RequestError, httpx.InvalidURL):
        st.error("Không kết nối được API thống kê. Kiểm tra địa chỉ API và thử lại.")
        return
    except (ValueError, OverflowError, RecursionError):
        st.error("API thống kê trả dữ liệu không hợp lệ.")
        return

    if any(item.category in {"AWID3_CSV_DERIVED_binary", "AWID3_CSV_DERIVED_multiclass"}
           for item in summary.source_distribution):
        st.info("AWID3 Validation Reference · EXPERIMENTAL · Raw và Prepared có thể lặp lại "
                "cùng mẫu. Đây là số sự kiện phát lại, không phải Test độc lập hay giám sát trực tiếp.")
    events, alerts, non_alerts, rate = st.columns(4)
    events.metric("Total Events", summary.total_events)
    alerts.metric("Total Alerts", summary.total_alerts)
    non_alerts.metric("Non-alert Events", summary.non_alert_events)
    rate.metric("Alert Rate", "—" if summary.alert_rate is None else f"{summary.alert_rate:.1%}")

    if summary.total_events == 0:
        st.info("Chưa có sự kiện đã lưu để thống kê.")
        return

    if summary.label_distribution:
        label_chart = go.Figure(go.Bar(
            x=[entry.category for entry in summary.label_distribution],
            y=[entry.count for entry in summary.label_distribution],
        ))
        label_chart.update_layout(title="Phân bố nhãn dự đoán", xaxis_title="Nhãn", yaxis_title="Sự kiện")
        st.plotly_chart(label_chart)

    if summary.source_distribution:
        source_chart = go.Figure(go.Bar(
            x=[entry.category for entry in summary.source_distribution],
            y=[entry.count for entry in summary.source_distribution],
        ))
        source_chart.update_layout(title="Phân bố nguồn", xaxis_title="Nguồn đã lưu", yaxis_title="Sự kiện")
        st.plotly_chart(source_chart)
        st.caption(
            "synthetic_mock là nguồn MOCK / DEMO. Nguồn experimental hoặc chưa xác định "
            "giữ nguyên tên đã lưu. Tên nguồn không xác minh chế độ suy luận."
        )

    if summary.timeline:
        days = [bucket.date.isoformat() for bucket in summary.timeline]
        timeline = go.Figure()
        timeline.add_scatter(
            x=days, y=[bucket.total_events for bucket in summary.timeline],
            name="Total Events", mode="lines+markers",
        )
        timeline.add_scatter(
            x=days, y=[bucket.total_alerts for bucket in summary.timeline],
            name="Total Alerts", mode="lines+markers",
        )
        timeline.update_layout(title="Diễn biến sự kiện theo ngày UTC", xaxis_title="Ngày (UTC)", yaxis_title="Số lượng")
        timeline.update_xaxes(type="date", tickformat="%Y-%m-%d")
        st.plotly_chart(timeline)
