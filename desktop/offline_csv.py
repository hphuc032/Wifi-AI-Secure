"""Desktop-only, in-memory Raw9 experiments. No replay grants or API routes."""
import io
import os
from pathlib import Path

import numpy as np

from src.api.awid3_adapter import AWID3Verifier
from src.api.m2_preflight import RAW, transform
from src.app.csv_replay import CsvValidationError, iter_validated_csv_batches

SCHEMA = tuple((name, "int") for name in RAW)
HEADER = ",".join(RAW) + "\n"


def predict_csv(payload, root, task):
    if task not in ("binary", "multiclass"):
        raise PermissionError("Offline profile required")
    if len(payload) > 1024 * 1024:
        raise CsvValidationError("Tệp vượt giới hạn 1 MiB.")
    stream = io.BytesIO(payload.removeprefix(b"\xef\xbb\xbf"))
    batches = list(iter_validated_csv_batches(stream, SCHEMA))
    # Recheck model, state, identity and reference parity for this exact snapshot.
    _, _, model, manifest, state, _ = AWID3Verifier(root, task)._validated()
    prepared = []
    line = 2
    for batch in batches:
        for row in batch:
            for name, value, (low, high) in zip(RAW, row, state["spec"]["bounds"], strict=True):
                if not low <= value <= high:
                    raise CsvValidationError(f"Dòng {line} · {name} phải từ {low} đến {high}.")
            line += 1
        prepared.append(transform(np.asarray(batch, dtype="<f8"), state).tolist())

    order = manifest["class_order"]
    results = []
    for features in prepared:
        labels = model.predict(features)
        scores = model.predict_proba(features)
        for _, label, vector in zip(features, labels, scores, strict=True):
            if len(vector) != len(order) or not all(0 <= p <= 1 for p in vector):
                raise ValueError("Invalid probabilities")
            results.append(dict(row=len(results)+1, task=task, prediction=label,
                                score=float(vector[order.index(label)]), alert=label != "Normal"))
    return results


def render_csv_replay():
    import streamlit as st

    task = os.environ.get("P2D_OFFLINE_TASK")
    if task not in ("binary", "multiclass"):
        from src.app.csv_replay_view import render_csv_replay as demo
        st.info("Để dự đoán CSV mới, chọn Binary hoặc Multiclass trong launcher và mở ZIP AWID3.")
        demo()
        return

    st.subheader(f"CSV mới · XGBoost {task.title()}")
    st.caption("EXPERIMENTAL · Chỉ dùng dữ liệu được phép, đúng định nghĩa AWID3. "
               "Kết quả riêng của tệp này không cộng vào Tổng quan hoặc lịch sử.")
    st.code(HEADER.strip(), language=None)
    st.caption("UTF-8 · dấu phẩy · 9 cột số nguyên đúng thứ tự · tối đa 1 MiB và 10.000 dòng. "
               "Không thêm nhãn, địa chỉ MAC hoặc thông tin cá nhân.")
    st.download_button("Tải mẫu tiêu đề", HEADER, "P2D-Raw9.csv", "text/csv", on_click="ignore")
    upload = st.file_uploader("Chọn CSV Raw 9", type=["csv"], max_upload_size=1)
    if upload is None:
        return
    if not upload.name.lower().endswith(".csv"):
        st.error("Chỉ chấp nhận tệp CSV.")
        return
    if not st.button("Dự đoán offline", type="primary"):
        return
    try:
        with st.spinner("Đang xác minh mô hình và xử lý trên máy…"):
            rows = predict_csv(upload.getvalue(), Path(os.environ["P2D_OFFLINE_ROOT"]), task)
    except CsvValidationError as exc:
        st.error(str(exc))
        return
    except Exception:
        st.error("Không thể xác minh hoặc chạy mô hình. Hãy mở lại phiên với ZIP gốc.")
        return

    import pandas as pd
    table = pd.DataFrame(rows)
    alerts = sum(row["alert"] for row in rows)
    total, positive, other = st.columns(3)
    total.metric("Dòng đã xử lý", len(rows))
    positive.metric("Cảnh báo", alerts)
    other.metric("Không cảnh báo", len(rows) - alerts)
    st.caption("row là thứ tự bản ghi từ 1. score là xác suất mô hình gán cho nhãn dự đoán. "
               "Chưa đánh giá độ chính xác trên nguồn mới. Không cảnh báo không đảm bảo an toàn.")
    st.dataframe(table, hide_index=True, width="stretch")
    st.download_button("Tải kết quả CSV", table.to_csv(index=False), f"P2D-{task}-results.csv",
                       "text/csv", on_click="ignore")
