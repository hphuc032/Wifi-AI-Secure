from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from src.app import mock_events


APP_PATH = Path(__file__).resolve().parents[2] / "src" / "app" / "main.py"


def open_page(page: str) -> AppTest:
    app = AppTest.from_file(str(APP_PATH), default_timeout=10)
    app.session_state["dashboard_source"] = "MOCK / DEMO"
    app.session_state["dashboard_page"] = page
    app.run()
    assert not app.exception
    assert app.title[0].value == page
    return app


def test_detection_shows_mock_status_and_sample_prediction():
    app = open_page("AI Detection")
    assert any("MOCK / DEMO" in notice.value for notice in app.info)
    assert [heading.value for heading in app.subheader] == [
        "Trạng thái phát hiện",
        "Kết quả dự đoán mẫu",
    ]
    assert {item.value for item in app.markdown} >= {
        "**Nhãn dự đoán mẫu** · MOCK_BASELINE",
        "**Confidence mẫu** · 96%",
        "**Mô hình mẫu** · mock_detection_fixture",
        "**Phiên bản mẫu** · mock-v1",
    }

    sample = next(event for event in mock_events.load_mock_events() if event.confidence is None)
    app.selectbox[0].select(sample.event_id).run()
    assert not app.exception
    assert "**Confidence mẫu** · Không có" in [item.value for item in app.markdown]


def test_evaluation_has_sections_without_results():
    app = open_page("Model Evaluation")
    assert any("Chưa có kết quả đánh giá" in notice.value for notice in app.info)
    assert {heading.value for heading in app.subheader} >= {
        "Chỉ số tổng hợp",
        "Ma trận nhầm lẫn",
        "Kết quả theo lớp",
    }
    assert not app.metric
    assert not app.dataframe
    assert not app.get("vega_lite_chart")


def test_history_filters_fixture_labels_and_alerts():
    app = open_page("Attack History")
    assert any("MOCK / DEMO" in notice.value for notice in app.info)
    table = app.dataframe[0].value
    assert len(table) == 6
    assert table["timestamp"].is_monotonic_decreasing
    assert set(table["source"]) == {"synthetic_mock"}
    assert set(app.multiselect[0].options) == set(table["predicted_label"])

    app.multiselect[0].set_value(["MOCK_SIGNAL"])
    app.selectbox[0].select("Không có cảnh báo").run()
    assert not app.exception
    table = app.dataframe[0].value
    assert table["predicted_label"].tolist() == ["MOCK_SIGNAL"]
    assert table["alert"].tolist() == [False]

    app.selectbox[0].select("Có cảnh báo").run()
    assert app.dataframe[0].value["alert"].tolist() == [True, True]

    app.multiselect[0].set_value(["MOCK_BASELINE"]).run()
    assert not app.exception
    assert not app.dataframe
    assert any("Không có sự kiện mẫu khớp bộ lọc" in notice.value for notice in app.info)

    app.multiselect[0].set_value([])
    app.selectbox[0].select("Tất cả").run()
    assert len(app.dataframe[0].value) == 6


@pytest.mark.parametrize(
    ("page", "message"),
    [
        ("AI Detection", "Chưa có dự đoán mẫu"),
        ("Attack History", "Chưa có sự kiện mock"),
    ],
)
def test_mock_pages_handle_empty_fixture(monkeypatch, page, message):
    monkeypatch.setattr(mock_events, "load_mock_events", lambda: [])
    app = open_page(page)
    assert any(message in notice.value for notice in app.info)
    assert not app.selectbox
    assert not app.multiselect
    assert not app.dataframe
