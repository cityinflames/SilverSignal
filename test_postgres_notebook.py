"""Integration tests run against a disposable PostgreSQL service, never production."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import pandas as pd
import psycopg

from forecast_notebook import update_notebook
from postgres_notebook import PostgresBook

URL = os.getenv("SILVERSIGNAL_TEST_POSTGRES_URL")


@unittest.skipUnless(URL, "Disposable PostgreSQL service not configured")
class PostgresLedgerTests(unittest.TestCase):
    def setUp(self):
        # Refuse destructive test setup outside the dedicated local CI database.
        from urllib.parse import urlsplit
        uri = urlsplit(URL)
        self.assertEqual(uri.hostname, "localhost")
        self.assertEqual(uri.path, "/silversignal_test")
        with psycopg.connect(URL) as db:
            db.execute("DROP TABLE IF EXISTS silversignal_forecasts, silversignal_migrations")
        self.directory = TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.path = Path(self.directory.name) / "forecasts.sqlite3"
        self.days = pd.bdate_range("2025-03-03", periods=8)
        self.prices = pd.DataFrame({"Date": self.days, "Close": [20.,21.,22.,23.,24.,19.,33.,15.]})

    def result(self, n, prob=.8):
        return SimpleNamespace(historic=self.prices.iloc[:n], last_date=self.days[n-1],
            horizon=5, last_price=float(self.prices.Close.iloc[n-1]), predicted_price=24.,
            probability_up=prob, baseline_probability_up=.4)

    def test_migrate_reopen_settle_and_isolate(self):
        now = pd.Timestamp("2025-03-04", tz="America/New_York")
        update_notebook(self.path, self.result(1), "10y", now)
        book = PostgresBook(self.path, "SI=F", URL)
        self.assertEqual(len(book.read()), 1)
        book.update(self.result(1, .1), "10y", now)
        self.path.unlink()
        book = PostgresBook(self.path, "SI=F", URL)
        self.assertEqual(book.read().iloc[0].model_up, .8)
        book.update(self.result(8), "10y", pd.Timestamp("2025-03-13", tz="America/New_York"))
        row = book.read().iloc[-1]
        self.assertEqual((row.target, row.actual, row.model_up), ("2025-03-10", 19., .8))
        self.assertAlmostEqual(row.model_up_brier, .64)
        self.prices.loc[5, "Close"] = 50.
        book.update(self.result(8), "10y", pd.Timestamp("2025-05-01", tz="America/New_York"))
        self.assertEqual(book.read().iloc[-1].actual, 19.)
        for symbol in ("GC=F", "HG=F", "XEL", "HE"):
            other = PostgresBook(self.path, symbol, URL)
            self.assertTrue(other.read().empty)
            other.update(self.result(1), "10y", now)
            self.assertEqual(len(other.read()), 1)
        self.assertEqual(len(book.read()), 2)

    def test_dashboard_connected_and_outage_no_local_fallback(self):
        from streamlit.testing.v1 import AppTest
        from test_engine import synthetic_prices
        import streamlit as st
        prices = synthetic_prices(850)
        today = pd.Timestamp.now(tz="America/New_York").tz_localize(None).normalize()
        prices["Date"] = pd.bdate_range(end=today-pd.Timedelta(days=1), periods=len(prices))
        with patch.dict(os.environ, {"SILVERSIGNAL_DATABASE_URL": URL}), patch("forecast_notebook.notebook_path", return_value=self.path), patch("market_data.fetch_silver_futures", return_value=prices):
            st.cache_data.clear()
            app = AppTest.from_file(str(Path(__file__).with_name("app.py")), default_timeout=90).run()
            self.assertFalse(app.exception)
            self.assertTrue(any("Ledger connected: PostgreSQL" in c.value for c in app.caption))
            self.assertFalse(self.path.exists())
            app.sidebar.radio[0].set_value("Forecast notebook").run()
            self.assertFalse(app.exception)
            self.assertEqual(len(app.dataframe[0].value), 1)
            with patch("postgres_notebook.psycopg.connect", side_effect=psycopg.OperationalError("secret-error-marker")):
                app.sidebar.radio[0].set_value("Dashboard").run()
                self.assertFalse(app.exception)
                self.assertTrue(any("No fallback storage" in w.value for w in app.warning))
                self.assertFalse(any("secret-error-marker" in w.value for w in app.warning))
                self.assertFalse(self.path.exists())
