import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

CLIENTS_DIR = ROOT / "clients"
DATA_DIR = ROOT / "data"
EXPORTS_DIR = ROOT / "exports"
DB_PATH = DATA_DIR / "drafts.db"

MODEL = os.getenv("MARKETING_AI_MODEL", "claude-opus-5-5")
WORKSPACE_ID = os.getenv("ANTHROPIC_WORKSPACE_ID", "").strip()


def mock_mode() -> bool:
    return os.getenv("MARKETING_AI_MOCK", "0") == "1"
