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


def _chart(fig, panel):
    fig.update_layout(
        height=192, margin=dict(l=8, r=12, b=8, t=12),
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        font=dict(color="#94A3B8", size=12), hovermode="x unified",
        legend=dict(orientation="h", y=1.16, font=dict(color="#F8FAFC")),
        colorway=["#168BFF", "#22D3EE"], bargap=0.48,
    )
    fig.update_yaxes(rangemode="tozero", gridcolor="#293B52", zeroline=False)
    fig.update_xaxes(showgrid=False, automargin=True)
    with panel:
        st.plotly_chart(fig, theme=None, config={"displayModeBar": False})


def render_persisted_metrics():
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
    if any(item.category == "synthetic_mock" for item in summary.source_distribution):
        st.badge("Có dữ liệu MOCK / DEMO", color="orange")
    with st.container(key="kpis"):
        events, alerts, non_alerts, rate = st.columns(4)
        events.metric("Total Events", summary.total_events)
        alerts.metric("Total Alerts", summary.total_alerts)
        non_alerts.metric("Non-alert Events", summary.non_alert_events,
                          help="Không có cờ cảnh báo, chưa xác nhận an toàn.")
        rate.metric("Alert Rate", "—" if summary.alert_rate is None else f"{summary.alert_rate:.1%}")

    st.caption(
        "Statistics represent persisted events, including sources indicated in the source "
        "distribution. They are not official real-world attack statistics."
    )

    if summary.total_events == 0:
        st.info("Chưa có sự kiện đã lưu để thống kê.")
        return

    left, right = st.columns([1.65, 1])
    trend = left.container(key="trend")
    trend.markdown(":material/show_chart: **Xu hướng sự kiện**　·　UTC")
    breakdown = right.container(key="breakdown")
    recent, labels, sources = breakdown.tabs(["Cảnh báo", "Nhãn", "Nguồn"])
    recent.caption("Phân bố theo loại · tối đa 10 sự kiện mới nhất")
    if summary.label_distribution:
        label_chart = go.Figure(go.Bar(
            x=[entry.category for entry in summary.label_distribution],
            y=[entry.count for entry in summary.label_distribution],
        ))
        _chart(label_chart, labels)
    else:
        labels.caption("Chưa có phân bố nhãn.")

    if summary.source_distribution:
        source_chart = go.Figure(go.Bar(
            x=[entry.category for entry in summary.source_distribution],
            y=[entry.count for entry in summary.source_distribution],
        ))
        _chart(source_chart, sources)
        sources.caption(
            "synthetic_mock là nguồn MOCK / DEMO. Nguồn experimental hoặc chưa xác định "
            "giữ nguyên tên đã lưu. Tên nguồn không xác minh chế độ suy luận."
        )

    else:
        sources.caption("Chưa có phân bố nguồn.")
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
        timeline.update_traces(line_width=3, marker_size=8)
        timeline.data[0].update(fill="tozeroy", fillcolor="rgba(34,211,238,.14)", line_color="#22D3EE")
        timeline.data[1].update(line_dash="dash", line_color="#168BFF")
        timeline.update_xaxes(type="date", tickformat="%Y-%m-%d")
        if len(days) == 1:
            timeline.update_xaxes(tickvals=days)
        _chart(timeline, trend)
    else:
        trend.caption("Chưa có dữ liệu theo ngày.")
    return recent
