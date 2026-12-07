
import streamlit as st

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
    ],
)

st.sidebar.divider()
st.sidebar.caption("Version 0.1.0")
st.sidebar.caption("Development mode - APP-02")

st.title(page)

st.info(
    "Hệ thống đang trong giai đoạn phát triển. "
    "Chưa tích hợp mô hình AI thật."
)

if page == "Tổng quan":
    render_mock_overview(load_mock_events())

elif page == "AI Detection":
    st.subheader("Phát hiện tấn công Wi-Fi")
    st.caption("Chức năng đang được phát triển.")

elif page == "Model Evaluation":
    st.subheader("Đánh giá mô hình AI")
    st.caption("Chưa có kết quả thực nghiệm.")

elif page == "Attack History":
    st.subheader("Lịch sử phát hiện")
    st.caption("Chưa kết nối cơ sở dữ liệu.")
