from collections.abc import Sequence
from datetime import timezone

import streamlit as st

from src.api.schemas import DetectionEvent


def newest_first(events: Sequence[DetectionEvent]) -> list[DetectionEvent]:
    return sorted(events, key=lambda event: (event.timestamp, event.event_id), reverse=True)


def render_event_table(events: Sequence[DetectionEvent]) -> None:
    rows = []
    for event in events:
        row = event.model_dump(mode="json", exclude={"details"})
        row["timestamp"] = event.timestamp.astimezone(timezone.utc).isoformat()
        rows.append(row)
    st.dataframe(rows, hide_index=True)
