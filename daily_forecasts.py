"""Record first-issued live forecasts without launching Streamlit."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory

import pandas as pd

from forecast_engine import forecast
from market_data import FUTURES_SYMBOLS, fetch_daily_closes
from postgres_notebook import PostgresBook

SYMBOLS = (*FUTURES_SYMBOLS.values(), "XEL", "HE")
HORIZONS = (5, 10, 20, 60)
HISTORY = "10y"


def utc_now():
    return pd.Timestamp.now(tz="UTC")


def run(database_url, clock=utc_now, emit=print):
    """Return nonzero if any instrument/horizon fails; continue with others."""
    if not database_url or not database_url.strip():
        emit("Missing SILVERSIGNAL_DATABASE_URL; no forecasts recorded.")
        return 1
    failures = 0
    eligible = 0
    # The runner must not migrate or create local ledgers.
    with TemporaryDirectory() as folder:
        for symbol in SYMBOLS:
            try:
                cutoff = clock().tz_convert("America/New_York").date()
                prices = fetch_daily_closes(symbol, HISTORY)
                prices = prices.loc[prices["Date"].dt.date < cutoff].copy()
                if prices.empty:
                    raise ValueError("No completed observations")
                book = PostgresBook(Path(folder) / "unused.sqlite3", symbol, database_url)
            except Exception as exc:
                emit(f"{symbol}: data preparation failed ({type(exc).__name__}).")
                failures += 1
                continue
            for horizon in HORIZONS:
                try:
                    result = forecast(prices, horizon)
                    # Timestamp the actual issue, not the scheduled start.
                    now = clock()
                    recorded = book.update(result, HISTORY, now)
                    if recorded:
                        eligible += 1
                        emit(f"{symbol} {horizon} sessions {result.last_date:%Y-%m-%d}: ledger confirmed (first issue retained).")
                    else:
                        emit(f"{symbol} {horizon} sessions: stale observation; no new issue.")
                        failures += 1
                except Exception as exc:
                    # Never print exception contents, connection strings, or environment.
                    emit(f"{symbol} {horizon} sessions: failed ({type(exc).__name__}).")
                    failures += 1
    emit(f"Finished: {eligible} eligible ledger confirmations; {failures} failures. Confirmations include existing first issues.")
    return int(failures > 0)


if __name__ == "__main__":
    raise SystemExit(run(os.environ.get("SILVERSIGNAL_DATABASE_URL")))
