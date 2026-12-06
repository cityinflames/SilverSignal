from pathlib import Path
import unittest
from unittest.mock import patch

import pandas as pd
from streamlit.testing.v1 import AppTest


class MenuTests(unittest.TestCase):
    def test_stock_link_opens_both_calculators_and_switches_to_gold(self):
        history = pd.DataFrame({"Close": [10., 12.], "Adj Close": [10., 12.],
                                "Dividends": [0., 0.]}, index=pd.bdate_range("2024-01-01", periods=2))
        app = AppTest.from_file(str(Path(__file__).with_name("app.py")), default_timeout=60)
        app.query_params["market"] = "stocks"
        with patch("xel_history.fetch_history", return_value=history) as fetch:
            app.run()
            self.assertFalse(app.exception)
            fetch.assert_called_with("XEL")
            app.selectbox[0].set_value("Hawaiian Electric Industries (HE)").run()
            self.assertFalse(app.exception)
            fetch.assert_called_with("HE")
        with patch("market_data.fetch_metal_futures", side_effect=ValueError("Offline")):
            app.radio(key="market").set_value("Gold").run()
            self.assertFalse(app.exception)
            self.assertIn("gold", app.query_params["market"])
            app.radio(key="source_Gold").set_value("Bundled gold history (2016–2026)").run()
            self.assertFalse(app.exception)
            self.assertFalse(app.error)
