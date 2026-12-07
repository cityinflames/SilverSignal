"""Small, explicitly bounded historical dividend scanner."""
import pandas as pd
import streamlit as st
from dividend_engine import UNIVERSES, candidates, screen
from wealth_engine import validate_history
import wealth_state as ws


@st.cache_data(ttl=86400, show_spinner=False)
def max_history(symbol):
    import yfinance as yf
    rows = yf.Ticker(symbol).history(period="max", interval="1d", auto_adjust=False,
                                    actions=True, timeout=15, raise_errors=True)
    return validate_history(rows)


def show_discovery():
    st.subheader("Dividend Discovery")
    st.caption("Find historical dividend-paying investments with results similar to Xcel Energy.")
    periods = [10,25,50]
    years = st.radio("Historical period", periods, horizontal=True, format_func=lambda n: f"{n} years",
                     index=periods.index(ws.widget_default("wb_disc_years",ws.number("disc_years",10,10,50,True) if ws.raw("disc_years") in ("10","25","50") else 10)), key="wb_disc_years")
    monthly = st.number_input("Monthly investment ($)", min_value=1., max_value=1000000., step=5., key="wb_disc_monthly",
                              value=ws.widget_default("wb_disc_monthly",ws.number("disc_monthly",50.,1.,1000000.)))
    universes = list(UNIVERSES)
    universe = st.selectbox("Search universe", universes, key="wb_disc_universe",
                            index=universes.index(ws.widget_default("wb_disc_universe",ws.choice("disc_universe",universes,universes[0]))))
    custom = st.text_input("Add stock tickers (optional)", placeholder="PG, KO, AWR", max_chars=100, key="wb_disc_custom",
                           value=ws.widget_default("wb_disc_custom",ws.raw("disc_custom")[:100]))
    ws.save(disc_years=years, disc_monthly=monthly, disc_universe=universe, disc_custom=custom)
    current_inputs = (years, monthly, universe, custom)
    if st.session_state.get("dividend_result_inputs") != current_inputs:
        st.session_state.pop("dividend_results", None)
    submit = st.button("Search dividend stocks", use_container_width=True)
    st.caption("Search inputs are restored after reload. Press Search to rerun a restored search with current data.")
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
        st.session_state["dividend_result_inputs"] = current_inputs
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
    lines = ["SilverSignal — Dividend Discovery", f"{years} years | ${monthly:,.2f}/month | dividends reinvested",
             f"Actual dates: {first:%Y-%m-%d} to {last:%Y-%m-%d}",
             f"Total contributed: ${contributed:,.2f} | {len(table)} of {total} symbols comparable", ""]
    for _, row in table.iterrows():
        lines.append(f"{row['Ticker']}: ${row['Ending value']:,.2f}; ${row['Difference vs XEL']:+,.2f} vs XEL")
    if excluded:
        lines.append("Excluded: " + "; ".join(f"{s}: {r}" for s,r in excluded.items()))
    ws.share_summary("\n".join(lines), "silversignal_dividends.txt")
    if excluded:
        with st.expander(f"Not comparable ({len(excluded)})"):
            st.dataframe(pd.DataFrame([{"Ticker":s,"Reason":r} for s,r in excluded.items()]), hide_index=True)
    st.caption("Sorted by closest historical ending value to XEL, not a buy ranking. Dividends reinvested using Yahoo adjusted closes. Exact same purchase dates and ending date; no backfilled or pre-listing prices. Dividend years paid counts full intervening calendar years with a recorded payment, not consecutive increases. Candidate stocks must have a recorded dividend in the most recent 12 months; XEL and SPY are benchmarks. SPY is excluded if its actual history does not cover the period. Excludes taxes, trading fees and inflation. Today's surviving candidates are not the full historical market; past performance does not establish future returns.")
