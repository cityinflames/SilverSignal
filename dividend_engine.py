"""Bounded dividend candidate screen, using fixed XEL purchase dates."""
from math import isfinite
import re
import pandas as pd
from wealth_engine import validate_history

UTILITIES = ("AWR", "NWN", "ED", "D", "DUK", "SO", "WEC", "HE")
LONG_HISTORY = ("AWR", "NWN", "PG", "KO", "JNJ", "CL", "PEP", "GPC", "EMR", "LOW")
UNIVERSES = {
    "All starter candidates": tuple(dict.fromkeys(UTILITIES + LONG_HISTORY)),
    "Utilities": UTILITIES,
    "Long dividend-history candidates": LONG_HISTORY,
    "Custom tickers only": (),
}
BENCHMARKS = ("XEL", "SPY")


def candidates(universe, custom=""):
    tickers = [x for x in re.split(r"[,;\s]+", custom.upper().strip()) if x]
    if len(tickers) > 5 or any(not re.fullmatch(r"[A-Z][A-Z0-9.\-]{0,9}", x) for x in tickers):
        raise ValueError("Enter up to five US ticker symbols, separated by commas.")
    return tuple(dict.fromkeys(BENCHMARKS + UNIVERSES[universe] + tuple(tickers)))


def screen(histories, years, monthly, as_of):
    """Return equal-deposit, dividend-adjusted ending values on XEL's exact dates."""
    if years not in (10, 25, 50) or not isfinite(monthly) or monthly <= 0:
        raise ValueError("Choose 10, 25 or 50 years and a positive contribution.")
    if "XEL" not in histories:
        raise ValueError("XEL benchmark history unavailable; cannot compare.")
    as_of = pd.Timestamp(as_of).normalize()
    xel = validate_history(histories["XEL"])
    xel = xel.loc[xel.index < as_of]
    if xel.empty or (as_of-xel.index[-1]).days > 7:
        raise ValueError("XEL benchmark has no recent completed price history.")
    end = xel.index[-1]
    start = end - pd.DateOffset(years=years)
    if xel.index[0] > start + pd.Timedelta(days=7):
        raise ValueError(f"XEL data starts {xel.index[0]:%Y-%m-%d}; a full {years}-year comparison is unavailable. Choose a shorter period.")
    # Include exactly 12 * years deposits, on first observed XEL close each month.
    months = pd.period_range(end.to_period("M")-years*12+1, end.to_period("M"), freq="M")
    desired = months.to_timestamp()
    ix = xel.index.searchsorted(desired)
    if (ix >= len(xel)).any():
        raise ValueError("Benchmark lacks a purchase month.")
    buy = xel.index[ix]
    if (buy.to_period("M") != months).any() or ((buy-desired).days > 7).any():
        raise ValueError("Benchmark has missing monthly purchase dates.")
    contributed = monthly * len(buy)
    records, excluded = [], {}
    for symbol, raw in histories.items():
        try:
            rows = validate_history(raw)
            rows = rows.loc[rows.index <= end]
            if rows.empty or rows.index[0] > buy[0] or end not in rows.index or not buy.isin(rows.index).all():
                raise ValueError("Insufficient matching purchase/end dates")
            if symbol not in BENCHMARKS and not (rows.loc[rows.index > end-pd.DateOffset(years=1), "Dividends"] > 0).any():
                raise ValueError("No dividend recorded in latest 12 months")
            price = rows["Adj Close"]
            value = float((monthly/price.loc[buy]).sum()*price.loc[end])
            # Only full calendar years strictly between first purchase and last observation.
            annual = rows.loc[(rows.index.year > buy[0].year) & (rows.index.year < end.year), "Dividends"]
            paid = int((annual.groupby(annual.index.year).sum()>0).sum())
            full_years = max(0, end.year-buy[0].year-1)
            records.append({"Ticker":symbol, "Ending value":value, "Gain/loss":value-contributed,
                            "Dividend years paid":f"{paid}/{full_years}", "First available":rows.index[0].date(),
                            "Benchmark":symbol in BENCHMARKS})
        except (ValueError, KeyError, TypeError) as exc:
            excluded[symbol] = str(exc)
    table = pd.DataFrame(records)
    if table.empty or "XEL" not in set(table.Ticker):
        raise ValueError("XEL comparison could not be calculated.")
    xel_value = float(table.loc[table.Ticker=="XEL", "Ending value"].iloc[0])
    table["Difference vs XEL"] = table["Ending value"]-xel_value
    table["Distance from XEL"] = table["Difference vs XEL"].abs()
    table = table.sort_values(["Distance from XEL","Ticker"]).drop(columns=["Distance from XEL"])
    return table.reset_index(drop=True), excluded, buy[0], end, contributed
