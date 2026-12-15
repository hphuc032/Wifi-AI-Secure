"""Validation-only CSV upload page."""

import streamlit as st

from src.app.csv_replay import CsvLimits, CsvSchema, CsvValidationError, iter_validated_csv_batches


UPLOAD_LIMITS = CsvLimits()
DEMO_SCHEMA: CsvSchema = (("demo_count", "int"), ("demo_signal", "float"))


def render_csv_replay() -> None:
    st.info(
        "EXPERIMENTAL · Chỉ kiểm tra CSV offline. Suy luận AI chính thức chưa khả dụng."
    )
    st.caption("Schema demo APP: demo_count (số nguyên), demo_signal (số thực). Không phải schema AWID3.")
    upload = st.file_uploader("Tải tệp CSV", type=["csv"], max_upload_size=1)
    if upload is None:
        return
    if not upload.name.lower().endswith(".csv"):
        st.error("Chỉ chấp nhận tệp CSV.")
        return
    if upload.size > UPLOAD_LIMITS.max_bytes:
        st.error(f"Tệp CSV vượt giới hạn {UPLOAD_LIMITS.max_bytes} byte.")
        return
    if not st.button("Kiểm tra CSV"):
        return

    processed = 0
    try:
        upload.seek(0)
        with st.spinner("Đang kiểm tra CSV…"):
            for batch in iter_validated_csv_batches(upload, DEMO_SCHEMA, limits=UPLOAD_LIMITS):
                processed += len(batch)
    except CsvValidationError as error:
        st.error(str(error))
        st.caption(f"Hàng đã kiểm tra trong các lô hoàn chỉnh: {processed}")
    else:
        st.success(f"CSV hợp lệ. Số hàng đã kiểm tra: {processed}")
