"""Optional MCP server exposing Memory Hub tools to compatible AI clients.

Run with: python -m memory_os.mcp_server
The server uses stdio transport; the client launches it as a local process.
"""
from __future__ import annotations

from mcp.server.fastmcp import FastMCP

from .db import init_db
from .memory_service import build_context, create_memory, list_memories, search_memories
from .vocabulary_service import add_word, grade_word, list_words

init_db()
mcp = FastMCP("Memory Hub")


@mcp.tool()
def remember(title: str, content: str, memory_type: str = "note", tags: list[str] | None = None,
             importance: int = 3, confidence: float = 1.0, source: str = "mcp") -> dict:
    """Save a durable fact, preference, decision, note, or project detail."""
    return create_memory(title=title, content=content, memory_type=memory_type, tags=tags,
                         importance=importance, confidence=confidence, source=source)


@mcp.tool()
def recall(query: str, limit: int = 8) -> dict:
    """Search the user's saved long-term memories by keywords."""
    return {"query": query, "results": search_memories(query, limit=limit)}


@mcp.tool()
def get_context(query: str, limit: int = 8) -> dict:
    """Build a compact context bundle from relevant saved memories for the current task."""
    return build_context(query, limit=limit)


@mcp.tool()
def list_recent_memories(limit: int = 30, memory_type: str | None = None) -> list[dict]:
    """List recent saved memories, optionally filtered by type."""
    return list_memories(limit=limit, memory_type=memory_type)


@mcp.tool()
def add_vocabulary(word: str, language: str, translation: str = "", example: str = "",
                   notes: str = "", tags: list[str] | None = None) -> dict:
    """Add a vocabulary item; its first spaced review is scheduled one hour later."""
    return add_word(word=word, language=language, translation=translation, example=example,
                    notes=notes, tags=tags)


@mcp.tool()
def get_due_reviews(limit: int = 100) -> list[dict]:
    """Return vocabulary items whose next review time has arrived."""
    return list_words(due_only=True, limit=limit)


@mcp.tool()
def grade_review(word_id: str, grade: int) -> dict | None:
    """Grade a vocabulary review from 1 (forgot) to 5 (easy/mastery progression)."""
    return grade_word(word_id, grade)


if __name__ == "__main__":
    mcp.run(transport="stdio")
