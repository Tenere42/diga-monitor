"""Query-routed public groups; all newsletter integrations are mocked."""
import unittest
from unittest.mock import patch
from streamlit.testing.v1 import AppTest
import app
import test_homepage
from src.ui import public_header_html, recent_changes_html

class DirectDetailTests(unittest.TestCase):
    def groups(self):
        return app.homepage_event_groups(app.load_change_events(app.DEFAULT_CHANGES_DIR))

    def run_detail(self, identifier):
        at=AppTest.from_string(test_homepage.HomepageRouteTests.PREVIEW, default_timeout=30)
        at.query_params['view']='changes'
        at.query_params['detail']=identifier
        at.run()
        self.assertFalse(at.exception)
        return at

    def test_homepage_simplification_and_links(self):
        at=test_homepage.HomepageRouteTests().run_view()
        markup=' '.join(m.value for m in at.markdown if not m.value.startswith('<style>'))
        self.assertNotIn('Was wir beobachten',markup)
        self.assertNotIn('id="about"',markup)
        self.assertNotIn('<details',markup)
        self.assertNotIn('Menü',markup)
        self.assertIn('Das DiGA Verzeichnis ändert sich ständig. Neue DiGA kommen hinzu, bestehende ändern sich (z.B. Preis, Laufzeiten, Evidenz, usw.) oder werden entfernt.',markup)
        self.assertEqual(len(at.text_input),1)
        self.assertIn('href="?view=changes"',markup)
        identifier=app.change_group_anchor(self.groups()[0])
        self.assertIn('?view=changes&amp;detail='+identifier,markup)
        self.assertIn('href="./"',public_header_html())

    def test_selected_group_only_with_all_adjustments_and_reload(self):
        group=self.groups()[0]
        identifier=app.change_group_anchor(group)
        at=self.run_detail(identifier)
        self.assertEqual(at.title[0].value,'Änderungen')
        self.assertEqual(len(at.date_input),0)
        self.assertEqual(len(at.radio),0)
        self.assertEqual(len(at.text_input),0)
        markup=' '.join(m.value for m in at.markdown)
        self.assertIn(group['diga_name'],markup)
        self.assertNotIn('Frieda Menova',markup)
        self.assertIn('← Alle Änderungen',markup)
        # Every adjustment goes through the same full detail renderer, in order.
        with patch.object(app, 'render_public_details') as render, patch.object(app,'st'):
            app.render_change_detail(app.load_change_events(app.DEFAULT_CHANGES_DIR),identifier)
        self.assertEqual([c.args[0] for c in render.call_args_list], sorted(group['events'], key=app.detail_event_priority))
        at.run()
        self.assertFalse(at.exception)
        self.assertIn(at.query_params['detail'], (identifier, [identifier]))
        self.assertEqual(at.title[0].value,'Änderungen')
        at.query_params.pop('detail')
        at.run()
        self.assertEqual(at.title[0].value,'Alle Änderungen')
        self.assertEqual(len(at.selectbox),1)
        fresh=self.run_detail(identifier)
        self.assertEqual(fresh.title[0].value,'Änderungen')

    def test_listing_status_appears_before_text_changes(self):
        text1 = {'change_type': 'text_change', 'changed_field': 'evidence'}
        status = {'change_type': 'status_change', 'changed_field': 'status'}
        text2 = {'change_type': 'text_change', 'changed_field': 'description'}
        group = {'events': [text1, text2, status], 'diga_name': 'eCovery', 'detected_at': '2026-10-27T09:56:12+00:00'}
        with patch.object(app, 'homepage_event_groups', return_value=[group]), \
             patch.object(app, 'change_group_anchor', return_value='group'), \
             patch.object(app, 'public_labels', return_value=[]), \
             patch.object(app, 'detail_bfarm_url', return_value=None), \
             patch.object(app, 'render_public_details') as render, patch.object(app, 'st'):
            app.render_change_detail([], 'group')
        self.assertEqual([call.args[0] for call in render.call_args_list], [status, text1, text2])

    def test_lifecycle_changes_precede_other_details(self):
        text1 = {'change_type': 'text_change', 'changed_field': 'evidence'}
        text2 = {'change_type': 'text_change', 'changed_field': 'description'}
        for kind in ('new_diga', 'removed_diga', 'status_change'):
            with self.subTest(kind=kind):
                listing = {'change_type': kind, 'changed_field': '<entry>'}
                group = {'events': [text1, text2, listing], 'diga_name': 'Test', 'detected_at': '2026-10-27T09:56:12+00:00'}
                with patch.object(app, 'homepage_event_groups', return_value=[group]), \
                     patch.object(app, 'change_group_anchor', return_value='group'), \
                     patch.object(app, 'public_labels', return_value=[]), \
                     patch.object(app, 'detail_bfarm_url', return_value=None), \
                     patch.object(app, 'render_public_details') as render, patch.object(app, 'st'):
                    app.render_change_detail([], 'group')
                self.assertEqual([call.args[0] for call in render.call_args_list], [listing, text1, text2])

    def test_invalid_empty_and_directory_details_fail_closed(self):
        rows=app.load_change_events(app.DEFAULT_CHANGES_DIR)
        directory=next(g for g in app.group_events_by_diga(rows) if g['diga_name']=='DiGA-Verzeichnis')
        for identifier in ('', 'does-not-exist',app.change_group_anchor(directory)):
            with self.subTest(identifier=identifier):
                at=self.run_detail(identifier)
                self.assertEqual(at.info[0].value,'Diese Änderung konnte nicht gefunden werden.')
                self.assertEqual(len(at.date_input),0)
                self.assertTrue(any('Alle Änderungen ansehen' in m.value for m in at.markdown))

    def test_identity_uses_diga_and_date_not_position_or_display_name(self):
        group=self.groups()[0]
        identifier=app.change_group_anchor(group)
        renamed={**group,'diga_name':'Renamed'}
        self.assertEqual(app.change_group_anchor(renamed),identifier)
        other_day={**group,'date':'2000-01-01'}
        self.assertNotEqual(app.change_group_anchor(other_day),identifier)


class CorrectionTests(unittest.TestCase):
    detail = "change-ec83d844a6865434"

    def test_original_alert(self):
        at = DirectDetailTests().run_detail(self.detail)
        markup = " ".join(m.value for m in at.markdown)
        for phrase in ("Kalmeda", "KORRIGIERT", "Keine tatsächliche Preisänderung"):
            self.assertIn(phrase, markup)
        with patch.object(app, "st") as ui:
            app.render_change_detail([], self.detail)
            ui.write.assert_called_once()
            ui.info.assert_not_called()

    def test_mixed_group(self):
        from datetime import date
        from src.change_links import change_url
        events = {change_url(e): e for e in app.load_change_events(app.DEFAULT_CHANGES_DIR)
                  if e.get("diga_name") == "Kalmeda"}
        base = "https://www.diga-tracker.de/?view=changes&detail="
        false = events[base + self.detail]
        earlier = events[base + "change-07455ab99cf10bad"]
        self.assertTrue(app.is_public(earlier))
        genuine = dict(earlier, detected_at=false["detected_at"])
        self.assertFalse(app.is_public(false))
        self.assertEqual(app.homepage_event_groups([false]), [])
        groups = app.homepage_event_groups([false, genuine])
        self.assertEqual([g["events"] for g in groups], [[genuine]])
        self.assertEqual(app.recent_adjustment_count(
            [{"events": [false, genuine]}], date(2026, 12, 22)), 1)
        with patch.object(app, "st") as ui, patch.object(app, "render_public_details") as render:
            app.render_change_detail([false, genuine], self.detail)
            render.assert_called_once_with(genuine)
            ui.write.assert_called_once()
