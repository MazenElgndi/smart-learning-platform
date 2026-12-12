from __future__ import annotations

import hmac
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .backup_service import export_backup, import_backup
from .config import API_KEY, API_HOST, API_PORT, NOTION_DATA_SOURCE_ID, NOTION_TOKEN, NOTION_VERSION, PROJECT_ROOT
from .db import connect, init_db
from .memory_service import (
    MEMORY_TYPES, build_context, create_memory, delete_memory, get_memory,
    list_memories, search_memories, update_memory, utc_now,
)
from .vocabulary_service import add_word, delete_word, get_word_history, grade_word, list_words
from .notion_srs import run_sync as run_notion_sync, test_notion_connection


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    yield


app = FastAPI(
    title="Memory Hub API",
    description="Local-first long-term memory, context retrieval and spaced-repetition API.",
    version="1.0.0",
    lifespan=lifespan,
)
app.mount("/static", StaticFiles(directory=str(PROJECT_ROOT / "static")), name="static")


@app.middleware("http")
async def api_key_guard(request: Request, call_next):
    if API_KEY and request.url.path.startswith("/api/"):
        supplied = request.headers.get("X-API-Key", "")
        if not hmac.compare_digest(supplied, API_KEY):
            from fastapi.responses import JSONResponse
            return JSONResponse(status_code=401, content={"detail": "Missing or invalid API key"})
    return await call_next(request)


class MemoryCreate(BaseModel):
    title: str = Field(min_length=1, max_length=300)
    content: str = Field(min_length=1, max_length=100_000)
    memory_type: str = "note"
    tags: list[str] = Field(default_factory=list)
    source: str = "manual"
    importance: int = Field(default=3, ge=1, le=5)
    confidence: float = Field(default=1.0, ge=0.0, le=1.0)
    pinned: bool = False


class MemoryUpdate(BaseModel):
    title: str | None = Field(default=None, max_length=300)
    content: str | None = Field(default=None, max_length=100_000)
    memory_type: str | None = None
    tags: list[str] | None = None
    source: str | None = None
    importance: int | None = Field(default=None, ge=1, le=5)
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    pinned: bool | None = None
    archived: bool | None = None


class ContextRequest(BaseModel):
    query: str = Field(min_length=1, max_length=10_000)
    limit: int = Field(default=8, ge=1, le=30)


class WordCreate(BaseModel):
    word: str = Field(min_length=1, max_length=300)
    language: str = Field(min_length=1, max_length=80)
    translation: str = Field(default="", max_length=1000)
    example: str = Field(default="", max_length=3000)
    notes: str = Field(default="", max_length=5000)
    tags: list[str] = Field(default_factory=list)


class WordGrade(BaseModel):
    grade: int = Field(ge=1, le=5)


class BackupImport(BaseModel):
    backup: dict[str, Any]


class NotionSyncRequest(BaseModel):
    dry_run: bool = True


class NotionTestRequest(BaseModel):
    verify_write: bool = False


@app.get("/", include_in_schema=False)
async def dashboard():
    return FileResponse(PROJECT_ROOT / "templates" / "index.html")


@app.get("/api/health")
async def health():
    return {"status": "ok", "service": "memory-hub", "version": "1.0.0"}


@app.get("/api/config")
async def client_config():
    return {"api_key_required": bool(API_KEY), "memory_types": sorted(MEMORY_TYPES), "notion_configured": bool(NOTION_TOKEN), "notion_data_source_id": NOTION_DATA_SOURCE_ID}


@app.get("/api/stats")
async def stats():
    with connect() as conn:
        memories = conn.execute("SELECT COUNT(*) FROM memories WHERE archived=0").fetchone()[0]
        words = conn.execute("SELECT COUNT(*) FROM vocabulary WHERE mastered=0").fetchone()[0]
        mastered = conn.execute("SELECT COUNT(*) FROM vocabulary WHERE mastered=1").fetchone()[0]
        due = conn.execute(
            "SELECT COUNT(*) FROM vocabulary WHERE mastered=0 AND next_review_at IS NOT NULL AND next_review_at<=?",
            (utc_now(),),
        ).fetchone()[0]
    return {"memories": memories, "active_words": words,
            "mastered_words": mastered, "due_reviews": due}


@app.get("/api/memories")
async def memories(q: str = "", memory_type: str | None = None,
                   include_archived: bool = False, limit: int = 100):
    if q.strip():
        return search_memories(q, limit=limit, memory_types=[memory_type] if memory_type else None)
    return list_memories(limit=limit, memory_type=memory_type, include_archived=include_archived)


@app.post("/api/memories", status_code=201)
async def create_memory_endpoint(payload: MemoryCreate):
    try:
        return create_memory(**payload.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.get("/api/memories/{memory_id}")
async def memory_detail(memory_id: str):
    item = get_memory(memory_id)
    if item is None:
        raise HTTPException(status_code=404, detail="Memory not found")
    return item


@app.patch("/api/memories/{memory_id}")
async def patch_memory(memory_id: str, payload: MemoryUpdate):
    try:
        item = update_memory(memory_id, payload.model_dump(exclude_unset=True))
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if item is None:
        raise HTTPException(status_code=404, detail="Memory not found")
    return item


@app.delete("/api/memories/{memory_id}")
async def remove_memory(memory_id: str):
    if not delete_memory(memory_id):
        raise HTTPException(status_code=404, detail="Memory not found")
    return {"deleted": True, "id": memory_id}


@app.post("/api/context")
async def retrieve_context(payload: ContextRequest):
    return build_context(payload.query, limit=payload.limit)


@app.get("/api/vocabulary")
async def vocabulary(due_only: bool = False, language: str | None = None,
                     include_mastered: bool = False, limit: int = 250):
    return list_words(due_only=due_only, language=language,
                      include_mastered=include_mastered, limit=limit)


@app.post("/api/vocabulary", status_code=201)
async def create_vocabulary(payload: WordCreate):
    try:
        return add_word(**payload.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.get("/api/review/due")
async def due_reviews(limit: int = 100):
    return list_words(due_only=True, limit=limit)


@app.post("/api/vocabulary/{word_id}/review")
async def review_vocabulary(word_id: str, payload: WordGrade):
    try:
        result = grade_word(word_id, payload.grade)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    if result is None:
        raise HTTPException(status_code=404, detail="Vocabulary item not found")
    return result


@app.get("/api/vocabulary/{word_id}/history")
async def vocabulary_history(word_id: str):
    return get_word_history(word_id)


@app.delete("/api/vocabulary/{word_id}")
async def remove_vocabulary(word_id: str):
    if not delete_word(word_id):
        raise HTTPException(status_code=404, detail="Vocabulary item not found")
    return {"deleted": True, "id": word_id}


@app.get("/api/notion/status")
async def notion_status():
    return {
        "configured": bool(NOTION_TOKEN),
        "data_source_id": NOTION_DATA_SOURCE_ID,
        "api_version": NOTION_VERSION,
        "connection": "not tested",
        "message": "Add NOTION_TOKEN to .env to connect this local application to your Notion workspace." if not NOTION_TOKEN else "Credentials are present; run the connection test.",
    }


@app.post("/api/notion/test")
async def notion_test(payload: NotionTestRequest):
    try:
        return test_notion_connection(verify_write=payload.verify_write)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.post("/api/notion/sync")
async def notion_sync(payload: NotionSyncRequest):
    try:
        return run_notion_sync(dry_run=payload.dry_run)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.get("/api/backup/export")
async def backup_export():
    return export_backup()


@app.post("/api/backup/import")
async def backup_import(payload: BackupImport):
    try:
        return import_backup(payload.backup)
    except (ValueError, TypeError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


def run() -> None:
    import uvicorn
    uvicorn.run("memory_os.main:app", host=API_HOST, port=API_PORT, reload=False)


if __name__ == "__main__":
    run()
