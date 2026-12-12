# MCP connection

The optional MCP server exposes tools for an AI client that supports launching a local MCP process over stdio.

Install optional requirements:

```bash
pip install -r requirements-mcp.txt
```

Run it from the project folder:

```bash
python -m memory_os.mcp_server
```

Example client configuration (adapt the file path and Python executable to your machine):

```json
{
  "mcpServers": {
    "memory-hub": {
      "command": "/absolute/path/to/external-memory-system/.venv/bin/python",
      "args": ["-m", "memory_os.mcp_server"],
      "cwd": "/absolute/path/to/external-memory-system"
    }
  }
}
```

Available tools:

- `remember`: save a durable memory.
- `recall`: search saved memories.
- `get_context`: return source memories plus a compact context string.
- `list_recent_memories`: list recent items.
- `add_vocabulary`: add a word and schedule its first review in one hour.
- `get_due_reviews`: list due words.
- `grade_review`: record a 1–5 grade and compute the next review.

MCP compatibility does not automatically connect this local process to every AI product. Use the MCP connection settings supported by the specific client; do not expose the local process or database publicly just to make a connection.
