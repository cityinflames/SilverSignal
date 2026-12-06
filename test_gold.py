from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import pandas as pd
from streamlit.testing.v1 import AppTest

from forecast_notebook import read_notebook
from market_data import fetch_metal_futures
from test_engine import synthetic_prices


class GoldTests(unittest.TestCase):
    def test_provider_symbol(self):
        prices = synthetic_prices(850).set_index("Date")
        with patch("yfinance.Ticker") as ticker:
            ticker.return_value.history.return_value = prices
            result = fetch_metal_futures("Gold", "5y")
            ticker.assert_called_once_with("GC=F")
            self.assertEqual(len(result), len(prices))

    def test_switching_metals_keeps_books_and_sources_separate(self):
        silver = synthetic_prices(850)
        yesterday = pd.Timestamp.now(tz="America/New_York").date() - pd.Timedelta(days=1)
        silver["Date"] = pd.bdate_range(end=yesterday, periods=len(silver))
        gold = silver.assign(Close=silver.Close * 75)
        with TemporaryDirectory() as folder:
            book = Path(folder) / "forecasts.sqlite3"
            with patch("forecast_notebook.notebook_path", return_value=book), \
                 patch("market_data.fetch_silver_futures", return_value=silver), \
                 patch("market_data.fetch_metal_futures", return_value=gold) as provider:
                app = AppTest.from_file(str(Path(__file__).with_name("app.py")), default_timeout=60)
                app.run()
                app.radio(key="market").set_value("Gold").run()
                self.assertFalse(app.exception)
                provider.assert_called_with("Gold", "10y")
                self.assertFalse(any("Bundled silver" in opt for opt in app.radio(key="source_Gold").options))
                self.assertEqual(read_notebook(book).iloc[0].origin_price, silver.Close.iloc[-1])
                app.sidebar.radio[0].set_value("Forecast notebook").run()
                self.assertFalse(app.exception)
                self.assertEqual(app.dataframe[0].value.iloc[0]["Starting price"], gold.Close.iloc[-1])

                app.sidebar.radio[0].set_value("Dashboard").run()
                app.radio(key="source_Gold").set_value("Bundled gold history (2016–2026)").run()
                self.assertFalse(app.exception)
                self.assertFalse(app.error)
                self.assertTrue(any("Archived Yahoo GC=F" in item.value for item in app.info))
                self.assertEqual(len(read_notebook(book.with_name("gold-forecasts.sqlite3"))), 1)
