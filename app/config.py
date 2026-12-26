import os
from pathlib import Path

DATABASE_URL = os.environ.get("DATABASE_URL", "postgresql://datarescue:dev-only@localhost:5434/datarescue")
UPLOAD_DIR = Path(os.environ.get("UPLOAD_DIR", "uploads"))
MAX_UPLOAD_BYTES = int(os.environ.get("MAX_UPLOAD_MB", "20")) * 1024 * 1024
MAX_ROWS = int(os.environ.get("MAX_ROWS", "100000"))
MAX_ATTEMPTS = 3
