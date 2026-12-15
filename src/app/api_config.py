"""Shared HTTP configuration for Streamlit readers."""

import os


API_TIMEOUT_SECONDS = 5.0


def api_url(path: str) -> str:
    base_url = os.environ.get("WIFI_AI_API_BASE_URL", "http://127.0.0.1:8000")
    return f"{base_url.rstrip('/')}{path}"
