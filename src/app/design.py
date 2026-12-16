"""Presentation-only components shared by the seven Streamlit views."""
from collections import Counter
from datetime import timezone
from html import escape
from pathlib import Path

import streamlit as st


PAGES = ("Tổng quan", "AI Detection", "Model Evaluation", "Attack History",
         "Detection History", "Alert Management", "CSV Offline")


def brand():
    st.html(Path(__file__).with_name("dashboard.css"))
    with st.sidebar:
        st.html("""
        <div class="brand">WiFi-AI <span>Secure</span></div>
        <div class="section">ĐIỀU HƯỚNG</div>""")


def _navigate():
    if st.session_state.jump:
        st.session_state.dashboard_page = st.session_state.jump


def _alerts():
    st.session_state.dashboard_page = "Alert Management"


def _open_history(label):
    st.session_state.dashboard_page = "Detection History"
    st.session_state.history_label = label
    st.session_state.history_alert = "Tất cả"
    st.session_state.history_page = 0


def _quick_search():
    _open_history(st.session_state.quick_label)


def _view_all():
    st.session_state.quick_label = ""
    _open_history("")


def toolbar(page, source):
    with st.container(horizontal=True, vertical_alignment="center", key="toolbar"):
        with st.container(width="stretch"):
            if page == PAGES[0] and source == "Dữ liệu đã lưu":
                st.text_input("Tìm sự kiện đã lưu", key="quick_label", icon=":material/search:",
                              placeholder="Tìm theo nhãn chính xác · Enter", on_change=_quick_search,
                              label_visibility="collapsed")
            else:
                search = st.popover("Tìm trang", icon=":material/search:", on_change="rerun")
                if search.open:
                    search.selectbox("Đi đến trang", PAGES, index=None, key="jump",
                                     on_change=_navigate, placeholder="Nhập tên trang…")
        st.badge(source, color="orange" if source == "MOCK / DEMO" else "blue",
                 icon=":material/storage:")
        alerts = st.popover("", icon=":material/notifications:", help="Cảnh báo đã lưu",
                            on_change="rerun")
        if alerts.open:
            alerts.write("Xem các sự kiện có cờ cảnh báo trong lịch sử đã lưu.")
            alerts.button("Mở Alert Management", on_click=_alerts)
        with st.popover("", icon=":material/help:", help="Thông tin hệ thống"):
            st.write("Không thu Wi-Fi trực tiếp. Dữ liệu đã lưu có thể chứa sự kiện tổng hợp.")
            st.write("Non-alert Events: không có cờ cảnh báo, chưa xác nhận an toàn.")
    with st.container(horizontal=True, vertical_alignment="center", key="heading"):
        with st.container(width="stretch"):
            st.title(page)
        if page == PAGES[0]:
            st.button("", icon=":material/refresh:", help="Tải lại dữ liệu")


def system_panel():
    with st.sidebar:
        st.html("""
        <div class="status"><div class="section">SYSTEM STATUS</div>
        <p>Live capture <b>Đã tắt</b></p>
        <p>AI chính thức <b>Đã tắt</b></p>
        <p>Chế độ AI <b class="experimental">Experimental</b></p>
        <p>Model đang nạp <b>Chưa rõ</b></p></div>""")
        st.caption("WiFi-AI Secure  ·  v0.1.0")


def alert_breakdown(events):
    counts = Counter(e.predicted_label for e in events if e.alert)
    if not counts:
        st.info("Không có cảnh báo trong các sự kiện gần đây.")
        return
    total = sum(counts.values())
    colors = ("#22d3ee", "#168bff", "#a78bfa", "#f59e0b", "#f87171",
              "#34d399", "#f472b6", "#93c5fd", "#bef264", "#fcd34d")
    slices, legend = [], []
    start = 0
    for i, (name, count) in enumerate(counts.most_common()):
        color = colors[i % len(colors)]
        end = start + count * 100 / total
        slices.append(f"{color} {start}% {end}%")
        legend.append(f'<div class="legend"><i style="background:{color}"></i>'
                      f'{escape(name)}<b>{count}</b></div>')
        start = end
    st.html(f'<div class="donut"><div class="ring" style="background:conic-gradient({", ".join(slices)})">'
            f'<strong>{total}<small>Cảnh báo</small></strong></div><div>' + "".join(legend) + "</div></div>")


def recent_snapshot(events):
    """Compact view of five records. Keep the complete dataframe accessible below."""
    rows = []
    for event in events[:5]:
        time = event.timestamp.astimezone(timezone.utc).strftime("%d/%m %H:%M:%S")
        verdict = "Cảnh báo" if event.alert else "Không cảnh báo"
        tone = "danger" if event.alert else "neutral"
        confidence = "—" if event.confidence is None else f"{event.confidence:.1%}"
        rows.append(f'<tr><td>{time}</td><td>{escape(event.predicted_label)}</td>'
                    f'<td><span class="{tone}">{verdict}</span></td><td>{confidence}</td></tr>')
    left, right = st.columns([1.65, 1])
    with left.container(key="recent"):
        with st.container(horizontal=True, vertical_alignment="center"):
            with st.container(width="stretch"):
                st.markdown(":material/format_list_bulleted: **Sự kiện gần đây**")
            st.button("Xem tất cả →", type="tertiary", on_click=_view_all)
        st.html('<div class="preview"><table><thead><tr><th>Thời gian UTC</th>'
                '<th>Nhãn dự đoán</th><th>Kết quả</th><th>Độ tin cậy</th></tr></thead>'
                '<tbody>' + "".join(rows) + '</tbody></table></div>')
    latest = events[0]
    with right.container(key="model"):
        st.markdown(":material/layers: **Trạng thái hệ thống & mô hình**")
        st.html(f"""
        <div class="details">
        <p>Nguồn gần nhất <b>{escape(latest.source)}</b></p>
        <p>Mô hình ghi nhận <b>{escape(latest.model_name)}</b></p>
        <p>Phiên bản <b>{escape(latest.model_version)}</b></p>
        <p>API sự kiện <b class="clear">Đã phản hồi</b></p></div>""")
        st.caption("Theo sự kiện mới nhất. Không xác nhận model đang chạy.")
