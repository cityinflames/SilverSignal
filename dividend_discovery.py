"""Small, explicitly bounded historical dividend scanner."""
import pandas as pd
import streamlit as st
from dividend_engine import UNIVERSES, candidates, screen
from wealth_engine import validate_history


@st.cache_data(ttl=86400, show_spinner=False)
def max_history(symbol):
    import yfinance as yf
    rows = yf.Ticker(symbol).history(period="max", interval="1d", auto_adjust=False,
                                    actions=True, timeout=15, raise_errors=True)
    return validate_history(rows)


def show_discovery():
    st.subheader("Dividend Discovery")
    st.caption("Find historical dividend-paying investments with results similar to Xcel Energy.")
    with st.form("dividend_discovery"):
        years = st.radio("Historical period", [10,25,50], horizontal=True, format_func=lambda n: f"{n} years")
        monthly = st.number_input("Monthly investment ($)", min_value=1., max_value=1000000., value=50., step=5.)
        universe = st.selectbox("Search universe", list(UNIVERSES))
        custom = st.text_input("Add stock tickers (optional)", placeholder="PG, KO, AWR")
        submit = st.form_submit_button("Search dividend stocks", use_container_width=True)
    st.caption("Starter lists are curated candidates, not a complete market scan or certified Dividend Kings list. Up to five additional US tickers can be added.")
    if submit:
        st.session_state.pop("dividend_results", None)
        try:
            symbols = candidates(universe, custom)
        except ValueError as exc:
            st.error(str(exc))
            return
        histories, unavailable = {}, {}
        progress = st.progress(0, text="Loading historical prices…")
        for i, symbol in enumerate(symbols, 1):
            try:
                histories[symbol] = max_history(symbol)
            except Exception:
                unavailable[symbol] = "Price/dividend data unavailable"
            progress.progress(i/len(symbols), text=f"Checked {i}/{len(symbols)}: {symbol}")
        progress.empty()
        try:
            today = pd.Timestamp.now(tz="America/New_York").tz_localize(None).normalize()
            table, excluded, first, last, contributed = screen(histories, years, monthly, today)
        except ValueError as exc:
            st.error(str(exc))
            if unavailable:
                st.caption("Unavailable data: " + ", ".join(unavailable))
            return
        st.session_state["dividend_results"] = (table, unavailable | excluded, first, last, contributed, len(symbols), years, monthly)
    result = st.session_state.get("dividend_results")
    if result is None:
        return
    table, excluded, first, last, contributed, total, years, monthly = result
    st.caption(f"Last search: {years} years · ${monthly:,.2f}/month · {first:%b %d, %Y} – {last:%b %d, %Y}")
    st.metric("Total contributed per investment", f"${contributed:,.2f}")
    st.write(f"{len(table)} of {total} symbols comparable (including available benchmarks).")
    if not (~table.Benchmark).any():
        st.info("No candidate matched the requested period. Try a shorter period or additional tickers.")
    columns = ["Ticker", "Ending value", "Difference vs XEL", "Gain/loss", "Dividend years paid", "First available"]
    st.dataframe(table[columns].style.format({"Ending value":"${:,.2f}", "Difference vs XEL":"${:+,.2f}",
                                            "Gain/loss":"${:+,.2f}"}), hide_index=True)
    st.download_button("Export search results", table.to_csv(index=False), "dividend_discovery.csv", "text/csv")
    if excluded:
        with st.expander(f"Not comparable ({len(excluded)})"):
            st.dataframe(pd.DataFrame([{"Ticker":s,"Reason":r} for s,r in excluded.items()]), hide_index=True)
    st.caption("Sorted by closest historical ending value to XEL, not a buy ranking. Dividends reinvested using Yahoo adjusted closes. Exact same purchase dates and ending date; no backfilled or pre-listing prices. Dividend years paid counts full intervening calendar years with a recorded payment, not consecutive increases. Candidate stocks must have a recorded dividend in the most recent 12 months; XEL and SPY are benchmarks. SPY is excluded if its actual history does not cover the period. Excludes taxes, trading fees and inflation. Today's surviving candidates are not the full historical market; past performance does not establish future returns.")
