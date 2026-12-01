"""Helpers shared by all pages."""
from __future__ import annotations

import streamlit as st

from frontend.api_client import ApiError

BAND_COLORS = {"LOW": "#2e8b57", "MEDIUM": "#e0a800", "HIGH": "#e8590c", "CRITICAL": "#c92a2a"}


def safe(fn, *args, **kwargs):
    """Call the API; show a readable error instead of a stack trace. Returns None on failure."""
    try:
        return fn(*args, **kwargs)
    except ApiError as exc:
        if exc.status == 401:
            st.session_state.pop("api", None)
            st.warning("Your session expired. Please sign in again.")
            st.stop()
        st.error(f"{exc.message}")
        return None


def money(value: float) -> str:
    return f"{value:,.0f}"


BADGE_COLOR = {"LOW": "green", "MEDIUM": "orange", "HIGH": "red", "CRITICAL": "red"}


def band_badge(band: str) -> str:
    """Streamlit coloured-text markdown, e.g. :red[**HIGH**]."""
    return f":{BADGE_COLOR.get(band, 'gray')}[**{band}**]"
