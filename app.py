"""
Savings Interest Calculator — Streamlit app.

Run locally:
    pip install streamlit
    streamlit run app.py
"""

from decimal import Decimal, ROUND_HALF_UP

import streamlit as st

COMPOUNDING = {
    "Annually": 1,
    "Semi-annually": 2,
    "Quarterly": 4,
    "Monthly": 12,
    "Daily": 365,
}

CURRENCIES = {"EUR": "€", "USD": "$", "GBP": "£", "CHF": "CHF ", "VND": "₫"}
NO_DECIMALS = {"VND"}  # currencies displayed without cents


# ---------------------------------------------------------------- calculations

def round_money(value: float) -> float:
    """Round to the cent, half-up (banking convention), avoiding float drift."""
    return float(Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def validate(principal: float, annual_rate: float, years: float) -> None:
    if principal <= 0:
        raise ValueError("Amount must be greater than 0.")
    if not 0 <= annual_rate <= 100:
        raise ValueError("Interest rate must be between 0 and 100 %.")
    if not 0 < years <= 100:
        raise ValueError("Term must be greater than 0 and at most 100 years.")


def simple_interest(principal: float, annual_rate: float, years: float) -> dict:
    """A = P × (1 + r × t)"""
    validate(principal, annual_rate, years)
    total = principal * (1 + annual_rate / 100 * years)
    return build_result(principal, total)


def compound_interest(principal: float, annual_rate: float, years: float, periods: int = 12) -> dict:
    """A = P × (1 + r/n)^(n × t)"""
    validate(principal, annual_rate, years)
    r = annual_rate / 100
    total = principal * (1 + r / periods) ** (periods * years)
    return build_result(principal, total)


def build_result(principal: float, total: float) -> dict:
    total = round_money(total)
    return {
        "principal": round_money(principal),
        "interest": round_money(total - principal),
        "total": total,
    }


def calculate(amount: float, years: float, rate: float, interest_type: str, periods: int = 12) -> dict:
    if interest_type == "Simple":
        return simple_interest(amount, rate, years)
    return compound_interest(amount, rate, years, periods)


def yearly_schedule(amount: float, years: float, rate: float, interest_type: str, periods: int = 12) -> list:
    rows = []
    year = 1
    while True:
        t = min(year, years)
        res = calculate(amount, t, rate, interest_type, periods)
        rows.append({"Year": round(t, 2), "Interest": res["interest"], "Balance": res["total"]})
        if t >= years:
            return rows
        year += 1


def fmt(value: float, currency: str) -> str:
    if currency in NO_DECIMALS:
        return f"{value:,.0f} {CURRENCIES[currency]}"  # e.g. 263,000,000 ₫
    return f"{CURRENCIES[currency]}{value:,.2f}"


# ------------------------------------------------------------------------- UI

def main() -> None:
    st.set_page_config(page_title="Savings Interest Calculator", page_icon="💰", layout="centered")
    st.title("💰 Savings Interest Calculator")
    st.caption("See what your bank deposit will be worth at the end of the term.")

    col1, col2 = st.columns([3, 1])
    amount = col1.number_input("Amount deposited", min_value=0.01, value=10000.0, step=100.0, format="%.2f")
    currency = col2.selectbox("Currency", list(CURRENCIES))

    col3, col4 = st.columns([3, 1])
    term = col3.number_input("Term", min_value=1, max_value=1200, value=5, step=1)
    unit = col4.selectbox("Unit", ["years", "months"])
    years = term / 12 if unit == "months" else float(term)

    rate = st.number_input("Annual interest rate (%)", min_value=0.0, max_value=100.0, value=3.5, step=0.1, format="%.2f")

    interest_type = st.radio("Interest type", ["Simple", "Compound"], index=1, horizontal=True)
    periods = 12
    if interest_type == "Compound":
        freq = st.selectbox("Compounding frequency", list(COMPOUNDING), index=3)
        periods = COMPOUNDING[freq]

    try:
        result = calculate(amount, years, rate, interest_type, periods)
    except ValueError as err:
        st.error(str(err))
        return

    st.divider()
    st.subheader("You will receive")
    st.markdown(f"## {fmt(result['total'], currency)}")

    m1, m2 = st.columns(2)
    m1.metric("Amount deposited", fmt(result["principal"], currency))
    m2.metric("Interest earned", fmt(result["interest"], currency), delta=f"+{fmt(result['interest'], currency)}")

    schedule = yearly_schedule(amount, years, rate, interest_type, periods)
    with st.expander("Year-by-year breakdown"):
        st.line_chart(schedule, x="Year", y="Balance")
        st.dataframe(
            [{"Year": r["Year"], "Interest": fmt(r["Interest"], currency), "Balance": fmt(r["Balance"], currency)} for r in schedule],
            hide_index=True,
            use_container_width=True,
        )

    st.caption("Estimates only, before tax and fees. Not financial advice.")


if __name__ == "__main__":
    main()
