#!/usr/bin/env python3
"""Import a CSV exported from the user's Notion vocabulary database."""
from __future__ import annotations

import argparse
import csv
import json
import sys
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from memory_os.db import connect, init_db  # noqa: E402


def truthy(value: str) -> bool:
    return str(value or "").strip().lower() in {"true", "yes", "1", "checked"}


def parse_date(value: str, created: datetime) -> str:
    value = str(value or "").strip()
    if not value:
        return (created + timedelta(hours=1)).isoformat()
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(timezone.utc).isoformat()
    except ValueError:
        return (created + timedelta(hours=1)).isoformat()


def main() -> int:
    parser = argparse.ArgumentParser(description="Import a Notion CSV export into Memory Hub")
    parser.add_argument("csv_file", type=Path)
    parser.add_argument("--language", default="Unknown", help="Fallback language if the Language column is empty")
    args = parser.parse_args()
    if not args.csv_file.exists():
        parser.error(f"File not found: {args.csv_file}")

    init_db()
    inserted = skipped = 0
    now = datetime.now(timezone.utc)
    with args.csv_file.open("r", encoding="utf-8-sig", newline="") as f, connect() as conn:
        reader = csv.DictReader(f)
        if not reader.fieldnames or "Word" not in reader.fieldnames:
            parser.error("CSV must contain a 'Word' column from the original Notion database")
        for row in reader:
            word = (row.get("Word") or "").strip()
            if not word:
                skipped += 1
                continue
            next_due = parse_date(row.get("Next Review", ""), now)
            try:
                total = float(row.get("Current Total (hrs)") or 1.0)
            except (TypeError, ValueError):
                total = 1.0
            try:
                reviews = max(0, int(float(row.get("Review Count") or 0)))
            except (TypeError, ValueError):
                reviews = 0
            mastered = truthy(row.get("Mastered", ""))
            language = (row.get("Language") or args.language).strip()
            conn.execute(
                """INSERT INTO vocabulary
                   (id,word,language,translation,example,notes,tags_json,current_total_hours,review_count,next_review_at,mastered,created_at,updated_at)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (str(uuid.uuid4()), word, language, "", "", "Imported from Notion", "[]",
                 max(1.0, total), reviews, None if mastered else next_due, int(mastered),
                 now.isoformat(), now.isoformat()),
            )
            inserted += 1
    print(json.dumps({"imported": inserted, "skipped": skipped}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
