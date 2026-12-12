from __future__ import annotations

import json
import re
import sqlite3
import uuid
from datetime import datetime, timezone
from typing import Any

from .db import connect

MEMORY_TYPES = {
    "fact", "note", "preference", "decision", "project", "conversation",
    "task", "learning", "goal", "vocabulary", "source",
}


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _row_to_memory(row: sqlite3.Row | None) -> dict[str, Any] | None:
    if row is None:
        return None
    item = dict(row)
    item["tags"] = json.loads(item.pop("tags_json", "[]"))
    item["pinned"] = bool(item["pinned"])
    item["archived"] = bool(item["archived"])
    return item


def create_memory(
    *, title: str, content: str, memory_type: str = "note", tags: list[str] | None = None,
    source: str = "manual", importance: int = 3, confidence: float = 1.0,
    pinned: bool = False, db_path: str | None = None,
) -> dict[str, Any]:
    title = title.strip()
    content = content.strip()
    if not title or not content:
        raise ValueError("title and content are required")
    if memory_type not in MEMORY_TYPES:
        raise ValueError(f"memory_type must be one of: {', '.join(sorted(MEMORY_TYPES))}")
    if not 1 <= int(importance) <= 5:
        raise ValueError("importance must be between 1 and 5")
    if not 0 <= float(confidence) <= 1:
        raise ValueError("confidence must be between 0 and 1")
    clean_tags = sorted({str(t).strip() for t in (tags or []) if str(t).strip()})
    now, memory_id = utc_now(), str(uuid.uuid4())
    with connect(db_path) as conn:
        conn.execute(
            """INSERT INTO memories
               (id,title,content,memory_type,tags_json,source,importance,confidence,pinned,created_at,updated_at)
               VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
            (memory_id, title, content, memory_type, json.dumps(clean_tags, ensure_ascii=False),
             source.strip() or "manual", int(importance), float(confidence), int(pinned), now, now),
        )
        row = conn.execute("SELECT * FROM memories WHERE id=?", (memory_id,)).fetchone()
    return _row_to_memory(row)  # type: ignore[return-value]


def get_memory(memory_id: str, db_path: str | None = None) -> dict[str, Any] | None:
    with connect(db_path) as conn:
        conn.execute("UPDATE memories SET last_accessed_at=? WHERE id=?", (utc_now(), memory_id))
        row = conn.execute("SELECT * FROM memories WHERE id=?", (memory_id,)).fetchone()
    return _row_to_memory(row)


def list_memories(*, limit: int = 100, memory_type: str | None = None,
                  include_archived: bool = False, db_path: str | None = None) -> list[dict[str, Any]]:
    limit = max(1, min(int(limit), 500))
    clauses, params = [], []
    if not include_archived:
        clauses.append("archived=0")
    if memory_type:
        clauses.append("memory_type=?")
        params.append(memory_type)
    where = " WHERE " + " AND ".join(clauses) if clauses else ""
    with connect(db_path) as conn:
        rows = conn.execute(
            f"SELECT * FROM memories{where} ORDER BY pinned DESC, importance DESC, updated_at DESC LIMIT ?",
            (*params, limit),
        ).fetchall()
    return [_row_to_memory(row) for row in rows]  # type: ignore[misc]


def search_memories(query: str, *, limit: int = 10, memory_types: list[str] | None = None,
                    db_path: str | None = None) -> list[dict[str, Any]]:
    limit = max(1, min(int(limit), 100))
    terms = re.findall(r"[\w\u0600-\u06FF]+", query, flags=re.UNICODE)
    if not terms:
        return list_memories(limit=limit, db_path=db_path)
    # Quote tokens to prevent user text from becoming FTS5 query syntax.
    match_query = " AND ".join(f'"{term.replace(chr(34), chr(34)*2)}"*' for term in terms[:12])
    type_filter = ""
    params: list[Any] = [match_query]
    if memory_types:
        placeholders = ",".join("?" for _ in memory_types)
        type_filter = f" AND m.memory_type IN ({placeholders})"
        params.extend(memory_types)
    params.append(limit)
    with connect(db_path) as conn:
        try:
            rows = conn.execute(
                f"""SELECT m.*, bm25(memories_fts, 0.0, 2.0, 1.0, 0.5) AS relevance
                    FROM memories_fts JOIN memories m ON m.id=memories_fts.memory_id
                    WHERE memories_fts MATCH ? AND m.archived=0{type_filter}
                    ORDER BY m.pinned DESC, relevance, m.importance DESC, m.updated_at DESC LIMIT ?""",
                params,
            ).fetchall()
        except sqlite3.OperationalError:
            like = "%" + "%".join(terms[:5]) + "%"
            rows = conn.execute(
                "SELECT * FROM memories WHERE archived=0 AND (title LIKE ? OR content LIKE ? OR tags_json LIKE ?) "
                "ORDER BY pinned DESC, importance DESC, updated_at DESC LIMIT ?",
                (like, like, like, limit),
            ).fetchall()
    results = []
    for row in rows:
        item = _row_to_memory(row)
        item.pop("relevance", None)
        results.append(item)
    return results


def update_memory(memory_id: str, changes: dict[str, Any], db_path: str | None = None) -> dict[str, Any] | None:
    allowed = {"title", "content", "memory_type", "tags", "source", "importance", "confidence", "pinned", "archived"}
    data = {k: v for k, v in changes.items() if k in allowed and v is not None}
    if not data:
        return get_memory(memory_id, db_path)
    if "title" in data and not str(data["title"]).strip():
        raise ValueError("title cannot be empty")
    if "content" in data and not str(data["content"]).strip():
        raise ValueError("content cannot be empty")
    if "memory_type" in data and data["memory_type"] not in MEMORY_TYPES:
        raise ValueError("invalid memory_type")
    if "importance" in data and not 1 <= int(data["importance"]) <= 5:
        raise ValueError("importance must be between 1 and 5")
    if "confidence" in data and not 0 <= float(data["confidence"]) <= 1:
        raise ValueError("confidence must be between 0 and 1")
    values, assignments = [], []
    for key, value in data.items():
        if key == "tags":
            key, value = "tags_json", json.dumps(sorted({str(t).strip() for t in value if str(t).strip()}), ensure_ascii=False)
        if key in ("pinned", "archived"):
            value = int(bool(value))
        assignments.append(f"{key}=?")
        values.append(value)
    assignments.append("updated_at=?")
    values.extend([utc_now(), memory_id])
    with connect(db_path) as conn:
        conn.execute(f"UPDATE memories SET {', '.join(assignments)} WHERE id=?", values)
        row = conn.execute("SELECT * FROM memories WHERE id=?", (memory_id,)).fetchone()
    return _row_to_memory(row)


def delete_memory(memory_id: str, db_path: str | None = None) -> bool:
    with connect(db_path) as conn:
        cur = conn.execute("DELETE FROM memories WHERE id=?", (memory_id,))
    return cur.rowcount > 0


def build_context(query: str, *, limit: int = 8, db_path: str | None = None) -> dict[str, Any]:
    results = search_memories(query, limit=limit, db_path=db_path)
    blocks = []
    for index, item in enumerate(results, start=1):
        blocks.append(
            f"[{index}] {item['title']} (type={item['memory_type']}, importance={item['importance']}, confidence={item['confidence']})\n"
            f"{item['content']}"
        )
    return {
        "query": query,
        "count": len(results),
        "context": "\n\n".join(blocks),
        "memories": results,
    }
