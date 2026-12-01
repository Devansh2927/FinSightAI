import pandas as pd
import streamlit as st

from frontend.views.common import band_badge, safe

TYPES = ["TRANSFER", "CASH_OUT", "PAYMENT", "CASH_IN", "DEBIT"]

# Example scenarios to try. Values are illustrative; "context" fields stand in for what the
# platform would normally look up from the customer's history.
PRESETS = {
    "Everyday payment": dict(type="PAYMENT", amount=850.0, old_balance_org=42000.0, name_dest="M2000000001",
                             new_device=False, foreign_ip=False, new_beneficiary=False, count_1h=0, zscore=0.2),
    "Account takeover": dict(type="TRANSFER", amount=182000.0, old_balance_org=190000.0, name_dest="C1000000007",
                             new_device=True, foreign_ip=True, new_beneficiary=True, count_1h=0, zscore=6.0),
    "Card-testing burst": dict(type="PAYMENT", amount=35.0, old_balance_org=18000.0, name_dest="M2000000009",
                               new_device=True, foreign_ip=True, new_beneficiary=True, count_1h=6, zscore=-0.5),
    "Structuring (just under limit)": dict(type="TRANSFER", amount=48500.0, old_balance_org=210000.0,
                                           name_dest="C1000000011", new_device=False, foreign_ip=False,
                                           new_beneficiary=False, count_1h=1, zscore=1.0),
}


def render(api) -> None:
    st.header("Fraud Detection")
    st.write("Score a transaction in real time. Pick an example scenario or enter your own values.")
    if api.role == "viewer":
        st.info("Your role is read-only, so scoring is disabled.")
        return

    name = st.selectbox("Example scenario", list(PRESETS))
    p = PRESETS[name]
    key = name.replace(" ", "_")

    with st.form(f"predict_{key}"):
        c1, c2, c3 = st.columns(3)
        ttype = c1.selectbox("Type", TYPES, index=TYPES.index(p["type"]))
        amount = c2.number_input("Amount", min_value=1.0, value=p["amount"], step=100.0)
        old_balance = c3.number_input("Sender balance before", min_value=0.0, value=p["old_balance_org"], step=1000.0)
        c4, c5, c6 = st.columns(3)
        name_orig = c4.text_input("Sender id (optional, enables history lookup)", value="")
        name_dest = c5.text_input("Receiver id", value=p["name_dest"])
        ip_country = c6.text_input("IP country (2 letters, optional)", value="", max_chars=2)
        st.markdown("**Context** (what-if inputs; ignored when a sender id is given, because history then comes from the database)")
        d1, d2, d3, d4, d5 = st.columns(5)
        new_device = d1.checkbox("New device", value=p["new_device"])
        foreign_ip = d2.checkbox("Foreign IP", value=p["foreign_ip"])
        new_benef = d3.checkbox("New receiver", value=p["new_beneficiary"])
        count_1h = d4.number_input("Earlier txns this hour", min_value=0, value=p["count_1h"], step=1)
        zscore = d5.number_input("Amount vs usual (z-score)", min_value=-10.0, max_value=10.0, value=p["zscore"])
        submitted = st.form_submit_button("Score transaction")

    if not submitted:
        return
    payload = {
        "type": ttype, "amount": amount, "old_balance_org": old_balance,
        "name_dest": name_dest or None, "name_orig": name_orig or None,
        "ip_country": ip_country.upper() or None,
    }
    if not name_orig:
        payload.update({
            "is_new_device": new_device, "is_foreign_ip": foreign_ip, "is_new_beneficiary": new_benef,
            "txn_count_1h": int(count_1h), "amount_zscore": float(zscore),
        })
    result = safe(api.post, "/predict", payload)
    if result is None:
        return

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Risk score (0-100)", f"{result['risk_score']:.1f}")
    m2.metric("Fraud probability", f"{result['fraud_probability']:.1%}")
    m3.metric("Anomaly score", f"{result['anomaly_score']:.2f}")
    m4.metric("Rule score", f"{result['rule_score']:.2f}")
    st.markdown(f"Risk band: {band_badge(result['risk_band'])} · "
                f"{'**alert would be raised**' if result['is_alert'] else 'no alert'}")
    st.subheader("Why")
    if result["reasons"]:
        for reason in result["reasons"]:
            st.write(f"- {reason}")
    else:
        st.write("No rule fired and no feature is far from the customer norm.")
    with st.expander("Features used"):
        st.dataframe(pd.DataFrame([result["features"]]).T.rename(columns={0: "value"}), use_container_width=True)
