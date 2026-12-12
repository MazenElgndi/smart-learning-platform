from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from .db import connect, init_db


def export_backup(db_path: str | None = None) -> dict[str, Any]:
    with connect(db_path) as conn:
        memories = [dict(row) for row in conn.execute("SELECT * FROM memories ORDER BY created_at")]
        vocabulary = [dict(row) for row in conn.execute("SELECT * FROM vocabulary ORDER BY created_at")]
        events = [dict(row) for row in conn.execute("SELECT * FROM review_events ORDER BY reviewed_at")]
    return {
        "format": "memory-hub-backup",
        "version": 1,
        "exported_at": datetime.now(timezone.utc).isoformat(),
        "memories": memories,
        "vocabulary": vocabulary,
        "review_events": events,
    }


def import_backup(payload: dict[str, Any], db_path: str | None = None) -> dict[str, int]:
    if payload.get("format") != "memory-hub-backup" or payload.get("version") != 1:
        raise ValueError("unsupported backup format or version")
    counts = {"memories": 0, "vocabulary": 0, "review_events": 0}
    init_db(db_path)
    with connect(db_path) as conn:
        for row in payload.get("memories", []):
            required = ("id", "title", "content", "memory_type", "tags_json", "source", "importance", "confidence", "pinned", "archived", "created_at", "updated_at")
            if any(k not in row for k in required):
                continue
            conn.execute(
                """INSERT INTO memories VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)
                   ON CONFLICT(id) DO UPDATE SET title=excluded.title, content=excluded.content,
                   memory_type=excluded.memory_type,tags_json=excluded.tags_json,source=excluded.source,
                   importance=excluded.importance,confidence=excluded.confidence,pinned=excluded.pinned,
                   archived=excluded.archived,updated_at=excluded.updated_at""",
                tuple(row[k] for k in required) + (row.get("last_accessed_at"),),
            )
            counts["memories"] += 1
        for row in payload.get("vocabulary", []):
            required = ("id", "word", "language", "translation", "example", "notes", "tags_json", "current_total_hours", "review_count", "next_review_at", "mastered", "created_at", "updated_at")
            if any(k not in row for k in required):
                continue
            conn.execute(
                """INSERT INTO vocabulary VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)
                   ON CONFLICT(id) DO UPDATE SET word=excluded.word, language=excluded.language,
                   translation=excluded.translation,example=excluded.example,notes=excluded.notes,
                   tags_json=excluded.tags_json,current_total_hours=excluded.current_total_hours,
                   review_count=excluded.review_count,next_review_at=excluded.next_review_at,
                   mastered=excluded.mastered,updated_at=excluded.updated_at""",
                tuple(row[k] for k in required),
            )
            counts["vocabulary"] += 1
        for row in payload.get("review_events", []):
            required = ("id", "vocabulary_id", "grade", "old_total_hours", "new_total_hours", "gap_hours", "reviewed_at", "next_review_at", "mastered")
            if any(k not in row for k in required):
                continue
            conn.execute(
                "INSERT OR IGNORE INTO review_events VALUES (?,?,?,?,?,?,?,?,?)",
                tuple(row[k] for k in required),
            )
            counts["review_events"] += 1
    return counts
