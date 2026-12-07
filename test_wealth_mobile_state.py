import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch
import pandas as pd
from streamlit.testing.v1 import AppTest
from test_wealth_builder import fixture


def open_app(params=None):
    app = AppTest.from_file(str(Path(__file__).with_name("app.py")), default_timeout=90)
    app.query_params["workspace"]="wealth"
    for key,value in (params or {}).items():
        app.query_params[key]=value
    return app


def copy_url(app):
    return dict(app.query_params)


class MobileWealthStateTests(unittest.TestCase):
    def test_history_restored_from_url(self):
        dates = pd.bdate_range("2006-01-01","2025-12-31")
        prices = fixture(dates, [10.]*len(dates))
        with patch("wealth_builder.investment_history",return_value=prices):
            app = open_app()
            app.run()
            app.multiselect[0].set_value(["XEL","SPY"]).run()
            app.date_input[0].set_value(date(2006,12,7)).run()
            app.date_input[1].set_value(date(2024,12,6)).run()
            app.radio[1].set_value("One time").run()
            app.number_input[0].set_value(3000.).run()
            app.toggle[0].set_value(False).run()
            self.assertFalse(app.exception)
            self.assertFalse(app.error)
            restored = open_app(copy_url(app)).run()
            self.assertFalse(restored.exception)
            self.assertFalse(restored.error)
            self.assertEqual(restored.multiselect[0].value,["XEL","SPY"])
            self.assertEqual(restored.date_input[0].value,date(2006,12,7))
            self.assertEqual(restored.date_input[1].value,date(2024,12,6))
            self.assertEqual(restored.radio[1].value,"One time")
            self.assertEqual(restored.number_input[0].value,3000.)
            self.assertFalse(restored.toggle[0].value)
            self.assertEqual(restored.metric[0].value,"$3,000.00")
            self.assertTrue(any("2006-12-07" in item.proto.body and "$3,000.00" in item.proto.body for item in restored.get("code")))
            restored.toggle[0].set_value(True).run()
            self.assertEqual(restored.date_input[0].value,date(2006,12,7))
            self.assertEqual(restored.date_input[1].value,date(2024,12,6))
            self.assertEqual(restored.number_input[0].value,3000.)

    def test_future_restored_from_url(self):
        app = open_app({"wb_mode":"What If I Start Today?","wb_future_monthly":"125","wb_future_years":"30",
                        "wb_future_initial":"4000","wb_future_middle":"8.5"}).run()
        self.assertFalse(app.exception)
        self.assertEqual(app.number_input[0].value,125.)
        self.assertEqual(app.number_input[1].value,4000.)
        self.assertEqual(app.slider[0].value,30)
        self.assertEqual(app.number_input[4].value,8.5)
        app.number_input[0].set_value(175.).run()
        restored = open_app(copy_url(app)).run()
        self.assertFalse(restored.exception)
        self.assertEqual(restored.number_input[0].value,175.)

    def test_discovery_settings_restored_without_network(self):
        with patch("dividend_discovery.max_history") as fetch:
            app = open_app({"wb_mode":"Dividend Discovery","wb_disc_years":"50","wb_disc_monthly":"125",
                            "wb_disc_universe":"Utilities","wb_disc_custom":"KO, PG"}).run()
            self.assertFalse(app.exception)
            self.assertEqual(app.radio[1].value,50)
            self.assertEqual(app.number_input[0].value,125.)
            self.assertEqual(app.selectbox[0].value,"Utilities")
            self.assertEqual(app.text_input[0].value,"KO, PG")
            app.radio[1].set_value(25).run()
            restored = open_app(copy_url(app)).run()
            self.assertFalse(restored.exception)
            self.assertEqual(restored.radio[1].value,25)
            self.assertEqual(restored.text_input[0].value,"KO, PG")
            fetch.assert_not_called()

    def test_invalid_saved_inputs_and_dates(self):
        dates = pd.bdate_range("2020-01-01","2025-12-31")
        prices = fixture(dates, [10.]*len(dates))
        with patch("wealth_builder.investment_history",return_value=prices):
            app = open_app({"wb_assets":"XEL,BAD","wb_start":"1900-01-01","wb_end":"not-a-date",
                            "wb_amount":"nan","wb_schedule":"unknown"}).run()
            self.assertFalse(app.exception)
            self.assertEqual(app.multiselect[0].value,["XEL"])
            self.assertEqual(app.date_input[0].value,date(2020,1,1))
            self.assertEqual(app.number_input[0].value,50.)
            self.assertTrue(app.warning)

    def test_changing_assets_changes_available_presets_safely(self):
        dates = pd.bdate_range("2000-01-03","2025-12-31")
        long = fixture(dates,[10.]*len(dates))
        short = long.loc["2021-01-01":]
        with patch("wealth_builder.investment_history",side_effect=lambda s: short if s=="SLV" else long):
            app = open_app({"wb_assets":"XEL","wb_preset":"Before the 2008 financial crisis"}).run()
            self.assertFalse(app.exception)
            self.assertEqual(app.selectbox[0].value,"Before the 2008 financial crisis")
            app.multiselect[0].set_value(["XEL","SLV"]).run()
            self.assertFalse(app.exception)
            self.assertEqual(app.selectbox[0].value,"Custom")
            self.assertTrue(app.warning)
