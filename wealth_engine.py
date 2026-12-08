"""Historical contribution comparisons and hypothetical constant-return scenarios."""
from math import isfinite
import pandas as pd

ASSETS = {
    "SLV": "Silver ETF (SLV)", "GLD": "Gold ETF (GLD)",
    "SPY": "S&P 500 ETF (SPY)", "XEL": "Xcel Energy (XEL)",
    "HE": "Hawaiian Electric (HE)",
}
REQUIRED = ["Close", "Adj Close", "Dividends"]


def validate_history(history):
    if not set(REQUIRED).issubset(history.columns) or history.empty:
        raise ValueError("Complete close, adjusted close and dividend history is required.")
    rows = history[REQUIRED].copy()
    if not isinstance(rows.index, pd.DatetimeIndex) or rows.index.hasnans:
        raise ValueError("Invalid trading dates.")
    if rows.index.tz is not None:
        rows.index = rows.index.tz_localize(None)
    rows.index = rows.index.normalize()
    rows = rows.sort_index()
    if not rows.index.is_unique:
        raise ValueError("Duplicate trading dates.")
    rows = rows.apply(pd.to_numeric, errors="coerce")
    if not rows.apply(lambda c: c.map(isfinite)).all().all():
        raise ValueError("Incomplete price or dividend history.")
    if (rows[REQUIRED[:2]] <= 0).any().any() or (rows.Dividends < 0).any():
        raise ValueError("Invalid price or dividend history.")
    return rows


def shared_dates(histories):
    if not histories:
        raise ValueError("Select at least one investment.")
    calendar = None
    for rows in histories.values():
        dates = validate_history(rows).index
        calendar = dates if calendar is None else calendar.intersection(dates)
    if calendar.empty:
        raise ValueError("The selected investments have no common trading dates.")
    return calendar.sort_values()


def compare(histories, start, end, amount=50., monthly=True, reinvest=True,
            withdrawal=0., withdrawal_date=None):
    """All assets receive identical contributions at identical observed closing dates."""
    if not isfinite(amount) or amount <= 0:
        raise ValueError("Enter a positive contribution.")
    rows_by_symbol = {symbol: validate_history(rows) for symbol, rows in histories.items()}
    calendar = shared_dates(rows_by_symbol)
    start, end = pd.Timestamp(start), pd.Timestamp(end)
    if start > end or start < calendar[0] or end > calendar[-1]:
        raise ValueError("Choose dates within the shared trading history.")
    calendar = calendar[(calendar >= start) & (calendar <= end)]
    if calendar.empty:
        raise ValueError("No shared trading closes in this period.")
    if not isfinite(withdrawal) or withdrawal < 0:
        raise ValueError("Enter a nonnegative withdrawal.")
    if withdrawal:
        requested = pd.Timestamp(withdrawal_date)
        if not start <= requested <= calendar[-1]:
            raise ValueError("Choose a withdrawal date with a shared trading close by the end date.")
        day = calendar[calendar.searchsorted(requested)]
    schedule = [start]
    if monthly:
        count = (end.year - start.year)*12 + end.month - start.month
        schedule = [start + pd.DateOffset(months=i) for i in range(count+1)]
    deposits = pd.Series(0., index=calendar)
    for deposit_date in schedule:
        i = calendar.searchsorted(deposit_date)
        if i < len(calendar):
            deposits.iloc[i] += amount
    contributed = deposits.cumsum()
    curves = pd.DataFrame({"Contributed": contributed})
    summary = []
    for symbol, full in rows_by_symbol.items():
        rows = full.loc[calendar[0]:calendar[-1]]
        purchases = deposits.reindex(rows.index, fill_value=0.)
        shares = (purchases / rows.Close).cumsum()
        cash = (shares.shift(fill_value=0)*rows.Dividends).cumsum()
        market_value = shares*rows.Close
        total_return = (purchases/rows["Adj Close"]).cumsum()*rows["Adj Close"]
        value = total_return if reinvest else market_value+cash
        untouched = float(value.iloc[-1])
        taken = 0.
        if withdrawal:
            taken = min(withdrawal, float(value.loc[day]))
            if reinvest:
                future_prices = rows.loc[day:, "Adj Close"]
                reduction = taken * (future_prices / future_prices.iloc[0])
            else:
                cash_used = min(taken, float(cash.loc[day]))
                sold = (taken - cash_used) / rows.Close.loc[day]
                later_dividends = rows.Dividends.loc[day:].cumsum() - rows.Dividends.loc[day]
                reduction = cash_used + sold * (rows.Close.loc[day:] + later_dividends)
            value = value.copy()
            value.loc[day:] = (value.loc[day:] - reduction).clip(lower=0.)
        curves[symbol] = value.reindex(calendar)
        final = float(value.iloc[-1])
        adjusted = rows["Adj Close"]
        drawdown = float((adjusted/adjusted.cummax()-1).min())
        summary.append({"Asset": symbol, "Contributed": float(contributed.iloc[-1]),
                        "Ending value": final, "Gain/loss": final+taken-float(contributed.iloc[-1]),
                        "Return on contributions": (final+taken)/float(contributed.iloc[-1])-1,
                        "Asset max drawdown": drawdown,
                        "Cash dividends (no DRIP)": float(cash.iloc[-1]),
                        "Reinvested ending value": float(total_return.iloc[-1])})
        if withdrawal:
            summary[-1].update({"Withdrawal date": day.date(), "Cash withdrawn": taken,
                                "Without withdrawal": untouched,
                                "Growth forgone": untouched - final - taken})
    return curves, pd.DataFrame(summary).set_index("Asset")


def project(monthly, years, annual_return, initial=0., inflation=0.,
            withdrawal=0., withdrawal_month=None):
    """End-of-month contributions; effective annual rate, constant nominal returns."""
    if not all(isfinite(x) for x in (monthly, years, annual_return, initial, inflation)):
        raise ValueError("Enter finite assumptions.")
    if monthly < 0 or initial < 0 or years < 1 or int(years) != years or annual_return <= -100 or inflation <= -100:
        raise ValueError("Invalid scenario assumptions.")
    if not isfinite(withdrawal) or withdrawal < 0:
        raise ValueError("Enter a nonnegative withdrawal.")
    if withdrawal and withdrawal_month not in range(1, int(years)*12+1):
        raise ValueError("Choose a withdrawal month within the projection.")
    factor = (1+annual_return/100)**(1/12)
    value = float(initial)
    records = [(0, value, value, value)]
    untouched = value
    taken = 0.
    comparisons = [(0., value, 0.)]
    for month in range(1, int(years)*12+1):
        value = value*factor+monthly
        if withdrawal:
            untouched = untouched*factor+monthly
            if month == withdrawal_month:
                taken = min(withdrawal, value)
                value -= taken
        if month % 12 == 0:
            year = month//12
            records.append((year, initial+monthly*month, value, value/(1+inflation/100)**year))
            if withdrawal:
                comparisons.append((taken, untouched, untouched-value-taken))
    result = pd.DataFrame(records, columns=["Year", "Contributed", "Ending value", "Today's dollars"]).set_index("Year")
    if withdrawal:
        result[["Cash withdrawn", "Without withdrawal", "Growth forgone"]] = comparisons
    return result
