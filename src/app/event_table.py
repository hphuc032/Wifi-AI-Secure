from collections.abc import Sequence
from datetime import timezone
from math import isfinite

import streamlit as st

from src.api.schemas import DetectionEvent


def newest_first(events: Sequence[DetectionEvent]) -> list[DetectionEvent]:
    return sorted(events, key=lambda event: (event.timestamp, event.event_id), reverse=True)


def _severity(details: dict, signal: str) -> str | None:
    decision = details.get(signal)
    severity = decision.get("severity") if isinstance(decision, dict) else None
    return severity if isinstance(severity, str) else None


def _finite_score(value: object) -> int | float | None:
    if type(value) not in (int, float):
        return None
    try:
        return value if isfinite(value) else None
    except OverflowError:
        return None


def render_event_table(events: Sequence[DetectionEvent], *, persisted: bool = False) -> None:
    if persisted and any(event.source in {"AWID3_CSV_DERIVED_binary", "AWID3_CSV_DERIVED_multiclass"}
                         for event in events):
        st.caption("AWID3 Validation Reference · EXPERIMENTAL · Dữ liệu phát lại, không phải Test độc lập hay giám sát trực tiếp.")
    if persisted and any(event.source in {"synthetic_m2_binary", "synthetic_m2_multiclass"}
                         for event in events):
        st.caption("M2 · SYNTHETIC / EXPERIMENTAL (khai báo) · Dữ liệu mô phỏng, không phải lưu lượng thực.")
    rows = []
    for event in events:
        row = event.model_dump(mode="json", exclude={"details"})
        row["timestamp"] = event.timestamp.astimezone(timezone.utc).isoformat()
        if persisted:
            experimental = event.details.get("inference_mode") == "experimental"
            if experimental:
                mode = "EXPERIMENTAL (khai báo)"
            elif event.source == "synthetic_mock":
                mode = "MOCK / DEMO (khai báo)"
            else:
                mode = "Không xác định"
            score = event.details.get("anomaly_score") if experimental else None
            row.update(
                display_mode=mode,
                anomaly_score=_finite_score(score),
                classification_severity=_severity(event.details, "classification") if experimental else None,
                anomaly_severity=_severity(event.details, "anomaly") if experimental else None,
            )
        rows.append(row)
    st.dataframe(
        rows, hide_index=True, width="stretch",
        column_order=["timestamp", "predicted_label", "alert", "confidence", "source",
                      "model_name", "model_version", "event_id", "anomaly_score"]
        + (["display_mode", "classification_severity", "anomaly_severity"] if persisted else []),
        column_config={
            "timestamp": "Thời gian (UTC)", "predicted_label": "Nhãn dự đoán",
            "alert": st.column_config.CheckboxColumn("Cảnh báo"),
            "confidence": st.column_config.NumberColumn("Confidence", format="percent"),
            "source": "Nguồn", "model_name": "Mô hình", "model_version": "Phiên bản",
            "anomaly_score": "Anomaly score", "display_mode": "Chế độ",
        },
    )
