import unittest
from unittest.mock import patch

import pandas as pd

from wealth_engine import compare, project


def prices_on(dates, closes, adjusted=None, dividends=None):
    return pd.DataFrame({"Close": closes, "Adj Close": closes if adjusted is None else adjusted,
                         "Dividends": 0. if dividends is None else dividends},
                        index=pd.to_datetime(dates))


class WithdrawalTests(unittest.TestCase):
    def test_cash_then_shares_and_future_dividends(self):
        dates = ["2024-01-05", "2024-01-08", "2024-01-09"]
        prices = prices_on(dates, [10., 8., 12.], [8., 8., 14.], [0., 2., 2.])
        for drip, ending in [(False, 105.), (True, 105.)]:
            curves, table = compare({"A": prices}, dates[0], dates[-1], 100., False,
                                    drip, 40., "2024-01-06")
            row = table.loc["A"]
            self.assertEqual(str(row["Withdrawal date"]), dates[1])
            self.assertAlmostEqual(curves.A.iloc[1], 60.)
            self.assertAlmostEqual(row["Ending value"], ending)
            self.assertAlmostEqual(row["Gain/loss"], 45.)
            self.assertAlmostEqual(row["Growth forgone"], row["Without withdrawal"] - 145.)

    def test_cap_on_deposit_day_and_later_purchases(self):
        dates = ["2024-01-08", "2024-02-08", "2024-03-08"]
        prices = prices_on(dates, [10., 10., 9.])
        curves, table = compare({"A": prices}, dates[0], dates[-1], 50., True,
                                True, 2000., dates[1])
        self.assertEqual(curves.A.tolist(), [50., 0., 50.])
        self.assertEqual(table.loc["A", "Cash withdrawn"], 100.)
        self.assertEqual(table.loc["A", "Growth forgone"], -10.)

    def test_future_projection_compares_matching_cash_flows(self):
        for rate in (-10, 0, 10):
            result = project(100., 11, rate, withdrawal=2000., withdrawal_month=120)
            self.assertAlmostEqual(result.loc[11, "Growth forgone"], 2000 * rate / 100)
            self.assertAlmostEqual(result.loc[11, "Without withdrawal"],
                                   project(100., 11, rate).loc[11, "Ending value"])
        row = project(50., 1, 0., withdrawal=1000., withdrawal_month=1).iloc[-1]
        self.assertEqual((row["Cash withdrawn"], row["Ending value"]), (50., 550.))

    def test_both_tabs_restore_withdrawal_from_url(self):
        from test_wealth_mobile_state import open_app
        dates = pd.bdate_range("2024-01-01", periods=70)
        prices = prices_on(dates, [10.] * len(dates))
        with patch("wealth_builder.investment_history", return_value=prices):
            app = open_app({"wb_history_withdraw": "1", "wb_history_withdraw_amount": "20",
                            "wb_withdraw_date": "2024-01-20"}).run()
            self.assertFalse(app.exception)
            self.assertFalse(app.error)
            self.assertIn("withdrew $20.00 on 2024-01-22", app.get("code")[0].value)
        app = open_app({"wb_mode": "What If I Start Today?", "wb_future_withdraw": "1",
                        "wb_future_withdraw_amount": "500", "wb_withdraw_month": "12"}).run()
        self.assertFalse(app.exception)
        self.assertEqual(app.dataframe[0].value["Cash withdrawn"].tolist(), [500.] * 3)
