import unittest
from pathlib import Path
from unittest.mock import patch
import pandas as pd
from streamlit.testing.v1 import AppTest
from wealth_engine import compare, project


def fixture(dates, close, adjusted=None, dividends=None):
    return pd.DataFrame({"Close": close, "Adj Close": close if adjusted is None else adjusted,
        "Dividends": [0.]*len(dates) if dividends is None else dividends}, index=pd.to_datetime(dates))


class WealthTests(unittest.TestCase):
    def test_identical_deposits_and_dates(self):
        a = fixture(["2024-01-31","2024-02-29","2024-03-01","2024-04-01"], [10.,20.,20.,10.])
        b = fixture(["2024-01-31","2024-03-01","2024-04-01"], [10.,10.,10.])
        curves, table = compare({"A":a,"B":b}, "2024-01-31","2024-04-01",50)
        self.assertEqual(curves.Contributed.tolist(), [50.,100.,150.])
        self.assertEqual(table.loc["B","Ending value"], 150.)
        self.assertEqual(table.loc["A","Ending value"], 125.)
        self.assertEqual(table.loc["A","Asset max drawdown"], -.5)

    def test_dividends_on_unshared_date_and_reinvestment(self):
        a = fixture(["2024-01-05","2024-01-08","2024-01-09"], [10.,8.,12.], [8.,8.,12.], [0.,2.,0.])
        b = fixture(["2024-01-05","2024-01-09"], [10.,10.])
        for reinvest, expected in [(False,140.),(True,150.)]:
            curves, table = compare({"A":a,"B":b}, "2024-01-05","2024-01-09",100,False,reinvest)
            self.assertEqual(table.loc["A","Ending value"], expected)
            self.assertEqual(table.loc["A","Cash dividends (no DRIP)"],20.)
        with self.assertRaises(ValueError):
            compare({"A":a,"B":b},"2024-01-01","2024-01-09")

    def test_projection_zero_negative_positive_and_inflation(self):
        self.assertEqual(project(50,20,0).iloc[-1]["Ending value"],12000.)
        self.assertAlmostEqual(project(0,2,10,100).iloc[-1]["Ending value"],121.)
        self.assertAlmostEqual(project(0,2,-10,100).iloc[-1]["Ending value"],81.)
        self.assertAlmostEqual(project(0,2,5,100,5).iloc[-1]["Today's dollars"],100.)
        factor = 1.07**(1/12)
        self.assertAlmostEqual(project(50,20,7).iloc[-1]["Ending value"],50*(factor**240-1)/(factor-1))

    def test_wealth_ui_and_navigation(self):
        prices = fixture(pd.bdate_range("2020-01-01",periods=1000), [10.]*1000)
        app = AppTest.from_file(str(Path(__file__).with_name("app.py")), default_timeout=90)
        app.query_params["workspace"] = "wealth"
        with patch("wealth_builder.investment_history", return_value=prices):
            app.run()
            self.assertFalse(app.exception)
            self.assertFalse(app.error)
            self.assertTrue(any(t.value=="Wealth Builder" for t in app.title))
            app.radio[0].set_value("What If I Start Today?").run()
            self.assertFalse(app.exception)
            self.assertFalse(app.error)
            self.assertEqual(len(app.metric),3)
            self.assertTrue(any(m.label=="Middle ending value" for m in app.metric))
