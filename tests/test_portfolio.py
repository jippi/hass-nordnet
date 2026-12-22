import importlib.util
from pathlib import Path
import unittest

path = Path(__file__).resolve().parents[1] / "custom_components/nordnet/portfolio.py"
spec = importlib.util.spec_from_file_location("nordnet_portfolio", path)
p = importlib.util.module_from_spec(spec)
spec.loader.exec_module(p)


def money(value, currency="DKK"):
    return {"value": value, "currency": currency}


def info(current=1100, morning=1000, currency="DKK"):
    return {"account_sum": money(20, currency), "own_capital": money(current, currency),
            "own_capital_morning": money(morning, currency)}


class PortfolioTests(unittest.TestCase):
    def test_investments_included_not_just_cash(self):
        value = p.aggregate([p.one_account(info(), [])])["DKK"]
        self.assertEqual(value["value"], 1100)
        self.assertEqual(value["change"], 100)
        self.assertEqual(value["change_percent"], 10)

    def test_deposit_is_not_profit(self):
        value = p.one_account(info(1600), [{"transactions": money(500)}])
        self.assertEqual(value["change"], 100)

    def test_withdrawal_is_not_loss(self):
        value = p.one_account(info(600), [{"transactions": money(-500)}])
        self.assertEqual(value["change"], 100)

    def test_percentage_uses_combined_morning_value(self):
        a = p.one_account(info(1100, 1000), [])
        b = p.one_account(info(9100, 9000), [])
        value = p.aggregate([a, b])["DKK"]
        self.assertEqual(value["value"], 10200)
        self.assertEqual(value["change_percent"], 2)
        self.assertEqual(value["account_count"], 2)

    def test_never_add_different_currencies(self):
        values = [p.one_account(info(), []), p.one_account(info(currency="EUR"), [])]
        self.assertEqual(set(p.aggregate(values)), {"DKK", "EUR"})

    def test_missing_flow_data_does_not_invent_zero(self):
        value = p.aggregate([p.one_account(info(), None)])["DKK"]
        self.assertEqual(value["value"], 1100)
        self.assertIsNone(value["change"])
        self.assertIsNone(value["change_percent"])

    def test_missing_one_account_change_invalidates_combined_change(self):
        values = [p.one_account(info(), []), p.one_account(info(), None)]
        self.assertIsNone(p.aggregate(values)["DKK"]["change"])

    def test_wrong_transaction_currency(self):
        value = p.one_account(info(), [{"transactions": money(5, "EUR")}])
        self.assertIsNone(value["change"])

    def test_no_percentage_for_zero_or_negative_baseline(self):
        for baseline in (0, -100):
            value = p.aggregate([p.one_account(info(morning=baseline), [])])["DKK"]
            self.assertIsNone(value["change_percent"])

    def test_missing_capital_never_falls_back_to_cash(self):
        with self.assertRaises(ValueError):
            p.one_account({"account_sum": money(20)}, [])

    def test_invalid_nonfinite_capital(self):
        for current in (None, float("nan"), float("inf"), True):
            with self.assertRaises(ValueError):
                p.one_account(info(current=current), [])

    def test_missing_morning_value_leaves_change_unknown(self):
        values = info()
        values["own_capital_morning"] = None
        self.assertIsNone(p.one_account(values, [])["change"])
