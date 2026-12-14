import os

import pandas as pd
import streamlit as st
from dotenv import load_dotenv

from fetch_retailers import RETAILERS, fetch_all
from models import UserQuery, parse_cards, validate_query
from pricing import compute_effective_price

load_dotenv()

st.set_page_config(page_title="Gadget Price Checker", page_icon="🛒")
st.title("Gadget Price Checker")
st.caption("Compares Amazon, Flipkart, Croma and Reliance Digital using live data.")

# Access code (only enforced when APP_ACCESS_CODE is set, i.e. online)
access_code = os.getenv("APP_ACCESS_CODE")
if access_code:
    entered = st.text_input("Access code", type="password")
    if entered != access_code:
        st.info("Enter the access code to use this app.")
        st.stop()

with st.form("search"):
    query = st.text_input("Product (brand, model, storage, colour)",
                          placeholder="Samsung Galaxy S25 256GB Navy")
    pincode = st.text_input("Pincode (optional)", max_chars=6)
    cards_text = st.text_input("Cards you hold (optional)", placeholder="HDFC credit, ICICI debit")
    budget_text = st.text_input("Budget in INR (optional)")
    chosen = st.multiselect("Retailers to check", list(RETAILERS), default=["Amazon"])
    go = st.form_submit_button("Compare prices")

if go:
    budget = int(budget_text) if budget_text.strip().isdigit() else None
    q = UserQuery(query.strip(), pincode.strip() or None, parse_cards(cards_text), budget)

    problems = validate_query(q)
    if not chosen:
        problems.append("Pick at least one retailer.")
    if problems:
        for p in problems:
            st.error(p)
        st.stop()

    # Light limit per visit so nobody burns credits
    st.session_state["searches"] = st.session_state.get("searches", 0) + 1
    if st.session_state["searches"] > 3:
        st.error("Search limit reached for this visit.")
        st.stop()

    with st.spinner("Checking retailers. This can take up to 3 minutes..."):
        results = fetch_all(q, only=chosen)

    rows = []
    for listing, when in results:
        pr = compute_effective_price(listing, q.cards_held)
        rows.append({
            "Retailer": listing.retailer,
            "Status": listing.status,
            "MRP": pr["mrp"],
            "Listed": pr["listed_price"],
            "Discount": pr["applied_discount"],
            "Effective": pr["effective_price"],
            "Retrieved": when,
            "Link": listing.product_url,
            "Basis": pr["basis"],
            "Notes": listing.reason,
        })

    rows.sort(key=lambda r: (r["Effective"] is None, r["Effective"] or 0))
    df = pd.DataFrame(rows)

    st.subheader("Results")
    st.dataframe(
        df.drop(columns=["Basis", "Notes"]),
        column_config={"Link": st.column_config.LinkColumn("Link", display_text="Open")},
        hide_index=True,
    )

    # Only in-stock results can be the best deal
    candidates = [r for r in rows if r["Status"] == "ok" and r["Effective"] is not None]
    if candidates:
        best = min(candidates, key=lambda r: r["Effective"])
        msg = f"Best deal: **{best['Retailer']}** at ₹{best['Effective']:,.0f}"
        if budget and best["Effective"] > budget:
            msg += f" (over your budget of ₹{budget:,})"
        st.success(msg)
    else:
        st.warning("No in-stock result could be priced.")

    st.subheader("Details")
    for r in rows:
        with st.expander(f"{r['Retailer']} ({r['Status']})"):
            st.write(r["Basis"])
            if r["Notes"]:
                st.write(f"Notes: {r['Notes']}")

    st.download_button("Download CSV", df.to_csv(index=False).encode("utf-8-sig"),
                       "output.csv", "text/csv")