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

    def test_archived_kalmeda_excluded_from_dashboard_and_email(self):
        import json
        from pathlib import Path
        from src.notification_email import email_items
        from src.notifications import is_notifiable_event
        from src.public_changes import is_public
        path = Path("outputs/changes/changes_20261222T2007381593830000.json")
        event = json.loads(path.read_text(encoding="utf-8"))["events"][0]
        self.assertEqual(event["diga_name"], "Kalmeda")
        self.assertFalse(is_public(event))
        self.assertFalse(is_notifiable_event(event))
        self.assertEqual(email_items([event]), [])
        actual = dict(event, previous_value=self.before, new_value=self.after[:-1])
        self.assertTrue(is_public(actual))
        self.assertEqual(len(email_items([event, actual])), 1)

    def test_chronological_localized_highlights(self):
        from app import analyze_price_change
        self.assertFalse(analyze_price_change(self.before, self.after)["visible_change"])
        changed = self.after.copy()
        changed[1] = period(1234.5, "2021-09-25", "2026-12-31")
        result = analyze_price_change(self.before, changed)
        self.assertIn("<strong>189,00 €</strong>", result["before_html"])
        rendered = result["after_html"]
        self.assertLess(rendered.index("203,97 €"), rendered.index("1.234,50 €"))
        self.assertLess(rendered.index("1.234,50 €"), rendered.index("225,26 €"))
        self.assertIn("<strong>1.234,50 €</strong>", rendered)
        self.assertEqual(rendered.count("<strong>"), 1)
        changed[1] = period(189, "2021-09-25", "2026-12-30")
        rendered = analyze_price_change(self.before, changed)["after_html"]
        self.assertIn("<strong>30.12.2026</strong>", rendered)
        self.assertEqual(rendered.count("<strong>"), 1)

    def test_ambiguous_successors_do_not_suppress_changes(self):
        foreign = period(250, "2027-01-01")
        foreign["price"]["currency"] = "USD"
        for successors in ([foreign], [period(250, "bad-date")],
                           [self.before[-1], period(250, "2027-01-01")],
                           [{"period": {"start": "2027-01-01"}, "price": {"currency": "EUR"}}]):
            self.assertTrue(has_semantic_price_change(
                [self.before[1], *successors], [self.after[1], *successors]))

    def test_snapshot_diff_only_generates_events_for_real_changes(self):
        from pathlib import Path
        from src.change_events import build_change_events
        from src.diff import diff_snapshots
        from src.snapshot import Snapshot

        def snapshot(prices):
            entry = {"id": "00350", "name": "Kalmeda", "pricing_information": prices}
            return Snapshot(Path("fixture.json"), "2026-12-22T10:00:00Z", [entry], {})

        before = snapshot(self.before)
        after = snapshot(self.after)
        report = diff_snapshots(before, after)
        self.assertTrue(report.has_changes)
        self.assertEqual(build_change_events(report, before, after), [])
        actual = snapshot(self.after[:-1])
        events = build_change_events(diff_snapshots(before, actual), before, actual)
        self.assertEqual([e["change_type"] for e in events], ["price_change"])
