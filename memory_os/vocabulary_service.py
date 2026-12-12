from __future__ import annotations

import json
import sqlite3
import uuid
from datetime import datetime, timezone
from typing import Any

from .db import connect
from .memory_service import utc_now
from .srs import apply_grade, first_review_at, next_review_at


def _word_row(row: sqlite3.Row | None) -> dict[str, Any] | None:
    if row is None:
        return None
    value = dict(row)
    value["tags"] = json.loads(value.pop("tags_json", "[]"))
    value["mastered"] = bool(value["mastered"])
    return value


def add_word(*, word: str, language: str, translation: str = "", example: str = "",
             notes: str = "", tags: list[str] | None = None, db_path: str | None = None) -> dict[str, Any]:
    word, language = word.strip(), language.strip()
    if not word or not language:
        raise ValueError("word and language are required")
    now = utc_now()
    created = datetime.fromisoformat(now)
    due = first_review_at(created).isoformat()
    word_id = str(uuid.uuid4())
    clean_tags = sorted({str(t).strip() for t in (tags or []) if str(t).strip()})
    with connect(db_path) as conn:
        conn.execute(
            """INSERT INTO vocabulary
               (id,word,language,translation,example,notes,tags_json,current_total_hours,review_count,next_review_at,mastered,created_at,updated_at)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (word_id, word, language, translation.strip(), example.strip(), notes.strip(),
             json.dumps(clean_tags, ensure_ascii=False), 1.0, 0, due, 0, now, now),
        )
        row = conn.execute("SELECT * FROM vocabulary WHERE id=?", (word_id,)).fetchone()
    return _word_row(row)  # type: ignore[return-value]


def list_words(*, due_only: bool = False, language: str | None = None,
               include_mastered: bool = False, limit: int = 250, db_path: str | None = None) -> list[dict[str, Any]]:
    clauses, params = [], []
    if not include_mastered:
        clauses.append("mastered=0")
    if due_only:
        clauses.append("next_review_at IS NOT NULL AND next_review_at<=?")
        params.append(utc_now())
    if language:
        clauses.append("language=?")
        params.append(language)
    where = " WHERE " + " AND ".join(clauses) if clauses else ""
    params.append(max(1, min(int(limit), 1000)))
    with connect(db_path) as conn:
        rows = conn.execute(f"SELECT * FROM vocabulary{where} ORDER BY next_review_at IS NULL, next_review_at LIMIT ?", params).fetchall()
    return [_word_row(row) for row in rows]  # type: ignore[misc]


def grade_word(word_id: str, grade: int, *, reviewed_at: datetime | None = None,
               db_path: str | None = None) -> dict[str, Any] | None:
    current = reviewed_at or datetime.now(timezone.utc)
    if current.tzinfo is None:
        current = current.replace(tzinfo=timezone.utc)
    now = current.astimezone(timezone.utc)
    with connect(db_path) as conn:
        row = conn.execute("SELECT * FROM vocabulary WHERE id=?", (word_id,)).fetchone()
        if row is None:
            return None
        if row["mastered"]:
            raise ValueError("this word is already mastered")
        old_total = float(row["current_total_hours"] or 1.0)
        result = apply_grade(old_total, int(grade))
        due = None if result.mastered else next_review_at(result.gap_hours, now).isoformat()
        now_s = now.isoformat()
        conn.execute(
            """UPDATE vocabulary SET current_total_hours=?, review_count=review_count+1,
               next_review_at=?, mastered=?, updated_at=? WHERE id=?""",
            (result.new_total_hours, due, int(result.mastered), now_s, word_id),
        )
        conn.execute(
            """INSERT INTO review_events
               (id,vocabulary_id,grade,old_total_hours,new_total_hours,gap_hours,reviewed_at,next_review_at,mastered)
               VALUES (?,?,?,?,?,?,?,?,?)""",
            (str(uuid.uuid4()), word_id, int(grade), result.old_total_hours, result.new_total_hours,
             result.gap_hours, now_s, due, int(result.mastered)),
        )
        updated = conn.execute("SELECT * FROM vocabulary WHERE id=?", (word_id,)).fetchone()
    item = _word_row(updated)
    item["last_grade"] = int(grade)
    item["last_gap_hours"] = result.gap_hours
    return item  # type: ignore[return-value]


def get_word_history(word_id: str, db_path: str | None = None) -> list[dict[str, Any]]:
    with connect(db_path) as conn:
        rows = conn.execute("SELECT * FROM review_events WHERE vocabulary_id=? ORDER BY reviewed_at DESC", (word_id,)).fetchall()
    return [dict(row) for row in rows]


def delete_word(word_id: str, db_path: str | None = None) -> bool:
    with connect(db_path) as conn:
        cur = conn.execute("DELETE FROM vocabulary WHERE id=?", (word_id,))
    return cur.rowcount > 0
