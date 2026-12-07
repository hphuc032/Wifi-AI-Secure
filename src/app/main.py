
import streamlit as st

from src.app.alerts import render_alerts
from src.app.dashboard_views import render_attack_history, render_detection, render_evaluation
from src.app.history import render_history
from src.app.mock_dashboard import render_mock_overview
from src.app.mock_events import load_mock_events

st.set_page_config(
    page_title="Wifi-AI Secure",
    page_icon="🛡️",
    layout="wide",
)

st.sidebar.title("🛡️ Wifi-AI Secure")

page = st.sidebar.radio(
    "Điều hướng",
    [
        "Tổng quan",
        "AI Detection",
        "Model Evaluation",
        "Attack History",
        "Detection History",
        "Alert Management",
    ],
)

st.sidebar.divider()
st.sidebar.caption("Version 0.1.0")
if page == "Detection History":
    st.sidebar.caption("APP-05 · Dữ liệu đã lưu")
elif page == "Alert Management":
    st.sidebar.caption("APP-06 · Cảnh báo đã lưu")
else:
    st.sidebar.caption("APP-03 · MOCK / DEMO")

st.title(page)

if page == "Tổng quan":
    render_mock_overview(load_mock_events())

elif page == "AI Detection":
    render_detection(load_mock_events())

elif page == "Model Evaluation":
    render_evaluation()

elif page == "Attack History":
    render_attack_history(load_mock_events())

elif page == "Detection History":
    render_history()

elif page == "Alert Management":
    render_alerts()
