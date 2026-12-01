import pandas as pd
import plotly.express as px
import streamlit as st

from frontend.views.common import BAND_COLORS, band_badge, safe


def render(api) -> None:
    st.header("Customers")
    search = st.text_input("Search by customer id prefix or name", placeholder="C100000")
    result = safe(api.get, "/customers", search=search.strip() or None, limit=25)
    if result is None:
        return
    st.caption(f"{result['total']:,} customers")
    if not result["items"]:
        st.info("No customers found.")
        return
    df = pd.DataFrame(result["items"])
    st.dataframe(df, use_container_width=True, hide_index=True)

    customer_id = st.selectbox("Risk profile for", df["customer_id"].tolist())
    profile = safe(api.get, f"/customers/{customer_id}/risk")
    if not profile:
        return
    cust, act = profile["customer"], profile["activity"]
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Customer risk score", f"{profile['customer_risk_score']:.1f}")
    c2.metric("Transactions", f"{act['txn_count']:,}")
    c3.metric("Total value", f"{act['total_amount']:,.0f}")
    c4.metric("Registered devices", profile["registered_devices"])
    st.markdown(f"Band: {band_badge(profile['customer_risk_band'])} · home country {cust['country_code']} · "
                f"KYC level {cust['kyc_level']} · segment {cust['risk_segment']}")
    st.caption(f"Score = {profile['method']}.")

    bands = profile["transactions_by_band"]
    if bands:
        bdf = pd.DataFrame({"risk_band": list(bands), "count": list(bands.values())})
        st.plotly_chart(px.bar(bdf, x="risk_band", y="count", color="risk_band",
                               color_discrete_map=BAND_COLORS, title="This customer's transactions by risk band"),
                        use_container_width=True)
    st.subheader("Recent alerts")
    if profile["recent_alerts"]:
        adf = pd.DataFrame(profile["recent_alerts"])
        adf["reason_codes"] = adf["reason_codes"].apply(lambda codes: "; ".join(codes))
        st.dataframe(adf, use_container_width=True, hide_index=True)
    else:
        st.write("No alerts for this customer.")
