"""Public presentation semantics only; callers retain existing eligibility/dedup rules."""
from __future__ import annotations
import re
from typing import Any

CATEGORIES = {"new_diga": "NEU", "removed_diga": "ENTFERNT",
              "status_change": "AKTUALISIERT", "price_change": "AKTUALISIERT",
              "text_change": "AKTUALISIERT", "other_field_change": "AKTUALISIERT",
              "visible_diff_unresolved": "AKTUALISIERT"}
SUBJECTS = ("STATUS", "PREIS", "EVIDENZ", "ANWENDUNG", "TECHNIK", "DATENSCHUTZ", "HERSTELLER", "ANGABEN")

def normalized(value: Any) -> str:
    return re.sub(r"[\W_]+", "", str(value or "").casefold())

def redundant_price_period_update(event: dict) -> bool:
    # Use structured trigger values even when the visible diff is textual.
    field = str(event.get("original_changed_field") or event.get("changed_field") or event.get("field_name") or "")
    kind = event.get("original_change_type") or event.get("change_type")
    if kind != "price_change" and not field.startswith("pricing_information"):
        return False
    before = event.get("trigger_previous_value", event.get("previous_value", event.get("before_value")))
    after = event.get("trigger_new_value", event.get("new_value", event.get("after_value")))
    if not isinstance(before, (list, dict)) or not isinstance(after, (list, dict)):
        return False
    from src.change_events import extract_price_periods, has_semantic_price_change
    periods = extract_price_periods(before) + extract_price_periods(after)
    if not periods or not all(p.get("amount_number") and p.get("currency") and p.get("start") for p in periods):
        return False
    return not has_semantic_price_change(before, after)


def needs_review(event: dict) -> bool:
    """Unexplained source changes remain auditable, but never become public alerts."""
    field = str(event.get("original_changed_field") or event.get("changed_field") or event.get("field_name") or "")
    if re.search(r"(?:^|\.)questionnaire\.\d+$", field):
        return True
    unresolved = any(event.get(k) == "visible_diff_unresolved" for k in
                     ("change_type", "source_kind", "localization_confidence"))
    before = event.get("previous_value", event.get("before_value"))
    after = event.get("new_value", event.get("after_value"))
    generic = {"zutreffend", "nicht zutreffend", "ja", "nein", "true", "false", ""}
    return unresolved and (before is None or after is None or
                           all(str(v).strip().casefold() in generic for v in (before, after)))


def is_public(event: dict) -> bool:
    identity = str(event.get("diga_id") or "").strip()
    name = str(event.get("diga_name") or "").strip()
    sentinels = {"directory", "digaverzeichnis", "unknown", "unbekanntediga", "unnamedentry"}
    return bool(not redundant_price_period_update(event) and not needs_review(event) and normalized(identity) and normalized(name) and normalized(identity) not in sentinels
                and normalized(name) not in sentinels
                and event.get("change_type") in CATEGORIES
                and not event.get("directory_metric"))

def category(event: dict) -> str:
    return CATEGORIES[event["change_type"]]

def subject(event: dict) -> str:
    field = str(event.get("original_changed_field") or event.get("changed_field") or event.get("field_name") or "").casefold()
    kind = event.get("original_change_type") or event.get("change_type")
    # Explicit fields outrank incidental words in section headings.
    if field == "status": return "STATUS"
    if field.startswith("pricing_information") or kind == "price_change": return "PREIS"
    if field == "evidence_summary_text": return "EVIDENZ"
    if field == "indication": return "ANWENDUNG"
    if field.startswith("manufacturer"): return "HERSTELLER"
    if field in {"name", "title", "bfarm_directory_url"}: return "ANGABEN"
    context = " ".join(str(event.get(k) or "") for k in
                       ("display_path", "main_section", "section_title", "question_label", "subsection_title", "user_facing_field_label"))
    if str(event.get("localization_confidence", "")).lower() in {"low", "legacy_fallback"}:
        context = ""  # Keep trusted original fields, not speculative localization.
    manufacturer = (event.get("snapshot_context") or {}).get("manufacturer") or event.get("manufacturer")
    if context.strip() and (context.strip().casefold() == "hersteller" or
                            normalized(context) == normalized(manufacturer)):
        return "HERSTELLER"
    text = field + " " + context.casefold()
    rules = (
        ("STATUS", ("status der listung", "aufnahmestatus", "erstmalige aufnahme")),
        ("PREIS", ("preis", "kosten", "price", "vergütung", "zuschlag")),
        ("EVIDENZ", ("evidence", "bewertungsentscheidung", "studie", "studi", "versorgungseffekt", "evalu", "erprobung", "vorläufigen aufnahme", "medizinischen nutzen")),
        ("ANWENDUNG", ("indikation", "zweckbestimmung", "kontraindikation", "ausschluss", "sichere anwendung", "höchstdauer", "mindestdauer", "nutzungsdauer")),
        ("DATENSCHUTZ", ("datenschutz", "datensicherheit", "datenverarbeitung")),
        ("TECHNIK", ("version", "kompatibil", "plattform", "interoperabil", "datenimport", "datenexport", "datenportabil", "unterstützte geräte")),
        ("HERSTELLER", ("herstelleradresse", "herstellerkontakt", "herstellerwebsite", "hersteller >", "herstelleridentität")),
    )
    return next((label for label, terms in rules if any(term in text for term in terms)), "ANGABEN")

def labels(events: list[dict]) -> list[str]:
    # Daily groups may span lifecycle transitions; retain each category explicitly.
    categories = list(dict.fromkeys(category(e) for e in events))
    subjects = {subject(e) for e in events if category(e) == "AKTUALISIERT"}
    return categories + [s for s in SUBJECTS if s in subjects]

def matches(event: dict, selected: str, query: str) -> bool:
    return (selected == "Alle" or category(event).casefold() == selected.casefold()) and (
        not query.strip() or query.strip().casefold() in
        (str(event.get("diga_name", "")) + " " + str(event.get("manufacturer", ""))).casefold())
