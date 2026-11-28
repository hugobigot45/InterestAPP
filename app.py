"""
Savings Interest Calculator — Streamlit app.

Run locally:
    pip install streamlit
    streamlit run app.py
"""

import calendar
import math
from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP

import altair as alt
import pandas as pd
import streamlit as st

# ------------------------------------------------------------------ settings

COMPOUNDING = {
    "Annually": 1,
    "Semi-annually": 2,
    "Quarterly": 4,
    "Monthly": 12,
    "Daily": 365,
}

CURRENCIES = {"EUR": "€", "USD": "$", "GBP": "£", "CHF": "CHF ", "VND": "₫"}
NO_DECIMALS = {"VND"}  # currencies displayed without cents
SLIDER_MAX = 20.0  # slider goes to 20 %; the typed box accepts up to 100 %

# Brand colours
MINT = "#22D3A6"
VIOLET = "#7C5CFF"
INK = "#0B1020"
CARD = "#121A2F"
BORDER = "#1E2A45"
TEXT = "#E6EAF2"
MUTED = "#8B95AD"


# -------------------------------------------------------------- calculations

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


def effective_annual_rate(rate: float, interest_type: str, periods: int) -> float:
    """APY in %: the real yield over one year once compounding is included."""
    r = rate / 100
    if interest_type == "Simple":
        return rate
    return ((1 + r / periods) ** periods - 1) * 100


def doubling_time(rate: float, interest_type: str, periods: int):
    """Years needed for the deposit to double, or None if it never does."""
    r = rate / 100
    if r <= 0:
        return None
    if interest_type == "Simple":
        return 1 / r
    return math.log(2) / (periods * math.log(1 + r / periods))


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


def growth_curve(amount: float, years: float, rate: float, interest_type: str, periods: int) -> pd.DataFrame:
    """Month-by-month balance, split into deposit and interest, for the chart."""
    months = max(1, round(years * 12))
    rows = []
    for m in range(0, months + 1):
        t = min(m / 12, years)
        total = amount if t == 0 else calculate(amount, t, rate, interest_type, periods)["total"]
        rows.append({"Year": t, "Part": "Deposit", "Value": amount})
        rows.append({"Year": t, "Part": "Interest", "Value": round_money(total - amount)})
    return pd.DataFrame(rows)


def add_months(d: date, months: int) -> date:
    """Same day N months later (31 Jan + 1 month = 28/29 Feb)."""
    y, m = divmod(d.month - 1 + months, 12)
    year, month = d.year + y, m + 1
    return date(year, month, min(d.day, calendar.monthrange(year, month)[1]))


def years_between(start: date, end: date) -> float:
    """Day count Actual/365: exact number of days divided by 365."""
    return (end - start).days / 365


def amount_on(pick: date, start: date, end: date, amount: float, maturity: dict, nonterm_rate: float):
    """
    What you receive if you withdraw on `pick`:
      - before the end of the term: the fixed-term rate is lost, the bank pays the
        non-term rate (simple interest, Actual/365) on the deposit;
      - on the end date: the fixed-term result;
      - after the end date: the amount at maturity keeps earning the non-term rate.
    Returns (result dict, status) with status "early", "maturity" or "after".
    """
    if pick < end:
        return simple_interest(amount, nonterm_rate, years_between(start, pick)), "early"
    if pick == end:
        return maturity, "maturity"
    grown = simple_interest(maturity["total"], nonterm_rate, years_between(end, pick))
    return build_result(amount, grown["total"]), "after"


def fmt_date(d: date) -> str:
    return d.strftime("%d %b %Y")


def fmt(value: float, currency: str) -> str:
    if currency in NO_DECIMALS:
        return f"{value:,.0f} {CURRENCIES[currency]}"  # e.g. 263,000,000 ₫
    return f"{CURRENCIES[currency]}{value:,.2f}"


# ----------------------------------------------------------------- styling

CSS = f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');

html, body, [class*="css"], .stApp {{ font-family: 'Inter', sans-serif; }}

.stApp {{
  background:
    radial-gradient(1200px 500px at 10% -10%, rgba(124,92,255,.18), transparent 60%),
    radial-gradient(900px 400px at 100% 0%, rgba(34,211,166,.12), transparent 60%),
    {INK};
}}
[data-testid="stHeader"] {{ background: transparent; }}
.block-container {{ padding-top: 2rem; max-width: 1200px; }}

/* Top bar */
.topbar {{ display:flex; align-items:center; justify-content:space-between; margin-bottom: 2.2rem; }}
.brand {{ display:flex; align-items:center; gap:.6rem; font-weight:800; font-size:1.15rem; color:{TEXT}; }}
.logo {{
  width:34px; height:34px; border-radius:10px; display:grid; place-items:center;
  background: linear-gradient(135deg, {VIOLET}, {MINT}); color:{INK}; font-weight:900;
}}
.pill {{
  font-size:.78rem; color:{MINT}; border:1px solid rgba(34,211,166,.35);
  background: rgba(34,211,166,.08); padding:.3rem .75rem; border-radius:999px;
}}

/* Hero */
.hero h1 {{
  font-size: clamp(2rem, 4vw, 3rem); line-height:1.1; font-weight:800; margin:0 0 .6rem;
  color:{TEXT}; letter-spacing:-.02em;
}}
.hero h1 span {{
  background: linear-gradient(90deg, {MINT}, {VIOLET});
  -webkit-background-clip: text; background-clip: text; color: transparent;
}}
.hero p {{ color:{MUTED}; font-size:1.05rem; margin:0 0 2rem; max-width: 640px; }}

/* Bordered containers = cards */
[data-testid="stVerticalBlockBorderWrapper"] {{
  background: rgba(18,26,47,.75); border:1px solid {BORDER} !important;
  border-radius: 18px !important; backdrop-filter: blur(6px);
}}
.card-title {{ color:{TEXT}; font-weight:700; font-size:1.05rem; margin: .2rem 0 .8rem; }}

/* Result card */
.result {{
  border-radius: 20px; padding: 1.6rem 1.8rem; margin-bottom: 1rem;
  background: linear-gradient(135deg, {VIOLET} 0%, #4F46E5 45%, #0EA5A4 100%);
  box-shadow: 0 20px 50px -20px rgba(124,92,255,.6);
}}
.result .label {{ color: rgba(255,255,255,.8); font-size:.9rem; font-weight:500; text-transform:uppercase; letter-spacing:.08em; }}
.result .amount {{ color:#fff; font-size: clamp(2.2rem, 5vw, 3.2rem); font-weight:800; letter-spacing:-.02em; margin:.2rem 0 .4rem; }}
.result .sub {{ color: rgba(255,255,255,.9); font-size:.95rem; }}
.result .dates {{ color: rgba(255,255,255,.85); font-size:.9rem; margin-top:.7rem; }}
.result .badge {{
  display:inline-block; background: rgba(255,255,255,.18); color:#fff; font-weight:600;
  padding:.2rem .6rem; border-radius:999px; margin-right:.4rem;
}}

/* KPI tiles */
.kpis {{ display:grid; grid-template-columns: repeat(4, 1fr); gap:.75rem; margin-bottom: 1rem; }}
@media (max-width: 900px) {{ .kpis {{ grid-template-columns: repeat(2, 1fr); }} }}
.kpi {{ background:{CARD}; border:1px solid {BORDER}; border-radius:16px; padding:1rem 1.1rem; }}
.kpi .k {{ color:{MUTED}; font-size:.8rem; margin-bottom:.35rem; }}
.kpi .v {{ color:{TEXT}; font-size:1.15rem; font-weight:700; font-variant-numeric: tabular-nums; }}
.kpi .v.gain {{ color:{MINT}; }}
.kpi .v.neg {{ color:#F87171; }}

/* Comparison */
.compare {{ display:grid; grid-template-columns: 1fr 1fr; gap:.75rem; margin:.5rem 0 1rem; }}
.cmp {{ background:{CARD}; border:1px solid {BORDER}; border-radius:16px; padding:1.1rem; }}
.cmp.best {{ border-color: {MINT}; box-shadow: 0 0 0 1px {MINT} inset; }}
.cmp .t {{ color:{MUTED}; font-size:.85rem; }}
.cmp .v {{ color:{TEXT}; font-size:1.4rem; font-weight:800; margin:.25rem 0; }}
.cmp .d {{ color:{MINT}; font-size:.85rem; font-weight:600; }}
.note {{ color:{MUTED}; font-size:.9rem; }}
.note b {{ color:{MINT}; }}
.note b.neg {{ color:#F87171; }}

/* Tabs */
button[data-baseweb="tab"] {{ font-weight:600; }}

.footer {{ color:{MUTED}; text-align:center; font-size:.8rem; margin-top:2.5rem; }}
</style>
"""


def html(markup: str) -> None:
    st.markdown(markup, unsafe_allow_html=True)


# ------------------------------------------------------------------------ UI

def main() -> None:
    st.set_page_config(page_title="Savings Interest Calculator", page_icon="💰", layout="wide")
    html(CSS)

    html("""
    <div class="topbar">
      <div class="brand"><div class="logo">%</div>SaveCalc</div>
      <div class="pill">● Live calculation</div>
    </div>
    <div class="hero">
      <h1>Watch your savings <span>grow</span>.</h1>
      <p>Enter your deposit, term and rate to see exactly how much you will receive
      at maturity, with simple or compound interest.</p>
    </div>
    """)

    left, right = st.columns([1, 1.45], gap="large")

    # ---------------------------------------------------------------- inputs
    with left:
        with st.container(border=True):
            html('<div class="card-title">Your deposit</div>')

            c1, c2 = st.columns([1.5, 1])
            currency = c2.selectbox("Currency", list(CURRENCIES))
            amount = c1.number_input("Amount deposited", min_value=0.01, value=10000.0, step=100.0, format="%.2f")

            today = date.today()
            start = st.date_input("Deposit date", value=today, format="DD/MM/YYYY",
                                  min_value=date(1970, 1, 1), max_value=add_months(today, 600))

            term_mode = st.radio("Set the term by", ["Duration", "Withdrawal date"], horizontal=True)
            if term_mode == "Duration":
                c3, c4 = st.columns([1.5, 1])
                term = c3.number_input("Term", min_value=1, max_value=1200, value=5, step=1)
                unit = c4.selectbox("Unit", ["years", "months"])
                years = term / 12 if unit == "months" else float(term)
                end = add_months(start, term if unit == "months" else term * 12)
                term_label = f"{term} {unit if term != 1 else unit.rstrip('s')}"
                st.caption(f"Withdrawal date: **{fmt_date(end)}**")
            else:
                end = st.date_input("Withdrawal date", value=add_months(start, 60), format="DD/MM/YYYY",
                                    min_value=start + timedelta(days=1), max_value=start + timedelta(days=36500))
                years = years_between(start, end)
                days = (end - start).days
                term_label = f"{days:,} days"
                st.caption(f"Term: **{days:,} days** ({years:.2f} years, Actual/365)")

            # Rate: slider + typed box, kept in sync
            if "rate_input" not in st.session_state:
                st.session_state.rate_input = 3.5
                st.session_state.rate_slider = 3.5

            def rate_from_slider():
                st.session_state.rate_input = st.session_state.rate_slider

            def rate_from_input():
                st.session_state.rate_slider = min(st.session_state.rate_input, SLIDER_MAX)

            st.markdown("**Fixed-term interest rate (% / year)**")
            r1, r2 = st.columns([1.5, 1], vertical_alignment="center")
            r1.slider("Rate slider", min_value=0.0, max_value=SLIDER_MAX, step=0.05, format="%.2f%%",
                      key="rate_slider", on_change=rate_from_slider, label_visibility="collapsed")
            r2.number_input("Rate", min_value=0.0, max_value=100.0, step=0.05, format="%.2f",
                            key="rate_input", on_change=rate_from_input, label_visibility="collapsed")
            rate = st.session_state.rate_input

            nonterm_rate = st.number_input(
                "Non-term interest rate (% / year)", min_value=0.0, max_value=100.0, value=0.2, step=0.05, format="%.2f",
                help="Rate the bank pays if you withdraw before the end of the term (instead of the fixed-term rate), "
                     "and on money left in the account after the term ends.",
            )

            interest_type = st.radio("Interest type", ["Compound", "Simple"], horizontal=True)
            periods = 12
            if interest_type == "Compound":
                freq = st.selectbox("Compounding frequency", list(COMPOUNDING), index=3)
                periods = COMPOUNDING[freq]
            else:
                freq = None

    # --------------------------------------------------------------- results
    with right:
        try:
            result = calculate(amount, years, rate, interest_type, periods)
        except ValueError as err:
            st.error(str(err))
            return

        apy = effective_annual_rate(rate, interest_type, periods)
        mode_label = f"{interest_type} · {freq.lower()}" if freq else interest_type
        # Withdrawing the day before the end of term = whole period paid at the non-term rate
        early, _ = amount_on(end - timedelta(days=1), start, end, amount, result, nonterm_rate) \
            if (end - start).days > 1 else (result, None)

        html(f"""
        <div class="result">
          <div class="label">You will receive</div>
          <div class="amount">{fmt(result['total'], currency)}</div>
          <div class="sub"><span class="badge">+{fmt(result['interest'], currency)}</span>
          interest after {term_label} · {mode_label}</div>
          <div class="dates">📅 {fmt_date(start)} &nbsp;→&nbsp; {fmt_date(end)}</div>
        </div>
        <div class="kpis">
          <div class="kpi"><div class="k">Amount deposited</div><div class="v">{fmt(result['principal'], currency)}</div></div>
          <div class="kpi"><div class="k">Interest earned</div><div class="v gain">+{fmt(result['interest'], currency)}</div></div>
          <div class="kpi"><div class="k">If withdrawn before term</div><div class="v neg">{fmt(early['total'], currency)}</div></div>
          <div class="kpi"><div class="k">Effective yield (APY)</div><div class="v">{apy:.2f}%</div></div>
        </div>
        """)

        tab_growth, tab_dates, tab_compare, tab_table = st.tabs(
            ["📈 Growth", "📅 Withdraw on…", "⚖️ Simple vs Compound", "📋 Schedule"]
        )

        with tab_dates:
            html('<div class="note">Pick any withdrawal date to see how much you would receive on that day.</div>')
            pick = st.date_input("Withdraw on", value=end, format="DD/MM/YYYY",
                                 min_value=start + timedelta(days=1), max_value=start + timedelta(days=36500))
            at_pick, status = amount_on(pick, start, end, amount, result, nonterm_rate)
            diff = at_pick["total"] - result["total"]
            if status == "early":
                rule = (f"⚠️ <b class='neg'>Early withdrawal</b>: you lose the fixed-term rate ({rate:.2f}%). "
                        f"The bank pays the non-term rate ({nonterm_rate:.2f}%) for {(pick - start).days:,} days.")
            elif status == "after":
                rule = (f"Term ended on {fmt_date(end)}. The amount at maturity then earns the non-term rate "
                        f"({nonterm_rate:.2f}%) for {(pick - end).days:,} more days.")
            else:
                rule = f"✅ End of term: you get the full fixed-term rate ({rate:.2f}%)."
            if pick == end:
                diff_text = "This is your planned withdrawal date."
            elif diff < 0:
                diff_text = f"<b class='neg'>−{fmt(-diff, currency)}</b> compared with withdrawing on {fmt_date(end)}."
            else:
                diff_text = f"<b>+{fmt(diff, currency)}</b> compared with withdrawing on {fmt_date(end)}."
            html(f"""
            <div class="compare">
              <div class="cmp best"><div class="t">If you withdraw on {fmt_date(pick)}</div>
                <div class="v">{fmt(at_pick['total'], currency)}</div>
                <div class="d">+{fmt(at_pick['interest'], currency)} interest · {(pick - start).days:,} days</div></div>
              <div class="cmp"><div class="t">Planned · {fmt_date(end)}</div>
                <div class="v">{fmt(result['total'], currency)}</div>
                <div class="d">+{fmt(result['interest'], currency)} interest</div></div>
            </div>
            <div class="note">{rule}<br>{diff_text}</div>
            """)

            st.markdown("**Quick view: amount by withdrawal date**")
            milestones = []
            dates = [(add_months(start, m), label) for m, label in
                     [(1, "1 month"), (3, "3 months"), (6, "6 months"), (12, "1 year"),
                      (24, "2 years"), (36, "3 years"), (60, "5 years"), (120, "10 years")]]
            if end not in [d for d, _ in dates]:
                dates.append((end, "End of term"))
            for d, label in sorted(dates):
                res, st_ = amount_on(d, start, end, amount, result, nonterm_rate)
                milestones.append({
                    "Withdrawal date": fmt_date(d),
                    "After": label,
                    "Rate applied": {"early": f"Non-term {nonterm_rate:.2f}%",
                                     "maturity": f"Fixed-term {rate:.2f}%",
                                     "after": f"Fixed-term, then non-term {nonterm_rate:.2f}%"}[st_],
                    "You receive": fmt(res["total"], currency),
                    "Interest": fmt(res["interest"], currency),
                })
            st.dataframe(pd.DataFrame(milestones), hide_index=True, width="stretch")

        with tab_growth:
            data = growth_curve(amount, years, rate, interest_type, periods)
            chart = (
                alt.Chart(data)
                .mark_area(opacity=0.85, interpolate="monotone")
                .encode(
                    x=alt.X("Year:Q", title="Years", axis=alt.Axis(grid=False, tickMinStep=1)),
                    y=alt.Y("Value:Q", stack=True, title=None, axis=alt.Axis(format="~s", gridColor=BORDER)),
                    color=alt.Color(
                        "Part:N",
                        scale=alt.Scale(domain=["Deposit", "Interest"], range=[VIOLET, MINT]),
                        legend=alt.Legend(orient="top", title=None),
                    ),
                    order=alt.Order("Part:N", sort="ascending"),
                    tooltip=[alt.Tooltip("Year:Q", format=".2f"), "Part:N", alt.Tooltip("Value:Q", format=",.2f")],
                )
                .properties(height=320, background="transparent")
                .configure_view(strokeWidth=0)
                .configure_axis(labelColor=MUTED, titleColor=MUTED, domainColor=BORDER, tickColor=BORDER)
                .configure_legend(labelColor=TEXT)
            )
            st.altair_chart(chart, width="stretch")

        with tab_compare:
            simple = calculate(amount, years, rate, "Simple")
            compound = calculate(amount, years, rate, "Compound", periods if interest_type == "Compound" else 12)
            extra = compound["total"] - simple["total"]
            best_c = "best" if extra > 0 else ""
            html(f"""
            <div class="compare">
              <div class="cmp"><div class="t">Simple interest</div>
                <div class="v">{fmt(simple['total'], currency)}</div>
                <div class="d">+{fmt(simple['interest'], currency)}</div></div>
              <div class="cmp {best_c}"><div class="t">Compound interest{" · " + freq.lower() if freq else " · monthly"}</div>
                <div class="v">{fmt(compound['total'], currency)}</div>
                <div class="d">+{fmt(compound['interest'], currency)}</div></div>
            </div>
            <div class="note">Compounding earns you <b>{fmt(extra, currency)}</b> more over {term_label},
            because interest is added to your balance and then earns interest itself.</div>
            """)

        with tab_table:
            schedule = yearly_schedule(amount, years, rate, interest_type, periods)
            for r in schedule:
                r["Date"] = end if r["Year"] == round(years, 2) else add_months(start, int(r["Year"]) * 12)
            table = pd.DataFrame(
                [{"Year": r["Year"], "Date": fmt_date(r["Date"]), "Interest": fmt(r["Interest"], currency),
                  "Balance": fmt(r["Balance"], currency)} for r in schedule]
            )
            st.dataframe(table, hide_index=True, width="stretch")
            st.download_button(
                "⬇ Download CSV",
                pd.DataFrame(schedule).to_csv(index=False).encode(),
                file_name="savings_schedule.csv",
                mime="text/csv",
            )

    html('<div class="footer">Estimates only, before tax and fees. Not financial advice.</div>')


if __name__ == "__main__":
    main()
