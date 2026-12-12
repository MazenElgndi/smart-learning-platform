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
APP_NAME = os.getenv("MEMORY_APP_NAME", "Memory Hub")
