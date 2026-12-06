"""Import genuine silver futures history or user-supplied daily silver prices."""
from __future__ import annotations

import io

import pandas as pd
from forecast_engine import clean_prices, DataError

FUTURES_SYMBOLS = {"Silver": "SI=F", "Gold": "GC=F", "Copper": "HG=F"}


def fetch_silver_futures(period: str = "10y") -> pd.DataFrame:
    return fetch_metal_futures("Silver", period)


def fetch_metal_futures(metal: str, period: str) -> pd.DataFrame:
    return fetch_daily_closes(FUTURES_SYMBOLS[metal], period)


def fetch_daily_closes(symbol: str, period: str) -> pd.DataFrame:
    if period not in ("5y", "10y", "max"):
        raise DataError("Unsupported history period.")
    try:
        import yfinance as yf
    except ImportError as exc:
        raise DataError("Install requirements.txt to enable Yahoo Finance downloading.") from exc
    try:
        df = yf.Ticker(symbol).history(
            period=period, interval="1d", auto_adjust=False, actions=False,
            timeout=20, raise_errors=True,
        )
    except Exception as exc:
        raise DataError(f"Yahoo Finance could not return {symbol} data. Check the connection or upload a CSV. ") from exc
    if df is None or df.empty or "Close" not in df.columns:
        raise DataError(f"Yahoo Finance returned no valid {symbol} close prices. Try again later or use CSV.")
    dates = pd.to_datetime(df.index).tz_localize(None).normalize()
    return clean_prices(pd.DataFrame({"Date": dates, "Close": df["Close"].to_numpy()}))


def load_csv(uploaded_bytes: bytes) -> pd.DataFrame:
    if len(uploaded_bytes) > 8_000_000:
        raise DataError("CSV exceeds 8MB. Please upload a smaller daily-price file.")
    try:
        raw = pd.read_csv(io.BytesIO(uploaded_bytes), encoding="utf-8-sig")
    except (ValueError, UnicodeDecodeError, pd.errors.ParserError) as exc:
        raise DataError("Cannot read that CSV. Use a UTF-8 file with Date and Close columns.") from exc
    return clean_prices(raw)
