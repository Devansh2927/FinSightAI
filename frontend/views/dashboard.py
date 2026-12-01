import pandas as pd
import plotly.express as px
import streamlit as st

from frontend.views.common import BAND_COLORS, money, safe


def render(api) -> None:
    st.header("Fraud Intelligence Dashboard")
    ov = safe(api.get, "/analytics/overview")
    if ov is None:
        return

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Transactions", f"{ov['total_transactions']:,}")
    c2.metric("Total value", money(ov["total_amount"]))
    c3.metric("Labelled fraud rate", f"{ov['fraud_rate']:.2%}")
    c4.metric("Fraud value", money(ov["fraud_amount"]))
    c5, c6, c7, c8 = st.columns(4)
    c5.metric("Open alerts", f"{ov['open_alerts']:,}")
    c6.metric("High / critical alerts", f"{ov['high_risk_alerts']:,}")
    c7.metric("High-risk customers", f"{ov['high_risk_customers']:,}")
    c8.metric("High/critical precision", f"{ov['high_risk_precision']:.0%}")
    st.caption(ov["note"])

    trends = safe(api.get, "/analytics/trends")
    if trends:
        df = pd.DataFrame(trends)
        left, right = st.columns(2)
        left.plotly_chart(px.line(df, x="date", y="txn_count", title="Daily transactions"),
                          use_container_width=True)
        right.plotly_chart(px.bar(df, x="date", y="fraud_count", title="Daily labelled fraud"),
                           use_container_width=True)

    left, right = st.columns(2)
    types = safe(api.get, "/analytics/by-type")
    if types:
        df = pd.DataFrame(types)
        df["fraud_rate"] = df["fraud_count"] / df["txn_count"]
        left.plotly_chart(px.bar(df, x="type", y="fraud_rate", title="Fraud rate by transaction type",
                                 labels={"fraud_rate": "fraud rate"}), use_container_width=True)
    bands = safe(api.get, "/analytics/risk-bands")
    if bands:
        df = pd.DataFrame(bands)
        right.plotly_chart(
            px.bar(df, x="risk_band", y="count", color="risk_band", color_discrete_map=BAND_COLORS,
                   title="Transactions by risk band", log_y=True), use_container_width=True)

    left, right = st.columns(2)
    hourly = safe(api.get, "/analytics/hourly")
    if hourly:
        df = pd.DataFrame(hourly)
        left.plotly_chart(px.bar(df, x="hour", y="fraud_count", title="Labelled fraud by hour of day"),
                          use_container_width=True)
    geo = safe(api.get, "/analytics/geo")
    if geo:
        df = pd.DataFrame(geo)
        right.plotly_chart(
            px.bar(df.sort_values("fraud_rate", ascending=False), x="country_name", y="fraud_rate",
                   color="risk_tier", title="Fraud rate by IP country (colour = country risk tier)"),
            use_container_width=True)

    st.subheader("Customers with the highest-risk transactions")
    top = safe(api.get, "/analytics/top-risk-customers", limit=10)
    if top:
        st.dataframe(pd.DataFrame(top), use_container_width=True, hide_index=True)
