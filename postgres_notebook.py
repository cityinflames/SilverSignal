"""Durable PostgreSQL ledger; never silently falls back to SQLite."""
from contextlib import closing, contextmanager
from dataclasses import dataclass, field
from pathlib import Path
import sqlite3
from urllib.parse import urlsplit

import pandas as pd
import psycopg

from forecast_notebook import MODEL, score_rows, settlement_updates

COLUMNS = ("origin", "horizon", "history", "model", "saved_utc", "origin_price",
           "projected_price", "model_up", "baseline_up", "target", "actual")
COLS = ", ".join(COLUMNS)
INSERT = f"""INSERT INTO silversignal_forecasts (symbol, {COLS})
    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
    ON CONFLICT (symbol, origin, horizon, history, model) DO NOTHING"""
SCHEMA = """CREATE TABLE IF NOT EXISTS silversignal_forecasts (
    symbol TEXT NOT NULL, origin TEXT NOT NULL, horizon INTEGER NOT NULL,
    history TEXT NOT NULL, model TEXT NOT NULL, saved_utc TEXT NOT NULL,
    origin_price DOUBLE PRECISION, projected_price DOUBLE PRECISION,
    model_up DOUBLE PRECISION, baseline_up DOUBLE PRECISION,
    target TEXT, actual DOUBLE PRECISION,
    PRIMARY KEY(symbol, origin, horizon, history, model))"""


@dataclass(frozen=True)
class PostgresBook:
    path: Path
    symbol: str
    url: str = field(repr=False)

    @contextmanager
    def transaction(self):
        uri = urlsplit(self.url)
        if uri.scheme not in ("postgres", "postgresql") or not uri.hostname:
            raise ValueError("Invalid PostgreSQL connection configuration")
        with psycopg.connect(self.url, connect_timeout=10, prepare_threshold=None) as db:
            # Transaction lock serializes initialization, migration and writes.
            db.execute("SELECT pg_advisory_xact_lock(182749351)")
            db.execute(SCHEMA)
            db.execute("""CREATE TABLE IF NOT EXISTS silversignal_migrations
                          (symbol TEXT PRIMARY KEY)""")
            if self.path.is_file() and not db.execute(
                    "SELECT 1 FROM silversignal_migrations WHERE symbol=%s",
                    (self.symbol,)).fetchone():
                with closing(sqlite3.connect(self.path.resolve().as_uri() + "?mode=ro",
                                             uri=True, timeout=10)) as old:
                    records = old.execute(f"SELECT {COLS} FROM forecasts").fetchall()
                if records:
                    with db.cursor() as cur:
                        cur.executemany(INSERT, [(self.symbol, *row) for row in records])
                db.execute("INSERT INTO silversignal_migrations (symbol) VALUES (%s)",
                           (self.symbol,))
            yield db

    def read(self):
        with self.transaction() as db:
            records = db.execute(f"""SELECT {COLS} FROM silversignal_forecasts
                WHERE symbol=%s ORDER BY origin DESC, horizon, history""",
                (self.symbol,)).fetchall()
        return score_rows(pd.DataFrame.from_records(records, columns=COLUMNS))

    def update(self, result, history, now):
        market_day = now.tz_convert("America/New_York").date()
        prices = result.historic.set_index("Date")["Close"]
        age = (market_day - result.last_date.date()).days
        with self.transaction() as db:
            pending = db.execute("""SELECT origin, horizon, history, model, saved_utc, origin_price
                FROM silversignal_forecasts WHERE symbol=%s AND target IS NULL""",
                (self.symbol,)).fetchall()
            for origin, horizon, hist, model, saved, original in pending:
                for _, target, actual in settlement_updates(
                        [(None, origin, horizon, saved, original)], prices, market_day):
                    db.execute("""UPDATE silversignal_forecasts SET target=%s, actual=%s
                        WHERE symbol=%s AND origin=%s AND horizon=%s AND history=%s
                        AND model=%s AND target IS NULL""",
                        (target, actual, self.symbol, origin, horizon, hist, model))
            if 1 <= age <= 4:
                db.execute(INSERT, (self.symbol, result.last_date.date().isoformat(),
                    result.horizon, history, MODEL, now.tz_convert("UTC").isoformat(),
                    float(result.last_price), float(result.predicted_price), float(result.probability_up),
                    float(result.baseline_probability_up), None, None))
        return 1 <= age <= 4
