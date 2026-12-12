# REST API

Base URL: `http://127.0.0.1:8765`

When `MEMORY_API_KEY` is set, send `X-API-Key: <key>` on every `/api/*` request.

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/api/health` | Health check |
| GET | `/api/stats` | Memory and review counts |
| GET | `/api/memories?q=...` | Search or list memories |
| POST | `/api/memories` | Save a memory |
| GET | `/api/memories/{id}` | Read one memory |
| PATCH | `/api/memories/{id}` | Update or archive a memory |
| DELETE | `/api/memories/{id}` | Delete a memory |
| POST | `/api/context` | Retrieve a context bundle |
| GET | `/api/vocabulary` | List vocabulary |
| POST | `/api/vocabulary` | Add a word |
| GET | `/api/review/due` | List due reviews |
| POST | `/api/vocabulary/{id}/review` | Grade a word from 1 to 5 |
| GET | `/api/vocabulary/{id}/history` | Read review history |
| DELETE | `/api/vocabulary/{id}` | Delete a word and its history |
| GET | `/api/backup/export` | Export a JSON backup |
| POST | `/api/backup/import` | Import a JSON backup |

Interactive OpenAPI docs are available at `/docs`.

## Example: save a memory

```bash
curl -X POST http://127.0.0.1:8765/api/memories \\
  -H 'Content-Type: application/json' \\
  -d '{"title":"German B2 goal","content":"Reach B2 and review vocabulary daily","memory_type":"goal","tags":["German","B2"],"importance":5}'
```

Supported memory types: `fact`, `note`, `preference`, `decision`, `project`, `conversation`, `task`, `learning`, `goal`, `vocabulary`, and `source`.

## Example: retrieve context

```bash
curl -X POST http://127.0.0.1:8765/api/context \\
  -H 'Content-Type: application/json' \\
  -d '{"query":"German study plan and B2 target","limit":8}'
```
