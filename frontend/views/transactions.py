import pandas as pd
import streamlit as st

from frontend.views.common import band_badge, safe

TYPES = ["(any)", "TRANSFER", "CASH_OUT", "PAYMENT", "CASH_IN", "DEBIT"]
BANDS = ["(any)", "CRITICAL", "HIGH", "MEDIUM", "LOW"]
PAGE_SIZE = 25


def render(api) -> None:
    st.header("Transactions")
    c1, c2, c3, c4 = st.columns(4)
    ttype = c1.selectbox("Type", TYPES)
    band = c2.selectbox("Risk band", BANDS)
    min_amount = c3.number_input("Minimum amount", min_value=0.0, value=0.0, step=1000.0)
    customer = c4.text_input("Customer id", placeholder="C1000000001")
    page = st.number_input("Page", min_value=1, value=1, step=1)

    result = safe(
        api.get, "/transactions",
        type=None if ttype == "(any)" else ttype,
        risk_band=None if band == "(any)" else band,
        min_amount=min_amount or None, customer_id=customer.strip() or None,
        order_by="risk_score", limit=PAGE_SIZE, offset=(page - 1) * PAGE_SIZE)
    if result is None:
        return
    st.caption(f"{result['total']:,} matching transactions")
    if not result["items"]:
        st.info("No transactions match these filters.")
        return
    df = pd.DataFrame(result["items"])
    st.dataframe(df, use_container_width=True, hide_index=True)

    st.subheader("Transaction detail")
    txn_id = st.selectbox("Transaction", df["txn_id"].tolist())
    detail = safe(api.get, f"/transactions/{txn_id}")
    if not detail:
        return
    txn, risk, alert = detail["transaction"], detail["risk"], detail["alert"]
    left, right = st.columns(2)
    with left:
        st.write(f"**{txn['type']}** of **{txn['amount']:,.2f}** from `{txn['name_orig']}` to `{txn['name_dest']}`")
        st.write(f"Step {txn['step']} · channel {txn['channel']} · IP {txn['ip_country']} · "
                 f"device `{txn['device_id']}` · labelled fraud: {'yes' if txn['is_fraud'] else 'no'}")
    with right:
        if risk:
            st.metric("Risk score", f"{risk['risk_score']:.1f}")
            st.markdown(band_badge(risk["risk_band"]))
            st.write(f"Fraud probability {risk['fraud_probability']:.1%} · anomaly {risk['anomaly_score']:.2f} · "
                     f"rules {risk['rule_score']:.2f}")
    if alert:
        st.write(f"**Alert #{alert['alert_id']}** — status {alert['status']}")
        for code in alert["reason_codes"]:
            st.write(f"- {code}")
    if detail["features"]:
        with st.expander("Model features"):
            st.dataframe(pd.DataFrame([detail["features"]]).T.rename(columns={0: "value"}),
                         use_container_width=True)
