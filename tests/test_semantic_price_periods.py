import unittest

from src.change_events import has_semantic_price_change
from src.public_changes import redundant_price_period_update


def period(amount, start, end=None):
    return {"price": {"value": amount, "currency": "EUR"},
            "period": {"start": start, "end": end}}


class SemanticPricePeriodsTest(unittest.TestCase):
    def setUp(self):
        self.before = [
            period(116.97, "2020-09-25", "2021-05-19"),
            period(189, "2021-09-25"),
            period(203.97, "2021-05-20", "2021-09-24"),
            period(225.26, "2027-01-01"),
        ]
        self.after = self.before.copy()
        self.after[1] = period(189, "2021-09-25", "2026-12-31")

    def test_redundant_closure(self):
        self.assertFalse(has_semantic_price_change(self.before, self.after))
        self.assertFalse(has_semantic_price_change(self.before, self.after[::-1]))

    def test_real_changes(self):
        for successor in (period(230, "2027-01-01"), period(225.26, "2027-02-01")):
            changed = self.after.copy()
            changed[-1] = successor
            self.assertTrue(has_semantic_price_change(self.before, changed))
        changed = self.after.copy()
        changed[1] = period(189, "2021-09-25", "2026-12-30")
        self.assertTrue(has_semantic_price_change(self.before, changed))

    def test_historical_visible_event(self):
        self.assertTrue(redundant_price_period_update({
            "original_change_type": "price_change",
            "trigger_previous_value": self.before,
            "trigger_new_value": self.after,
        }))
