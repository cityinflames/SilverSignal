"""Read-only Wealth Builder workspace. No forecasts or trades are written here."""
import pandas as pd
import streamlit as st
from wealth_engine import ASSETS, compare, project, shared_dates, validate_history
import wealth_state as ws


@st.cache_data(ttl=3600, show_spinner=False)
def investment_history(symbol):
    from xel_history import fetch_history
    rows = validate_history(fetch_history(symbol))
    today = pd.Timestamp.now(tz="America/New_York").tz_localize(None).normalize()
    return rows.loc[rows.index < today]


def withdrawal_amount(scope):
    key = scope + "_withdraw"
    enabled = st.toggle("Take a one-time withdrawal", key="wb_" + key,
                        value=ws.widget_default("wb_" + key, ws.raw(key, "0") == "1"))
    ws.save(**{key: int(enabled)})
    if not enabled:
        return 0.
    name = key + "_amount"
    amount = st.number_input("Withdrawal requested ($)", min_value=0.01, max_value=10000000.,
                             value=ws.widget_default("wb_" + name, ws.number(name, 2000., .01, 10000000.)),
                             key="wb_" + name)
    ws.save(**{name: amount})
    st.caption("Cash withdrawn is capped at the available balance. Scheduled deposits continue. "
               "Growth forgone compares leaving the money invested with taking the cash. "
               "A negative figure means the withdrawal avoided a loss.")
    return amount


def show_history():
    st.subheader("What If I'd Started?")
    st.caption("Compare identical contributions using actual historical fund and stock prices, not futures contracts.")
    saved_assets = list(dict.fromkeys(s for s in ws.raw("assets", ",".join(ASSETS)).split(",") if s in ASSETS))
    chosen = st.multiselect("Investments to compare", list(ASSETS),
                            default=ws.widget_default("wb_assets", saved_assets),
                            key="wb_assets", format_func=ASSETS.get)
    ws.save(assets=",".join(chosen))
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
    options = list(presets)
    # Available presets depend on the chosen assets and their history.
    preset_key = "wb_preset_" + "|".join(options)
    saved_preset = ws.raw("preset", "Custom")
    if saved_preset not in options:
        st.warning("The saved starting preset is unavailable for these investments; using Custom.")
    preset = st.selectbox("Starting point", options, key=preset_key,
                          index=options.index(ws.widget_default(preset_key, ws.choice("preset", options, "Custom"))))
    lower, upper = first.date(), last.date()
    default_start = presets[preset].date()
    requested_start = ws.date_value("start", default_start) if saved_preset == preset or saved_preset not in options else default_start
    requested_end = ws.date_value("end", upper)
    if not lower <= requested_start <= upper or not lower <= requested_end <= upper:
        st.warning("A saved date is outside the available shared history. Dates are limited to the available range.")
    start_key = f"wb_start_{','.join(chosen)}_{preset}_{lower}_{upper}"
    end_key = f"wb_end_{','.join(chosen)}_{lower}_{upper}"
    start = st.date_input("Start date", ws.widget_default(start_key, max(lower,min(upper,requested_start))),
                          min_value=lower, max_value=upper, key=start_key)
    end = st.date_input("End date", ws.widget_default(end_key, max(lower,min(upper,requested_end))),
                        min_value=lower, max_value=upper, key=end_key)
    schedule_options = ["Monthly", "One time"]
    schedule = st.radio("Contribution schedule", schedule_options, horizontal=True, key="wb_schedule",
                        index=schedule_options.index(ws.widget_default("wb_schedule", ws.choice("schedule", schedule_options, "Monthly"))))
    monthly = schedule == "Monthly"
    default_amount = 50. if monthly else 1000.
    amount_key = f"wb_amount_{monthly}"
    saved_amount = ws.number("amount", default_amount, 1., 1000000.) if ws.raw("schedule", "Monthly") == schedule else default_amount
    amount = st.number_input("Contribution ($)", min_value=1., max_value=1000000.,
                             value=ws.widget_default(amount_key, saved_amount), step=5., key=amount_key)
    reinvest = st.toggle("Reinvest dividends", value=ws.widget_default("wb_reinvest", ws.raw("reinvest","1") != "0"), key="wb_reinvest")
    ws.save(preset=preset, start=start.isoformat(), end=end.isoformat(), schedule=schedule,
            amount=amount, reinvest=int(reinvest))
    withdrawal = withdrawal_amount("history")
    day = None
    if withdrawal and start <= end:
        saved_day = ws.date_value("withdraw_date", end)
        key = f"wb_withdraw_date_{start}_{end}"
        day = st.date_input("Withdrawal date", ws.widget_default(key, max(start, min(end, saved_day))),
                            min_value=start, max_value=end, key=key)
        ws.save(withdraw_date=day.isoformat())
        st.caption("Uses the first shared trading close on or after this date, after any same-day dividend and deposit. "
                   "Available cash dividends are withdrawn first.")
    try:
        curves, summary = compare(histories, start, end, amount, monthly, reinvest, withdrawal, day)
    except ValueError as exc:
        st.error(str(exc))
        return
    st.metric("Total contributed per investment", f"${curves.Contributed.iloc[-1]:,.2f}")
    st.caption(f"First common purchase {curves.index[0]:%b %d, %Y}; valued {curves.index[-1]:%b %d, %Y}.")
    st.line_chart(curves.rename(columns=ASSETS), y_label="Account value ($)")
    if withdrawal:
        summary = summary.drop(columns=["Cash dividends (no DRIP)", "Reinvested ending value"])
        st.caption("Ending value is the balance still invested. Gain/loss includes the cash taken home.")
    table = summary.rename(index=ASSETS)
    st.dataframe(table.style.format({"Contributed":"${:,.2f}", "Ending value":"${:,.2f}",
        "Cash withdrawn":"${:,.2f}", "Without withdrawal":"${:,.2f}", "Growth forgone":"${:,.2f}",
        "Gain/loss":"${:,.2f}", "Return on contributions":"{:+.1%}",
        "Asset max drawdown":"{:.1%}", "Cash dividends (no DRIP)":"${:,.2f}",
        "Reinvested ending value":"${:,.2f}"}))
    st.download_button("Export comparison CSV", summary.to_csv(), "wealth_comparison.csv", "text/csv")
    lines = ["SilverSignal — Historical investment comparison",
             f"Requested dates: {start} to {end}",
             f"Actual purchase/valuation: {curves.index[0]:%Y-%m-%d} to {curves.index[-1]:%Y-%m-%d}",
             f"{schedule}: ${amount:,.2f} | Dividends: {'reinvested' if reinvest else 'held as cash'}",
             f"Total contributed per investment: ${curves.Contributed.iloc[-1]:,.2f}", ""]
    for symbol, result in summary.iterrows():
        lines.append(f"{ASSETS[symbol]}: ${result['Ending value']:,.2f} ending value; ${result['Gain/loss']:+,.2f} gain/loss")
        if withdrawal:
            lines.append(f"Requested ${withdrawal:,.2f}; withdrew ${result['Cash withdrawn']:,.2f} on "
                         f"{result['Withdrawal date']}; without withdrawal ${result['Without withdrawal']:,.2f}; "
                         f"growth forgone ${result['Growth forgone']:,.2f}.")
    lines.append("Historical data; excludes taxes, fees and inflation.")
    ws.share_summary("\n".join(lines), "silversignal_comparison.txt")
    with st.expander("Available historical data"):
        st.dataframe(pd.DataFrame([{"Asset": ASSETS[s], "First available": h.index[0].date(),
                                   "Last available": h.index[-1].date()} for s,h in histories.items()]), hide_index=True)
    st.caption("Drawdown measures the underlying dividend-adjusted asset, not the balance with new contributions. Cash dividends are the counterfactual without reinvestment. Return on contributions is not annualized. Assumes fractional shares at shared observed closes, rolls monthly dates forward, excludes taxes, transaction fees and inflation; fund expenses are reflected in historical fund prices. History starts no earlier than 2000 and depends on the provider and fund inception. These are selected assets, not a survivorship-free universe.")


def show_future():
    st.subheader("What If I Start Today?")
    st.caption("Hypothetical scenarios, not predictions or promised returns. Enter your own assumptions.")
    monthly = st.number_input("Monthly contribution ($)", min_value=0., max_value=1000000., step=5., key="wb_future_monthly",
                              value=ws.widget_default("wb_future_monthly", ws.number("future_monthly",50.,0.,1000000.)))
    initial = st.number_input("Starting balance ($)", min_value=0., max_value=10000000., step=100., key="wb_future_initial",
                              value=ws.widget_default("wb_future_initial", ws.number("future_initial",0.,0.,10000000.)))
    years = st.slider("Years invested", 1, 50, ws.widget_default("wb_future_years",ws.number("future_years",20,1,50,True)), key="wb_future_years")
    inflation = st.number_input("Assumed annual inflation (%)", min_value=0., max_value=20., step=.5, key="wb_future_inflation",
                                value=ws.widget_default("wb_future_inflation",ws.number("future_inflation",2.5,0.,20.)))
    withdrawal = withdrawal_amount("future")
    month = None
    if withdrawal:
        limit = 12 * years
        key = f"wb_withdraw_month_{limit}"
        month = st.number_input("Withdrawal month (120 = end of year 10)", min_value=1, max_value=limit,
                                value=ws.widget_default(key, ws.number("withdraw_month", min(120, limit), 1, limit, True)),
                                key=key)
        ws.save(withdraw_month=month)
        st.caption("Withdrawal occurs after that month's contribution.")
    cols = st.columns(3)
    scenarios = {}
    rates = {}
    for col, name, default in zip(cols, ["Lower", "Middle", "Higher"], [3., 7., 10.]):
        with col:
            rate_key = "future_" + name.lower()
            rate = st.number_input(f"{name} annual return (%)", min_value=-90., max_value=50., step=.5, key="wb_"+rate_key,
                                   value=ws.widget_default("wb_"+rate_key, ws.number(rate_key,default,-90.,50.)))
            rates[rate_key] = rate
            result = project(monthly, years, rate, initial, inflation, withdrawal, month)
            scenarios[name] = result
            st.metric(f"{name} ending value", f"${result.iloc[-1]['Ending value']:,.0f}")
    ws.save(future_monthly=monthly, future_initial=initial, future_years=years, future_inflation=inflation, **rates)
    graph = pd.DataFrame({name: rows["Ending value"] for name, rows in scenarios.items()})
    graph["Contributed"] = next(iter(scenarios.values()))["Contributed"]
    st.line_chart(graph, y_label="Nominal dollars")
    table = pd.DataFrame({name: rows.iloc[-1] for name, rows in scenarios.items()}).T
    table["Investment growth"] = table["Ending value"]-table["Contributed"]
    if withdrawal:
        table["Investment growth"] += table["Cash withdrawn"]
    st.dataframe(table.style.format("${:,.2f}"))
    st.caption("Effective annual return compounded monthly; contributions at each month-end. Today's dollars discount ending value by assumed inflation. No taxes or fees. Constant rates do not model market volatility, losses along the way or dividend uncertainty.")


def show_wealth_builder():
    st.title("Wealth Builder")
    st.caption("Your settings are saved in the browser address as you make changes. Bookmark it to return to this scenario.")
    modes = ["What If I'd Started?", "What If I Start Today?", "Dividend Discovery"]
    mode = st.radio("Explore", modes, horizontal=True, key="wb_mode",
                    index=modes.index(ws.widget_default("wb_mode",ws.choice("mode",modes,modes[0]))))
    ws.save(mode=mode)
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
