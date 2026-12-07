import unittest
from pathlib import Path
from unittest.mock import patch
import pandas as pd
from streamlit.testing.v1 import AppTest
from dividend_engine import candidates, screen


def history(start="1970-01-01", end="2025-12-31", multiplier=1., dividend=True):
    dates = pd.bdate_range(start,end)
    values = pd.Series(10.+multiplier*pd.Series(range(len(dates)),dtype=float).to_numpy()/100, index=dates)
    div = pd.Series(0.,index=dates)
    if dividend:
        div.loc[div.groupby(div.index.year).tail(1).index]=.25
    return pd.DataFrame({"Close":values, "Adj Close":values, "Dividends":div})


class DividendDiscoveryTests(unittest.TestCase):
    def test_tickers(self):
        self.assertEqual(candidates("Custom tickers only","pg, xel KO"), ("XEL","SPY","PG","KO"))
        with self.assertRaises(ValueError):
            candidates("Utilities","https://bad")
        with self.assertRaises(ValueError):
            candidates("Utilities","A B C D E F")

    def test_exact_deposits_and_insufficient_history(self):
        xel = history()
        short = history("2000-01-01")
        no_div = history(dividend=False)
        missing = xel.drop(pd.Timestamp("2000-01-03"))
        table, excluded, first, end, contributed = screen({"XEL":xel,"PG":xel,"SPY":short,
                                                           "TEST":no_div,"MISS":missing},50,50,"2026-01-02")
        self.assertEqual(contributed,30000.)
        self.assertEqual(set(table.Ticker),{"XEL","PG"})
        self.assertEqual(table["Difference vs XEL"].tolist(),[0.,0.])
        self.assertEqual(set(excluded),{"SPY","TEST","MISS"})
        self.assertEqual(end,pd.Timestamp("2025-12-31"))
        self.assertEqual(first,pd.Timestamp("1976-01-01"))
        with self.assertRaisesRegex(ValueError,"full 50-year"):
            screen({"XEL":short},50,50,"2026-01-02")

    def test_correct_reinvested_value(self):
        xel = history("2000-01-01")
        table, _, first, end, contributed = screen({"XEL":xel},10,50,"2026-01-02")
        months = pd.period_range("2016-01","2025-12",freq="M").to_timestamp()
        buys = xel.index[xel.index.searchsorted(months)]
        expected = float((50/xel.loc[buys,"Adj Close"]).sum()*xel.loc[end,"Adj Close"])
        self.assertAlmostEqual(table.iloc[0]["Ending value"],expected)
        self.assertEqual(contributed,6000.)

    def test_ui(self):
        today = pd.Timestamp.now(tz="America/New_York").tz_localize(None).normalize()
        data = history("2000-01-01",today-pd.Timedelta(days=1))
        app = AppTest.from_file(str(Path(__file__).with_name("app.py")), default_timeout=90)
        app.query_params["workspace"]="wealth"
        with patch("wealth_builder.investment_history",return_value=data), patch("dividend_discovery.max_history",return_value=data):
            app.run()
            app.radio[0].set_value("Dividend Discovery").run()
            self.assertFalse(app.exception)
            app.selectbox[0].set_value("Custom tickers only")
            app.text_input[0].set_value("PG")
            next(b for b in app.button if b.label=="Search dividend stocks").click().run()
            self.assertFalse(app.exception)
            self.assertFalse(app.error)
            self.assertEqual(set(app.dataframe[0].value.Ticker),{"XEL","SPY","PG"})
