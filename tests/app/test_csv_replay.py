from io import BytesIO
from pathlib import Path
from unittest.mock import Mock

import pytest
from streamlit.testing.v1 import AppTest

from src.app import csv_replay_view
from src.app.csv_replay import CsvLimits, CsvValidationError, iter_validated_csv_batches


SCHEMA = (("count", "int"), ("signal", "float"))
APP = Path(__file__).resolve().parents[2] / "src/app/main.py"


def parse(payload, **limits):
    return list(iter_validated_csv_batches(BytesIO(payload), SCHEMA, limits=CsvLimits(**limits)))


def test_batches_preserve_order_duplicates_and_explicit_types():
    payload = b'count,signal\r\n1,".5"\r\n-2,3e-1\r\n1,.5'
    batches = parse(payload, max_bytes=len(payload), max_rows=3, max_columns=2, batch_size=2)
    assert batches == [((1, 0.5), (-2, 0.3)), ((1, 0.5),)]
    assert type(batches[0][0][0]) is int
    assert type(batches[0][0][1]) is float


@pytest.mark.parametrize(("payload", "message"), [
    (b"", "không có header"),
    (b"count,signal\n", "không có hàng"),
    (b"count,count\n1,2\n", "cột trùng"),
    (b"count\n1\n", "thiếu hoặc thừa cột"),
    (b"count,signal,secret_header\n1,2,3\n", "thiếu hoặc thừa cột"),
    (b"signal,count\n2,1\n", "Thứ tự cột"),
    (b"count,signal\n1,\xff\n", "UTF-8 không hợp lệ"),
    (b"count,signal\n1.0,2\n", "cột 1: giá trị số không hợp lệ"),
    (b"count,signal\n1,secret_value\n", "cột 2: giá trị số không hợp lệ"),
    (b"count,signal\n1,NaN\n", "giá trị số không hợp lệ"),
    (b"count,signal\n1,Infinity\n", "giá trị số không hợp lệ"),
    (b"count,signal\n1,-Infinity\n", "giá trị số không hợp lệ"),
    (b"count,signal\n1,1e999\n", "giá trị số không hợp lệ"),
    (b"count,signal\n1,\n", "giá trị số không hợp lệ"),
    (b"count,signal\n1\n", "thiếu hoặc thừa cột dữ liệu"),
    (b'count,signal\n1,"2\n3"\n', "cú pháp CSV không hợp lệ"),
])
def test_invalid_csv_returns_safe_message(payload, message):
    with pytest.raises(CsvValidationError, match=message) as error:
        parse(payload)
    assert "secret" not in str(error.value)


@pytest.mark.parametrize(("payload", "limits", "message"), [
    (b"count,signal\n1,2\n", {"max_bytes": 16}, "16 byte"),
    (b"count,signal\n1,2\n3,4\n", {"max_rows": 1}, "1 hàng"),
    (b"count,signal,other\n1,2,3\n", {"max_columns": 2}, "2 cột"),
    (b"count,signal\n1,2,3\n", {"max_columns": 2}, "2 cột"),
    (b"count,signal\n1," + b"3" * 100, {"max_line_bytes": 20}, "kích thước dòng"),
])
def test_enforces_limits(payload, limits, message):
    with pytest.raises(CsvValidationError, match=message):
        parse(payload, **limits)


def test_streaming_yields_before_reading_remainder():
    stream = BytesIO(b"count,signal\n1,2\n2,3\n")
    batches = iter_validated_csv_batches(stream, SCHEMA, limits=CsvLimits(batch_size=1))
    assert next(batches) == ((1, 2.0),)
    assert stream.tell() == len(b"count,signal\n1,2\n")
    assert next(batches) == ((2, 3.0),)
    with pytest.raises(StopIteration):
        next(batches)


class Upload(BytesIO):
    def __init__(self, payload, *, name, size=None):
        super().__init__(payload)
        self.name = name
        self.size = len(payload) if size is None else size

    def read(self, *args):
        raise AssertionError("Upload must not be read into a whole-file buffer")


@pytest.mark.parametrize(("payload", "message", "valid"), [
    (b"demo_count,demo_signal\n1,0.5\n2,0.25\n", "Số hàng đã kiểm tra: 2", True),
    (b"demo_count,demo_signal\n1,secret_value\n", "giá trị số không hợp lệ", False),
])
def test_upload_page_validates_only(monkeypatch, payload, message, valid):
    upload = Upload(payload, name="fixture.csv")
    uploader = Mock(return_value=upload)
    monkeypatch.setattr(csv_replay_view.st, "file_uploader", uploader)
    http = Mock(side_effect=AssertionError("CSV validation must not call HTTP"))
    predict = Mock(side_effect=AssertionError("CSV validation must not run inference"))
    write = Mock(side_effect=AssertionError("CSV validation must not persist events"))
    monkeypatch.setattr("httpx.Client.send", http)
    monkeypatch.setattr("src.api.inference.ExperimentalInference.run", predict)
    monkeypatch.setattr("src.database.repository.EventRepository.insert_event", write)

    app = AppTest.from_file(str(APP), default_timeout=10)
    app.session_state["dashboard_page"] = "CSV Offline"
    app.run()
    assert not app.exception
    assert app.title[0].value == "CSV Offline"
    assert any("EXPERIMENTAL" in item.value and "chưa khả dụng" in item.value for item in app.info)
    assert uploader.call_args.kwargs == {"type": ["csv"], "max_upload_size": 1}
    assert upload.tell() == 0
    assert not app.success and not app.error

    app.button[0].click().run()
    assert not app.exception
    notices = app.success if valid else app.error
    assert message in notices[0].value
    assert "secret_value" not in notices[0].value
    assert len(app.sidebar.radio) == 1
    http.assert_not_called()
    predict.assert_not_called()
    write.assert_not_called()


@pytest.mark.parametrize(("name", "size", "message"), [
    ("fixture.txt", 1, "Chỉ chấp nhận tệp CSV"),
    ("fixture.csv", 1_048_577, "vượt giới hạn"),
])
def test_upload_rejects_type_and_size_before_reading(monkeypatch, name, size, message):
    upload = Upload(b"secret_value", name=name, size=size)
    monkeypatch.setattr(csv_replay_view.st, "file_uploader", Mock(return_value=upload))
    app = AppTest.from_file(str(APP), default_timeout=10)
    app.session_state["dashboard_page"] = "CSV Offline"
    app.run()
    assert not app.exception
    assert message in app.error[0].value
    assert not app.button
    assert upload.tell() == 0
