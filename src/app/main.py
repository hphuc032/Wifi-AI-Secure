
import streamlit as st

from src.app.alerts import render_alerts
from src.app.csv_replay_view import render_csv_replay
from src.app.dashboard_metrics import render_persisted_metrics
from src.app.design import PAGES, brand, system_panel, toolbar
from src.app.dashboard_views import render_attack_history, render_detection, render_evaluation
from src.app.history import render_history, render_recent_events
from src.app.mock_dashboard import render_mock_overview
from src.app.mock_events import load_mock_events

st.set_page_config(
    page_title="Wifi-AI Secure",
    page_icon="🛡️",
    layout="wide",
)

brand()

page = st.sidebar.radio(
    "Điều hướng",
    PAGES,
    key="dashboard_page",
    label_visibility="collapsed",
)

st.sidebar.divider()
mode = {"Model Evaluation": "Chờ báo cáo", "CSV Offline": "Offline"}.get(page, "Dữ liệu đã lưu")
if page in ("Tổng quan", "AI Detection", "Attack History"):
    sources = ("Dữ liệu đã lưu", "MOCK / DEMO")
    mode = st.sidebar.radio(
        "Nguồn hiển thị",
        sources,
        index=sources.index(st.session_state.get("dashboard_source", sources[0])),
        key="dashboard_source_widget",
    )
    st.session_state["dashboard_source"] = mode
system_panel()
toolbar(page, mode)

if page == "Tổng quan":
    if mode == "MOCK / DEMO":
        render_mock_overview(load_mock_events())
    else:
        recent_alerts = render_persisted_metrics()
        render_recent_events(recent_alerts)

elif page == "AI Detection":
    if mode == "MOCK / DEMO":
        render_detection(load_mock_events())
    else:
        render_history(view_key="detection", heading="Kết quả dự đoán đã lưu")

elif page == "Model Evaluation":
    with st.container(key="evaluation"):
        render_evaluation()

elif page == "Attack History":
    if mode == "MOCK / DEMO":
        render_attack_history(load_mock_events())
    else:
        render_history(view_key="attack_history", heading="Lịch sử phát hiện (UTC)")

elif page == "Detection History":
    render_history()

elif page == "Alert Management":
    render_alerts()

elif page == "CSV Offline":
    with st.container(key="upload"):
        render_csv_replay()
