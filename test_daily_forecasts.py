"""Controlled feed and disposable database tests for scheduled issuance."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import pandas as pd
import psycopg

import daily_forecasts as daily
from postgres_notebook import PostgresBook
from test_engine import synthetic_prices

NOW = pd.Timestamp("2025-03-04T11:17:00Z")
URL = os.getenv("SILVERSIGNAL_TEST_POSTGRES_URL")


def fixture():
    prices = synthetic_prices(850)
    prices["Date"] = pd.bdate_range(end="2025-03-04", periods=len(prices))
    return prices


def model(prices, horizon):
    last = prices.iloc[-1]
    return SimpleNamespace(historic=prices, last_date=last.Date, horizon=horizon,
        last_price=float(last.Close), predicted_price=float(last.Close)*1.01,
        probability_up=.8, baseline_probability_up=.4)


class DailyRunnerTests(unittest.TestCase):
    def test_missing_secret_does_not_fetch_or_connect(self):
        with patch.object(daily, "fetch_daily_closes") as fetch, patch.object(daily, "PostgresBook") as book:
            self.assertEqual(daily.run("", clock=lambda: NOW, emit=lambda _: None), 1)
            fetch.assert_not_called()
            book.assert_not_called()

    def test_all_symbols_and_horizons_filter_partial_bar(self):
        prices = fixture()
        messages = []
        with patch.object(daily, "fetch_daily_closes", return_value=prices) as fetch, patch.object(daily, "forecast", side_effect=model) as fit, patch.object(daily, "PostgresBook") as book:
            book.return_value.update.return_value = True
            self.assertEqual(daily.run("test", clock=lambda: NOW, emit=messages.append), 0)
            self.assertEqual(fetch.call_count, 5)
            self.assertEqual(fit.call_count, 20)
            self.assertEqual(book.return_value.update.call_count, 20)
            self.assertEqual([c.args[1] for c in book.call_args_list], list(daily.SYMBOLS))
            for c in fit.call_args_list:
                self.assertEqual(c.args[0].Date.max(), pd.Timestamp("2025-03-03"))
            self.assertEqual([c.args[1] for c in fit.call_args_list], list(daily.HORIZONS)*5)

    def test_failure_does_not_stop_other_symbols_or_expose_secret(self):
        prices = fixture()
        messages = []
        def feed(symbol, history):
            if symbol == "SI=F":
                raise ValueError("secret-error-marker")
            return prices
        with patch.object(daily, "fetch_daily_closes", side_effect=feed), patch.object(daily, "forecast", side_effect=model), patch.object(daily, "PostgresBook") as book:
            book.return_value.update.return_value = True
            self.assertEqual(daily.run("test", clock=lambda: NOW, emit=messages.append), 1)
            self.assertEqual(book.return_value.update.call_count, 16)
        self.assertNotIn("secret-error-marker", " ".join(messages))

    def test_stale_and_database_failures_are_reported(self):
        with patch.object(daily, "fetch_daily_closes", return_value=fixture()), patch.object(daily, "forecast", side_effect=model), patch.object(daily, "PostgresBook") as book:
            book.return_value.update.return_value = False
            self.assertEqual(daily.run("test", clock=lambda: NOW, emit=lambda _: None), 1)
            book.return_value.update.side_effect = RuntimeError("connection failed")
            self.assertEqual(daily.run("test", clock=lambda: NOW, emit=lambda _: None), 1)
            self.assertEqual(book.return_value.update.call_count, 40)


@unittest.skipUnless(URL, "Disposable PostgreSQL service not configured")
class DailyPostgresTests(unittest.TestCase):
    def test_twenty_first_issues_and_repeat_no_overwrite(self):
        from urllib.parse import urlsplit
        uri = urlsplit(URL)
        self.assertEqual(uri.hostname, "localhost")
        self.assertEqual(uri.path, "/silversignal_test")
        with psycopg.connect(URL) as db:
            db.execute("DROP TABLE IF EXISTS silversignal_forecasts, silversignal_migrations")
        prices = fixture()
        with patch.object(daily, "fetch_daily_closes", return_value=prices), patch.object(daily, "forecast", side_effect=model):
            self.assertEqual(daily.run(URL, clock=lambda: NOW, emit=lambda _: None), 0)
            self.assertEqual(daily.run(URL, clock=lambda: NOW + pd.Timedelta(hours=1), emit=lambda _: None), 0)
        with TemporaryDirectory() as folder:
            for symbol in daily.SYMBOLS:
                rows = PostgresBook(Path(folder)/"absent.sqlite3", symbol, URL).read()
                self.assertEqual(len(rows), 4)
                self.assertEqual(set(rows.horizon), set(daily.HORIZONS))
                self.assertTrue((rows.saved_utc == NOW.isoformat()).all())
                self.assertTrue(rows.target.isna().all())
