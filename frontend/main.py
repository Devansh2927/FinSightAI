"""FinSight AI - Streamlit frontend.

Run:  streamlit run frontend/main.py
The backend URL comes from the API_URL environment variable (default http://127.0.0.1:8000).
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # make `frontend` importable

import streamlit as st  # noqa: E402

from frontend.api_client import ApiClient, ApiError  # noqa: E402
from frontend.views import alerts, customers, dashboard, fraud_detection, transactions  # noqa: E402

PAGES = {
    "Dashboard": dashboard,
    "Transactions": transactions,
    "Fraud Detection": fraud_detection,
    "Alerts & Investigations": alerts,
    "Customers": customers,
}


def login_screen() -> None:
    st.title("FinSight AI")
    st.caption("Financial Fraud & Transaction Intelligence Platform")
    with st.form("login"):
        username = st.text_input("Username")
        password = st.text_input("Password", type="password")
        submitted = st.form_submit_button("Sign in")
    if submitted:
        client = ApiClient()
        try:
            with st.spinner("Signing in (the server may take a minute to wake up)..."):
                client.login(username, password)
        except ApiError as exc:
            st.error(exc.message)
            return
        st.session_state["api"] = client
        st.rerun()


def main() -> None:
    st.set_page_config(page_title="FinSight AI", page_icon="🛡️", layout="wide")
    api = st.session_state.get("api")
    if api is None:
        login_screen()
        return

    with st.sidebar:
        st.title("FinSight AI")
        st.caption(f"Signed in as **{api.username}** ({api.role})")
        page = st.radio("Navigate", list(PAGES), label_visibility="collapsed")
        if st.button("Sign out"):
            del st.session_state["api"]
            st.rerun()
    PAGES[page].render(api)


main()
