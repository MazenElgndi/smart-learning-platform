# Architecture

Memory Hub is a local-first, single-user application. It has four layers:

1. **SQLite storage** — durable memories, vocabulary and immutable review events. SQLite FTS5 indexes memory titles, content and tags.
2. **Domain services** — validation, memory CRUD/search, context assembly and the spaced-repetition formula.
3. **FastAPI** — browser UI endpoints, JSON REST API, backup import/export and health checks.
4. **MCP server** — optional stdio tools for MCP-compatible AI clients (`remember`, `recall`, `get_context`, vocabulary add/review tools).

## Data model

- `memories`: fact, note, preference, decision, project, conversation, task, learning, goal, or source.
- `vocabulary`: current learning state and next due time for each word.
- `review_events`: immutable record of every grade and the interval calculation that followed it.
- `memories_fts`: full-text search index maintained by SQLite triggers.

## Retrieval lifecycle

1. A user asks a question in the context panel or through the MCP `get_context` tool.
2. The query is tokenized and searched against the FTS5 index.
3. Results are ranked, with pinned and high-importance memories prioritized.
4. The system returns both source records and one copy-ready context string. It does not silently rewrite the stored memory.

## Privacy and deployment

- The server binds to `127.0.0.1` by default and stores data in `data/memory.db`.
- `.env` is ignored by Git. Never commit API keys or the SQLite database.
- If exposing the API beyond localhost, set `MEMORY_API_KEY`, use HTTPS through a trusted reverse proxy, and restrict network access.
- Export backups regularly. Deleting a memory removes it from the active FTS index; backups remain separate files under the user's control.
