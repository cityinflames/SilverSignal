from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import pandas as pd
import streamlit as st
from streamlit.testing.v1 import AppTest

from forecast_notebook import read_notebook
from test_engine import synthetic_prices


class MarketLedgerTests(unittest.TestCase):
    def test_independent_markets(self):
        prices = synthetic_prices(850)
        yesterday = pd.Timestamp.now(tz="America/New_York").date() - pd.Timedelta(days=1)
        prices["Date"] = pd.bdate_range(end=yesterday, periods=len(prices))
        data = prices.set_index("Date")
        for section, symbol, unit in [("Silver", "SI=F", "troy ounce"), ("Gold", "GC=F", "troy ounce"),
                                      ("Copper", "HG=F", "pound"), ("Stocks", "XEL", "share"),
                                      ("Stocks", "HE", "share")]:
            with self.subTest(symbol=symbol), TemporaryDirectory() as directory, \
                 patch.dict("os.environ", {"SILVERSIGNAL_LEDGER_DIR": directory}), \
                 patch("xel_history.show_calculator"), patch("yfinance.Ticker") as feed:
                feed.return_value.history.return_value = data
                st.cache_data.clear()
                app = AppTest.from_file(str(Path(__file__).with_name("app.py")), default_timeout=90)
                app.query_params["market"] = section.lower()
                app.run()
                if section == "Stocks":
                    if symbol == "HE":
                        app.selectbox[0].set_value("Hawaiian Electric Industries (HE)").run()
                    app.sidebar.radio[0].set_value("Dashboard").run()
                self.assertFalse(app.exception)
                self.assertFalse(app.error)
                feed.assert_called_with(symbol)
                self.assertTrue(any(f"per {unit}" in x.value for x in app.caption))
                app.run()
                app.sidebar.radio[0].set_value("Forecast notebook").run()
                self.assertFalse(app.exception)
                name = symbol.lower() if section == "Stocks" else section.lower()
                filename = "forecasts.sqlite3" if section == "Silver" else f"{name}-forecasts.sqlite3"
                rows = read_notebook(Path(directory) / filename)
                self.assertEqual(len(rows), 1)
                self.assertTrue(pd.isna(rows.iloc[0].target))
                self.assertEqual(len(app.dataframe[0].value), 1)
