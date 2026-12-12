"""Synchronize the Memory Hub SRS engine with the user's existing Notion schema.

Schema expected by the connected Vocabulary SRS data source:
Word, Language, Status, Start Memorizing, Added At, Next Review,
Interval Hours, Review Count, Score 1..Score 5, Unit, Word Code.
"""
from __future__ import annotations

import argparse
import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

try:
    from dotenv import load_dotenv
    load_dotenv(Path(__file__).resolve().parents[1] / ".env")
except ImportError:
    pass

from .notion_api import NotionAPI
from .srs import apply_grade

SCORE_PROPERTIES = [f"Score {grade}" for grade in range(1, 6)]
DEFAULT_DATA_SOURCE_ID = "43162b75-199f-81dc-9688-000b613e6b89"

REQUIRED_PROPERTY_TYPES = {
    "Word": "title",
    "Status": "status",
    "Start Memorizing": "checkbox",
    "Added At": "date",
    "Next Review": "date",
    "Interval Hours": "number",
    "Review Count": "number",
    **{name: "checkbox" for name in SCORE_PROPERTIES},
}


def validate_data_source_schema(source: dict[str, Any]) -> dict[str, Any]:
    """Fail fast when the connected Notion data source no longer matches the SRS contract."""
    properties = source.get("properties")
    if not isinstance(properties, dict):
        raise RuntimeError("Notion data source response is missing its properties schema.")

    missing: list[str] = []
    mismatched: list[str] = []
    for name, expected_type in REQUIRED_PROPERTY_TYPES.items():
        definition = properties.get(name)
        if not isinstance(definition, dict):
            missing.append(name)
            continue
        actual_type = definition.get("type")
        if actual_type is None:
            actual_type = next(
                (key for key in ("title", "status", "checkbox", "date", "number", "select", "rich_text")
                 if key in definition),
                None,
            )
        if actual_type != expected_type:
            mismatched.append(f"{name}: expected {expected_type}, got {actual_type or 'unknown'}")

    status_definition = properties.get("Status") or {}
    status_config = status_definition.get("status") or {}
    status_options = [item.get("name") for item in status_config.get("options", []) if isinstance(item, dict)]
    required_statuses = {"Library", "New", "Scheduled", "Mastered"}
    missing_statuses = sorted(required_statuses - set(status_options)) if status_options else []
    if missing or mismatched or missing_statuses:
        problems = []
        if missing:
            problems.append("missing properties: " + ", ".join(sorted(missing)))
        if mismatched:
            problems.append("property type mismatches: " + "; ".join(mismatched))
        if missing_statuses:
            problems.append("missing Status options: " + ", ".join(missing_statuses))
        raise RuntimeError("Notion SRS schema validation failed (" + " | ".join(problems) + ").")

    return {
        "required_properties": sorted(REQUIRED_PROPERTY_TYPES),
        "status_options": status_options,
    }


def _property(properties: dict[str, Any], name: str) -> dict[str, Any]:
    value = properties.get(name)
    return value if isinstance(value, dict) else {}


def _status(properties: dict[str, Any]) -> str:
    prop = _property(properties, "Status")
    value = prop.get("status") or prop.get("select") or {}
    return value.get("name", "") if isinstance(value, dict) else ""


def _title(properties: dict[str, Any]) -> str:
    prop = _property(properties, "Word")
    chunks = prop.get("title") or []
    return "".join(
        part.get("plain_text") or part.get("text", {}).get("content", "")
        for part in chunks
    ).strip()


def _checkbox(properties: dict[str, Any], name: str) -> bool:
    return bool(_property(properties, name).get("checkbox", False))


def _number(properties: dict[str, Any], name: str, default: float = 0.0) -> float:
    value = _property(properties, name).get("number")
    return float(value) if value is not None else default


def _date(properties: dict[str, Any], name: str) -> datetime | None:
    value = _property(properties, name).get("date")
    if not value or not value.get("start"):
        return None
    raw = value["start"]
    parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _date_iso(value: datetime) -> str:
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).isoformat(timespec="seconds")


def score_properties_clear() -> dict[str, Any]:
    return {name: {"checkbox": False} for name in SCORE_PROPERTIES}


def process_notion_pages(
    client: Any,
    pages: list[dict[str, Any]],
    *,
    now: datetime | None = None,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Process start flags and due scores. Safe to call repeatedly."""
    current = now or datetime.now(timezone.utc)
    if current.tzinfo is None:
        current = current.replace(tzinfo=timezone.utc)
    current = current.astimezone(timezone.utc)

    counts = {
        "scanned": len(pages),
        "started": 0,
        "graded": 0,
        "mastered": 0,
        "skipped_library": 0,
        "skipped_new": 0,
        "skipped_not_due": 0,
        "skipped_ungraded": 0,
        "invalid_multiple_scores": 0,
        "missing_schedule": 0,
        "errors": 0,
    }
    actions: list[dict[str, Any]] = []

    for page in pages:
        page_id = page.get("id")
        props = page.get("properties") or {}
        status = _status(props)
        word = _title(props)

        try:
            if status == "Library":
                if not _checkbox(props, "Start Memorizing"):
                    counts["skipped_library"] += 1
                    continue
                if not word:
                    counts["errors"] += 1
                    actions.append({"page_id": page_id, "word": "", "action": "error", "reason": "empty_word"})
                    continue
                due = current + timedelta(hours=1)
                updates = {
                    "Status": {"status": {"name": "Scheduled"}},
                    "Added At": {"date": {"start": _date_iso(current)}},
                    "Next Review": {"date": {"start": _date_iso(due)}},
                    "Interval Hours": {"number": 1.0},
                    "Review Count": {"number": 0},
                    "Start Memorizing": {"checkbox": False},
                    **score_properties_clear(),
                }
                actions.append({"page_id": page_id, "word": word, "action": "start", "next_review": _date_iso(due)})
                if not dry_run:
                    client.update_page(page_id, updates)
                counts["started"] += 1
                continue

            if status == "New":
                counts["skipped_new"] += 1
                continue

            if status != "Scheduled":
                continue

            due_at = _date(props, "Next Review")
            if due_at is None:
                counts["missing_schedule"] += 1
                continue

            selected = [grade for grade, name in enumerate(SCORE_PROPERTIES, start=1) if _checkbox(props, name)]
            if not selected:
                counts["skipped_ungraded"] += 1
                continue
            if len(selected) != 1:
                counts["invalid_multiple_scores"] += 1
                actions.append({"page_id": page_id, "word": word, "action": "invalid", "reason": "multiple_scores"})
                continue
            if due_at > current:
                counts["skipped_not_due"] += 1
                continue

            grade = selected[0]
            old_total = _number(props, "Interval Hours", 1.0) or 1.0
            result = apply_grade(old_total, grade)
            review_count = int(_number(props, "Review Count", 0)) + 1
            updates: dict[str, Any] = {
                "Interval Hours": {"number": result.new_total_hours},
                "Review Count": {"number": review_count},
                **score_properties_clear(),
            }
            if result.mastered:
                updates["Status"] = {"status": {"name": "Mastered"}}
                updates["Next Review"] = {"date": None}
                action = "master"
                counts["mastered"] += 1
            else:
                next_due = current + timedelta(hours=result.gap_hours)
                updates["Status"] = {"status": {"name": "Scheduled"}}
                updates["Next Review"] = {"date": {"start": _date_iso(next_due)}}
                action = "grade"
            actions.append({
                "page_id": page_id, "word": word, "action": action, "grade": grade,
                "old_interval_hours": old_total, "new_interval_hours": result.new_total_hours,
                "next_review": None if result.mastered else _date_iso(next_due),
            })
            if not dry_run:
                client.update_page(page_id, updates)
            counts["graded"] += 1
        except Exception as exc:
            counts["errors"] += 1
            actions.append({"page_id": page_id, "word": word, "action": "error", "reason": str(exc)})

    return {"counts": counts, "actions": actions, "dry_run": dry_run}


def notion_configured() -> bool:
    return bool(os.getenv("NOTION_TOKEN", "").strip() and
                os.getenv("NOTION_DATA_SOURCE_ID", DEFAULT_DATA_SOURCE_ID).strip())


def configured_client() -> tuple[NotionAPI, str]:
    token = os.getenv("NOTION_TOKEN", "").strip()
    data_source_id = os.getenv("NOTION_DATA_SOURCE_ID", DEFAULT_DATA_SOURCE_ID).strip()
    if not token:
        raise RuntimeError("NOTION_TOKEN is missing. Add it to .env or GitHub Actions secrets.")
    if not data_source_id:
        raise RuntimeError("NOTION_DATA_SOURCE_ID is missing.")
    return NotionAPI(token=token), data_source_id


def test_notion_connection(*, verify_write: bool = False) -> dict[str, Any]:
    client, data_source_id = configured_client()
    source = client.get_data_source(data_source_id)
    schema_report = validate_data_source_schema(source)
    pages = client.query_all_pages(data_source_id, page_size=5)
    title = source.get("title") or []
    source_title = "".join(part.get("plain_text", "") for part in title)
    result: dict[str, Any] = {
        "connected": True,
        "data_source_id": data_source_id,
        "data_source_title": source_title,
        "pages_read": len(pages),
        "sample_words": [_title(page.get("properties") or {}) for page in pages[:5]],
        "write_test": "not_run",
        "schema_valid": True,
        "required_properties": schema_report["required_properties"],
        "status_options": schema_report["status_options"],
    }

    if verify_write:
        candidate = next((
            page for page in pages
            if _status(page.get("properties") or {}) == "Library"
            and not any(_checkbox(page.get("properties") or {}, name) for name in SCORE_PROPERTIES)
        ), None)
        if candidate is None:
            raise RuntimeError("Read test passed, but no safe Library row with all score checkboxes clear was found for a no-change write test.")
        page_id = candidate["id"]
        props = candidate.get("properties") or {}
        original = _checkbox(props, "Score 1")
        client.update_page(page_id, {"Score 1": {"checkbox": original}})
        verified = client.get_page(page_id)
        actual = _checkbox(verified.get("properties") or {}, "Score 1")
        if actual != original:
            raise RuntimeError("Notion write request returned, but the value did not match on read-back.")
        result["write_test"] = "passed"
        result["write_test_page"] = _title(verified.get("properties") or {})
        result["write_test_note"] = "Score 1 was written back with its existing value; no review data was changed."
    return result


def run_sync(*, dry_run: bool = False) -> dict[str, Any]:
    client, data_source_id = configured_client()
    source = client.get_data_source(data_source_id)
    schema_report = validate_data_source_schema(source)
    pages = client.query_all_pages(data_source_id)
    result = process_notion_pages(client, pages, dry_run=dry_run)
    title = source.get("title") or []
    result["connection"] = {
        "data_source_id": data_source_id,
        "data_source_title": "".join(part.get("plain_text", "") for part in title),
        "schema_valid": True,
        "required_properties": schema_report["required_properties"],
        "status_options": schema_report["status_options"],
    }
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description="Synchronize Memory Hub SRS with a Notion Vocabulary SRS database.")
    parser.add_argument("--dry-run", action="store_true", help="Preview changes without updating Notion.")
    parser.add_argument("--test-connection", action="store_true", help="Read the data source and verify its schema.")
    parser.add_argument("--test-write", action="store_true", help="Also perform a no-change write/read-back test on a safe Library row.")
    args = parser.parse_args()
    try:
        if args.test_connection:
            print(json.dumps(test_notion_connection(verify_write=args.test_write), ensure_ascii=False, indent=2))
        else:
            print(json.dumps(run_sync(dry_run=args.dry_run), ensure_ascii=False, indent=2))
        return 0
    except Exception as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False, indent=2))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
