import streamlit as st
from wealth_agent.sample_data import load_portfolio
from wealth_agent.analytics import net_worth
from wealth_agent.analytics import spending_by_category
from wealth_agent.analytics import emergency_fund_status, financial_health_check

st.title("My Personal Wealth Agent")
p = load_portfolio()
nw = net_worth(p)
health = financial_health_check(p)

col1, col2, col3, col4 = st.columns(4)
col1.metric("Net worth", f"${nw['net_worth']:,.0f}")
col2.metric("Savings", f"${emergency_fund_status(p)['liquid_savings']:,.0f}")
col3.metric("Total debt", f"${nw['total_liabilities']:,.0f}")
col4.metric("Health score", f"{health['score']}/100")

st.subheader("Your top priorities")
for rec in health["recommendations"][:5]:
    message = f"{rec['finding']} → {rec['suggestion']}"
    if rec["priority"] == 1:
        st.error(message)       # red box
    elif rec["priority"] == 2:
        st.warning(message)     # orange box
    else:
        st.info(message)        # blue box

st.subheader("Where does the money go? (average per month)")
spending = spending_by_category(p)
st.bar_chart(spending["categories"], x="category", y="monthly_average",
             sort="-monthly_average")

from wealth_agent.importer import import_bank_csv

st.subheader("📥 From a bank file (CSV)")
bank = import_bank_csv("data/sample_bank_export.csv")
SKIP = ["savings_transfer", "credit_card_payment"]

envelopes = {}
for p in bank:
    if p["amount"] < 0 and p["category"] not in SKIP:
        envelopes[p["category"]] = envelopes.get(p["category"], 0) + -p["amount"]

rows = []
for category, total in envelopes.items():
    rows.append({"category": category, "spent": round(total, 2)})
st.bar_chart(rows, x="category", y="spent", sort="-spent")

from wealth_agent.agent import OfflineWealthAgent

st.subheader("Ask your agent")
question = st.text_input("Your question", placeholder="e.g. What were my biggest purchases?")
if question:
    reply = OfflineWealthAgent(p).ask(question)
    st.caption(f"Tool used: {reply.tool_calls[0].name}")
    st.text(reply.text)
