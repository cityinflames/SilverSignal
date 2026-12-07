"""Read-only Wealth Builder workspace. No forecasts or trades are written here."""
import pandas as pd
import streamlit as st
from wealth_engine import ASSETS, compare, project, shared_dates, validate_history


@st.cache_data(ttl=3600, show_spinner=False)
def investment_history(symbol):
    from xel_history import fetch_history
    rows = validate_history(fetch_history(symbol))
    today = pd.Timestamp.now(tz="America/New_York").tz_localize(None).normalize()
    return rows.loc[rows.index < today]


def show_history():
    st.subheader("What If I'd Started?")
    st.caption("Compare identical contributions using actual historical fund and stock prices, not futures contracts.")
    chosen = st.multiselect("Investments to compare", list(ASSETS), default=list(ASSETS), format_func=ASSETS.get)
    if not chosen:
        st.info("Select at least one investment.")
        return
    if st.button("Refresh investment prices"):
        investment_history.clear()
        from xel_history import fetch_history
        fetch_history.clear()
    histories, missing = {}, []
    with st.spinner("Loading historical prices and dividends…"):
        for symbol in chosen:
            try:
                histories[symbol] = investment_history(symbol)
                if histories[symbol].empty:
                    raise ValueError("Empty history")
            except Exception:
                missing.append(symbol)
    if missing:
        st.error("History unavailable for: " + ", ".join(missing) + ". Retry or explicitly remove unavailable investments.")
        return
    try:
        calendar = shared_dates(histories)
    except ValueError as exc:
        st.error(str(exc))
        return
    first, last = calendar[0], calendar[-1]
    st.caption(f"Shared history: {first:%b %d, %Y} – {last:%b %d, %Y}. Select fewer assets to unlock earlier dates.")
    presets = {"Custom": max(first, last-pd.DateOffset(years=10))}
    for label, day in [("Before the 2000 dot-com crash", "2000-03-01"),
                       ("Before the 2008 financial crisis", "2007-10-01"),
                       ("Before the COVID crash", "2020-02-01")]:
        if first <= pd.Timestamp(day) < last:
            presets[label] = pd.Timestamp(day)
    preset = st.selectbox("Starting point", list(presets))
    start = st.date_input("Start date", presets[preset].date(), min_value=first.date(), max_value=last.date(),
                          key=f"wealth_start_{','.join(chosen)}_{preset}")
    end = st.date_input("End date", last.date(), min_value=first.date(), max_value=last.date(),
                        key=f"wealth_end_{','.join(chosen)}")
    monthly = st.radio("Contribution schedule", ["Monthly", "One time"], horizontal=True) == "Monthly"
    amount = st.number_input("Contribution ($)", min_value=1., max_value=1000000.,
                             value=50. if monthly else 1000., step=5., key=f"wealth_amount_{monthly}")
    reinvest = st.toggle("Reinvest dividends", value=True)
    try:
        curves, summary = compare(histories, start, end, amount, monthly, reinvest)
    except ValueError as exc:
        st.error(str(exc))
        return
    st.metric("Total contributed per investment", f"${curves.Contributed.iloc[-1]:,.2f}")
    st.caption(f"First common purchase {curves.index[0]:%b %d, %Y}; valued {curves.index[-1]:%b %d, %Y}.")
    st.line_chart(curves.rename(columns=ASSETS), y_label="Account value ($)")
    table = summary.rename(index=ASSETS)
    st.dataframe(table.style.format({"Contributed":"${:,.2f}", "Ending value":"${:,.2f}",
        "Gain/loss":"${:,.2f}", "Return on contributions":"{:+.1%}",
        "Asset max drawdown":"{:.1%}", "Cash dividends (no DRIP)":"${:,.2f}",
        "Reinvested ending value":"${:,.2f}"}))
    st.download_button("Export comparison CSV", summary.to_csv(), "wealth_comparison.csv", "text/csv")
    with st.expander("Available historical data"):
        st.dataframe(pd.DataFrame([{"Asset": ASSETS[s], "First available": h.index[0].date(),
                                   "Last available": h.index[-1].date()} for s,h in histories.items()]), hide_index=True)
    st.caption("Drawdown measures the underlying dividend-adjusted asset, not the balance with new contributions. Cash dividends are the counterfactual without reinvestment. Return on contributions is not annualized. Assumes fractional shares at shared observed closes, rolls monthly dates forward, excludes taxes, transaction fees and inflation; fund expenses are reflected in historical fund prices. History starts no earlier than 2000 and depends on the provider and fund inception. These are selected assets, not a survivorship-free universe.")


def show_future():
    st.subheader("What If I Start Today?")
    st.caption("Hypothetical scenarios, not predictions or promised returns. Enter your own assumptions.")
    monthly = st.number_input("Monthly contribution ($)", min_value=0., max_value=1000000., value=50., step=5.)
    initial = st.number_input("Starting balance ($)", min_value=0., max_value=10000000., value=0., step=100.)
    years = st.slider("Years invested", 1, 50, 20)
    inflation = st.number_input("Assumed annual inflation (%)", min_value=0., max_value=20., value=2.5, step=.5)
    cols = st.columns(3)
    scenarios = {}
    for col, name, default in zip(cols, ["Lower", "Middle", "Higher"], [3., 7., 10.]):
        with col:
            rate = st.number_input(f"{name} annual return (%)", min_value=-90., max_value=50., value=default, step=.5)
            result = project(monthly, years, rate, initial, inflation)
            scenarios[name] = result
            st.metric(f"{name} ending value", f"${result.iloc[-1]['Ending value']:,.0f}")
    graph = pd.DataFrame({name: rows["Ending value"] for name, rows in scenarios.items()})
    graph["Contributed"] = next(iter(scenarios.values()))["Contributed"]
    st.line_chart(graph, y_label="Nominal dollars")
    table = pd.DataFrame({name: rows.iloc[-1] for name, rows in scenarios.items()}).T
    table["Investment growth"] = table["Ending value"]-table["Contributed"]
    st.dataframe(table.style.format("${:,.2f}"))
    st.caption("Effective annual return compounded monthly; contributions at each month-end. Today's dollars discount ending value by assumed inflation. No taxes or fees. Constant rates do not model market volatility, losses along the way or dividend uncertainty.")


def show_wealth_builder():
    st.title("Wealth Builder")
    mode = st.radio("Explore", ["What If I'd Started?", "What If I Start Today?", "Dividend Discovery"], horizontal=True)
    if mode == "What If I'd Started?":
        show_history()
    elif mode == "What If I Start Today?":
        show_future()
    else:
        from dividend_discovery import show_discovery
        show_discovery()
    with st.expander("Other investment research tools"):
        st.caption("Independent websites for cross-checking results; their assumptions and available data may differ.")
        st.link_button("Portfolio Visualizer", "https://www.portfoliovisualizer.com/backtest-portfolio")
        st.link_button("Testfolio", "https://testfol.io/")
        st.link_button("TenYears", "https://tenyears.app/")
