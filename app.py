"""
Savings Interest Calculator — Streamlit app.

Run locally:
    pip install streamlit
    streamlit run app.py
"""

import calendar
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

PAYOUTS = {"At end of term": "end", "Monthly": "monthly", "Upfront (at deposit)": "upfront"}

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
RED = "#F87171"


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


def add_months(d: date, months: int) -> date:
    """Same day N months later (31 Jan + 1 month = 28/29 Feb)."""
    y, m = divmod(d.month - 1 + months, 12)
    year, month = d.year + y, m + 1
    return date(year, month, min(d.day, calendar.monthrange(year, month)[1]))


def years_between(start: date, end: date) -> float:
    """Day count Actual/365: exact number of days divided by 365."""
    return (end - start).days / 365


def monthly_payments(start: date, end: date, amount: float, rate: float) -> list:
    """
    Interest paid out every month: P × r / 12 on each monthly anniversary.
    If the term does not end on an anniversary, the last few days are paid on
    the end date (P × r × days / 365).
    """
    payment = round_money(amount * rate / 100 / 12)
    out, k = [], 1
    while add_months(start, k) <= end:
        out.append((add_months(start, k), payment))
        k += 1
    last = add_months(start, k - 1)
    stub_days = (end - last).days
    if stub_days > 0:
        out.append((end, round_money(amount * rate / 100 * stub_days / 365)))
    return out


def amount_on(pick: date, start: date, end: date, amount: float, maturity: dict,
              nonterm_rate: float, base_after: float):
    """
    Total you receive (interest already paid to you included) if you withdraw on `pick`:
      - before the end of the term: the fixed-term rate is lost, the bank pays the
        non-term rate (simple interest, Actual/365) on the deposit;
      - on the end date: the fixed-term result;
      - after the end date: `base_after` keeps earning the non-term rate.
    Returns (result dict, status) with status "early", "maturity" or "after".
    """
    if pick < end:
        return simple_interest(amount, nonterm_rate, years_between(start, pick)), "early"
    if pick == end:
        return maturity, "maturity"
    extra = simple_interest(base_after, nonterm_rate, years_between(end, pick))["interest"]
    return build_result(amount, maturity["total"] + extra), "after"


def interest_curve(start: date, end: date, years: float, amount: float, rate: float,
                   interest_type: str, periods: int, payout: str, payments: list, result: dict) -> pd.DataFrame:
    """Interest over time, for the chart."""
    if payout == "end":
        total_days = (end - start).days
        n = max(2, min(total_days, 150))
        points = []
        for i in range(n + 1):
            f = i / n
            d = start + timedelta(days=round(total_days * f))
            value = 0.0 if i == 0 else calculate(amount, years * f, rate, interest_type, periods)["interest"]
            points.append((d, value))
    elif payout == "monthly":
        points, cum = [(start, 0.0)], 0.0
        for d, p in payments:
            cum = round_money(cum + p)
            points.append((d, cum))
    else:  # upfront: all interest on day one
        points = [(start, result["interest"]), (end, result["interest"])]
    df = pd.DataFrame(points, columns=["Date", "Interest"])
    df["Date"] = pd.to_datetime(df["Date"])
    df["Balance"] = amount + df["Interest"]
    return df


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
.kpi .v.neg {{ color:{RED}; }}

/* Comparison */
.compare {{ display:grid; grid-template-columns: 1fr 1fr; gap:.75rem; margin:.5rem 0 1rem; }}
.cmp {{ background:{CARD}; border:1px solid {BORDER}; border-radius:16px; padding:1.1rem; }}
.cmp.best {{ border-color: {MINT}; box-shadow: 0 0 0 1px {MINT} inset; }}
.cmp .t {{ color:{MUTED}; font-size:.85rem; }}
.cmp .v {{ color:{TEXT}; font-size:1.4rem; font-weight:800; margin:.25rem 0; }}
.cmp .d {{ color:{MINT}; font-size:.85rem; font-weight:600; }}
.note {{ color:{MUTED}; font-size:.9rem; }}
.note b {{ color:{MINT}; }}
.note b.neg {{ color:{RED}; }}

/* Chart header */
.chart-head {{ display:flex; justify-content:space-between; align-items:flex-end; margin:.4rem 0 .2rem; }}
.chart-head .big {{ color:{MINT}; font-size:1.6rem; font-weight:800; }}
.chart-head .small {{ color:{MUTED}; font-size:.85rem; }}

/* Tabs */
button[data-baseweb="tab"] {{ font-weight:600; }}

.footer {{ color:{MUTED}; text-align:center; font-size:.8rem; margin-top:2.5rem; }}
</style>
"""


def html(markup: str) -> None:
    st.markdown(markup, unsafe_allow_html=True)


def growth_chart(df: pd.DataFrame, view: str, payout: str, currency: str) -> alt.LayerChart:
    """Gradient area chart with hover tooltip and a label on the final value."""
    field = "Interest" if view == "Interest" else "Balance"
    df = df.copy()
    df["Label"] = df[field].map(lambda v: fmt(v, currency))

    lo, hi = float(df[field].min()), float(df[field].max())
    if field == "Interest":
        y_scale = alt.Scale(domain=[0, hi * 1.12 if hi > 0 else 1])
    else:
        # Zoom on the balance so even a small amount of interest is clearly visible
        span = (hi - lo) or max(hi * 0.01, 1)
        y_scale = alt.Scale(domain=[lo - span * 0.25, hi + span * 0.12], nice=False)
    spread = hi - (lo if field == "Balance" else 0)
    y_format = "~s" if hi >= 1_000_000 else (",.0f" if spread >= 20 else ",.2f")
    interpolate = "monotone" if payout == "end" else "step-after"
    base = alt.Chart(df).encode(
        x=alt.X("Date:T", title=None, axis=alt.Axis(format="%d %b %y", grid=False, labelAngle=0, tickCount=6)),
        y=alt.Y(f"{field}:Q", title=None, scale=y_scale, stack=None,
                axis=alt.Axis(format=y_format, gridColor=BORDER, tickCount=5)),
    )
    gradient = alt.Gradient(
        gradient="linear", x1=1, x2=1, y1=0, y2=1,
        stops=[alt.GradientStop(color="rgba(34,211,166,0.55)", offset=0),
               alt.GradientStop(color="rgba(34,211,166,0.02)", offset=1)],
    )
    area = base.mark_area(line={"color": MINT, "strokeWidth": 3}, color=gradient,
                          interpolate=interpolate, clip=True)

    hover = alt.selection_point(fields=["Date"], nearest=True, on="pointerover", empty=False)
    dots = base.mark_circle(size=90, color=MINT, stroke=INK, strokeWidth=2).encode(
        opacity=alt.condition(hover, alt.value(1), alt.value(0)),
        tooltip=[alt.Tooltip("Date:T", title="Date", format="%d %b %Y"), alt.Tooltip("Label:N", title=field)],
    ).add_params(hover)
    rule = base.mark_rule(color=MUTED, strokeDash=[4, 4]).encode(
        opacity=alt.condition(hover, alt.value(0.8), alt.value(0)),
    )

    last = alt.Chart(df.tail(1)).encode(x="Date:T", y=f"{field}:Q")
    end_dot = last.mark_circle(size=140, color=MINT, stroke="#fff", strokeWidth=2)
    end_label = last.mark_text(align="right", dx=-10, dy=-16, fontSize=14, fontWeight="bold",
                               color=TEXT).encode(text="Label:N")

    return (
        alt.layer(area, rule, dots, end_dot, end_label)
        .properties(height=340, background="transparent", padding={"left": 5, "right": 15, "top": 25, "bottom": 5})
        .configure_view(strokeWidth=0)
        .configure_axis(labelColor=MUTED, domainColor=BORDER, tickColor=BORDER, labelFontSize=12)
    )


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

            payout_label = st.radio("Receive interest", list(PAYOUTS), horizontal=True,
                                    help="Monthly and upfront interest is paid out to you, so it does not compound.")
            payout = PAYOUTS[payout_label]

            periods = 12
            freq = None
            if payout == "end":
                interest_type = st.radio("Interest type", ["Compound", "Simple"], horizontal=True)
                if interest_type == "Compound":
                    freq = st.selectbox("Compounding frequency", list(COMPOUNDING), index=3)
                    periods = COMPOUNDING[freq]
            else:
                interest_type = "Simple"
                st.caption("Interest is paid out to you, so it is calculated as **simple interest**.")

    # --------------------------------------------------------------- results
    with right:
        try:
            validate(amount, rate, years)
            payments = []
            if payout == "monthly":
                payments = monthly_payments(start, end, amount, rate)
                result = build_result(amount, amount + sum(p for _, p in payments))
            else:
                result = calculate(amount, years, rate, interest_type, periods)
        except ValueError as err:
            st.error(str(err))
            return

        # After the end date, what keeps earning the non-term rate:
        # the whole balance if interest stayed in the account, otherwise only the deposit.
        base_after = result["total"] if payout == "end" else amount
        apy = effective_annual_rate(rate, interest_type, periods)
        mode_label = f"{interest_type} · {freq.lower()}" if freq else interest_type
        # Withdrawing the day before the end of term = whole period paid at the non-term rate
        early, _ = amount_on(end - timedelta(days=1), start, end, amount, result, nonterm_rate, base_after) \
            if (end - start).days > 1 else (result, None)

        if payout == "monthly":
            regular = payments[0][1] if payments else 0
            sub = (f"<span class='badge'>{fmt(regular, currency)} / month</span>"
                   f"{len(payments)} interest payments · deposit returned on {fmt_date(end)}")
            tile4 = ("Monthly payment", fmt(regular, currency))
        elif payout == "upfront":
            sub = (f"<span class='badge'>+{fmt(result['interest'], currency)}</span>"
                   f"paid on {fmt_date(start)} · deposit returned on {fmt_date(end)}")
            tile4 = ("Paid on deposit day", fmt(result["interest"], currency))
        else:
            sub = (f"<span class='badge'>+{fmt(result['interest'], currency)}</span>"
                   f"interest after {term_label} · {mode_label}")
            tile4 = ("Effective yield (APY)", f"{apy:.2f}%")

        html(f"""
        <div class="result">
          <div class="label">You will receive in total</div>
          <div class="amount">{fmt(result['total'], currency)}</div>
          <div class="sub">{sub}</div>
          <div class="dates">📅 {fmt_date(start)} &nbsp;→&nbsp; {fmt_date(end)} · Interest paid: {payout_label.lower()}</div>
        </div>
        <div class="kpis">
          <div class="kpi"><div class="k">Amount deposited</div><div class="v">{fmt(result['principal'], currency)}</div></div>
          <div class="kpi"><div class="k">Interest earned</div><div class="v gain">+{fmt(result['interest'], currency)}</div></div>
          <div class="kpi"><div class="k">If withdrawn before term</div><div class="v neg">{fmt(early['total'], currency)}</div></div>
          <div class="kpi"><div class="k">{tile4[0]}</div><div class="v">{tile4[1]}</div></div>
        </div>
        """)

        tab_growth, tab_dates, tab_compare, tab_table = st.tabs(
            ["📈 Growth", "📅 Withdraw on…", "⚖️ Simple vs Compound", "📋 Schedule"]
        )

        # ------------------------------------------------------------ chart
        with tab_growth:
            view = st.segmented_control("Chart view", ["Interest", "Total balance"], default="Interest",
                                        label_visibility="collapsed") or "Interest"
            curve = interest_curve(start, end, years, amount, rate, interest_type, periods, payout, payments, result)
            caption = {"end": "Interest earned so far", "monthly": "Interest paid to you so far",
                       "upfront": "Interest paid to you on day one"}[payout]
            headline = result["interest"] if view == "Interest" else result["total"]
            html(f"""
            <div class="chart-head">
              <div><div class="small">{caption if view == "Interest" else "Deposit + interest"}</div>
                   <div class="big">{"+" if view == "Interest" else ""}{fmt(headline, currency)}</div></div>
              <div class="small">by {fmt_date(end)}</div>
            </div>
            """)
            st.altair_chart(growth_chart(curve, view, payout, currency), width="stretch")

        # ----------------------------------------------------- withdraw on…
        with tab_dates:
            html('<div class="note">Pick any withdrawal date to see how much you would receive on that day.</div>')
            pick = st.date_input("Withdraw on", value=end, format="DD/MM/YYYY",
                                 min_value=start + timedelta(days=1), max_value=start + timedelta(days=36500))
            at_pick, status = amount_on(pick, start, end, amount, result, nonterm_rate, base_after)
            diff = at_pick["total"] - result["total"]
            if status == "early":
                rule = (f"⚠️ <b class='neg'>Early withdrawal</b>: you lose the fixed-term rate ({rate:.2f}%). "
                        f"The bank pays the non-term rate ({nonterm_rate:.2f}%) for {(pick - start).days:,} days.")
                if payout != "end":
                    rule += " Interest already paid to you is deducted from the deposit you get back."
            elif status == "after":
                rule = (f"Term ended on {fmt_date(end)}. "
                        f"{'The amount at maturity' if payout == 'end' else 'Your deposit'} then earns the non-term "
                        f"rate ({nonterm_rate:.2f}%) for {(pick - end).days:,} more days.")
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
                res, st_ = amount_on(d, start, end, amount, result, nonterm_rate, base_after)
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

        # --------------------------------------------- simple vs compound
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
            because interest is added to your balance and then earns interest itself.
            Compounding only applies when interest is received at the end of the term.</div>
            """)

        # ---------------------------------------------------------- schedule
        with tab_table:
            if payout == "end":
                schedule = []
                year = 1
                while True:
                    t = min(year, years)
                    res = calculate(amount, t, rate, interest_type, periods)
                    d = end if t >= years else add_months(start, year * 12)
                    schedule.append({"Date": fmt_date(d), "Year": round(t, 2),
                                     "Interest": res["interest"], "Balance": res["total"]})
                    if t >= years:
                        break
                    year += 1
                table = [{**r, "Interest": fmt(r["Interest"], currency), "Balance": fmt(r["Balance"], currency)}
                         for r in schedule]
            else:
                flows = payments if payout == "monthly" else [(start, result["interest"])]
                schedule, cum = [], 0.0
                for d, p in flows:
                    cum = round_money(cum + p)
                    schedule.append({"Date": fmt_date(d), "Description": "Interest payment",
                                     "Amount": p, "Received so far": cum})
                schedule.append({"Date": fmt_date(end), "Description": "Deposit returned",
                                 "Amount": amount, "Received so far": round_money(cum + amount)})
                table = [{**r, "Amount": fmt(r["Amount"], currency),
                          "Received so far": fmt(r["Received so far"], currency)} for r in schedule]
            st.dataframe(pd.DataFrame(table), hide_index=True, width="stretch")
            st.download_button(
                "⬇ Download CSV",
                pd.DataFrame(schedule).to_csv(index=False).encode(),
                file_name="savings_schedule.csv",
                mime="text/csv",
            )

    html('<div class="footer">Estimates only, before tax and fees. Not financial advice.</div>')


if __name__ == "__main__":
    main()
