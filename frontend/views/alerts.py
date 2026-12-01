import pandas as pd
import streamlit as st

from frontend.views.common import band_badge, safe

BANDS = ["(any)", "CRITICAL", "HIGH", "MEDIUM"]
STATUSES = ["OPEN", "UNDER_INVESTIGATION", "CLOSED_FRAUD", "CLOSED_FALSE_POSITIVE", "(any)"]


def render(api) -> None:
    st.header("Alerts & Investigations")
    queue, cases = st.tabs(["Alert queue", "Investigations"])
    with queue:
        _alert_queue(api)
    with cases:
        _investigations(api)


def _alert_queue(api) -> None:
    c1, c2 = st.columns(2)
    band = c1.selectbox("Risk band", BANDS, index=0)
    status = c2.selectbox("Status", STATUSES, index=0)
    result = safe(api.get, "/fraud-alerts",
                  risk_band=None if band == "(any)" else band,
                  status=None if status == "(any)" else status, limit=50)
    if result is None:
        return
    st.caption(f"{result['total']:,} alerts, highest risk first (showing up to 50)")
    if not result["items"]:
        st.info("No alerts match these filters.")
        return
    df = pd.DataFrame(result["items"])
    st.dataframe(df.drop(columns=["reason_codes"]), use_container_width=True, hide_index=True)

    alert_id = st.selectbox("Open an alert", df["alert_id"].tolist())
    alert = next(a for a in result["items"] if a["alert_id"] == alert_id)
    st.markdown(f"**Alert #{alert['alert_id']}** · {alert['type']} of {alert['amount']:,.2f} · "
                f"customer `{alert['name_orig']}` · {band_badge(alert['risk_band'])} "
                f"({alert['risk_score']:.1f}) · {alert['status']}")
    for code in alert["reason_codes"]:
        st.write(f"- {code}")

    if api.role == "viewer":
        st.info("Your role is read-only.")
        return
    if alert["status"] not in ("OPEN",):
        st.caption("This alert is already being worked or closed.")
        return
    with st.form(f"open_case_{alert_id}"):
        assignee = st.text_input("Assign to", value=api.username or "")
        notes = st.text_area("Notes")
        go = st.form_submit_button("Open investigation")
    if go:
        case = safe(api.post, "/investigations",
                    {"alert_id": int(alert_id), "assigned_to": assignee or None, "notes": notes or None})
        if case:
            st.success(f"Investigation #{case['investigation_id']} opened.")


def _investigations(api) -> None:
    status = st.selectbox("Status filter", ["(any)", "OPEN", "IN_PROGRESS", "ESCALATED", "CLOSED"], key="inv_status")
    result = safe(api.get, "/investigations", status=None if status == "(any)" else status, limit=50)
    if result is None:
        return
    if not result["items"]:
        st.info("No investigations yet. Open one from the alert queue.")
        return
    df = pd.DataFrame(result["items"])
    st.dataframe(df, use_container_width=True, hide_index=True)
    if api.role == "viewer":
        return
    inv_id = st.selectbox("Update investigation", df["investigation_id"].tolist())
    current = next(i for i in result["items"] if i["investigation_id"] == inv_id)
    if current["status"] == "CLOSED":
        st.caption(f"Closed as {current['decision']}.")
        return
    with st.form(f"update_case_{inv_id}"):
        decision = st.selectbox("Decision", ["(none yet)", "CONFIRMED_FRAUD", "FALSE_POSITIVE", "ESCALATED"])
        new_status = st.selectbox("Status", ["(unchanged)", "IN_PROGRESS", "ESCALATED"])
        notes = st.text_area("Add notes (replaces existing notes)", value=current.get("notes") or "")
        go = st.form_submit_button("Save")
    if go:
        body = {}
        if notes and notes != (current.get("notes") or ""):
            body["notes"] = notes
        if decision != "(none yet)":
            body["decision"] = decision
        if new_status != "(unchanged)" and decision == "(none yet)":
            body["status"] = new_status
        if not body:
            st.info("Nothing to save: change the decision, status or notes first.")
            return
        updated = safe(api.patch, f"/investigations/{int(inv_id)}", body)
        if updated:
            st.success(f"Saved. Investigation is now {updated['status']}.")
