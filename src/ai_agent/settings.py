import os
from pathlib import Path

DATA_DIR = Path(os.environ.get("AGENT_DATA_DIR", Path(__file__).resolve().parents[2] / "data")).resolve()

def positive_int(name, default):
    value = int(os.getenv(name, str(default)))
    if value < 1:
        raise ValueError(f"{name} must be positive")
    return value

CHAT_TIMEOUT = positive_int("CHAT_TIMEOUT_SECONDS", 180)
CHAT_SLOTS = positive_int("CHAT_CONCURRENCY", 2)
