from __future__ import annotations

import os
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
try:
    from dotenv import load_dotenv
    load_dotenv(PROJECT_ROOT / ".env")
except ImportError:
    pass
DATA_DIR = Path(os.getenv("MEMORY_DATA_DIR", PROJECT_ROOT / "data")).expanduser().resolve()
DATA_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH = Path(os.getenv("MEMORY_DB_PATH", DATA_DIR / "memory.db")).expanduser().resolve()
API_HOST = os.getenv("MEMORY_HOST", "127.0.0.1")
API_PORT = int(os.getenv("MEMORY_PORT", "8765"))
API_KEY = os.getenv("MEMORY_API_KEY", "").strip()
NOTION_TOKEN = os.getenv("NOTION_TOKEN", "").strip()
NOTION_DATA_SOURCE_ID = os.getenv("NOTION_DATA_SOURCE_ID", "43162b75-199f-81dc-9688-000b613e6b89").strip()
NOTION_VERSION = os.getenv("NOTION_VERSION", "2026-03-11").strip()
APP_NAME = os.getenv("MEMORY_APP_NAME", "Memory Hub")
