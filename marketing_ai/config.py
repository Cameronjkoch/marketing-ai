import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

# On a host, STORAGE_DIR points at a persistent disk so drafts, clients and contact
# lists survive restarts and redeploys. Locally it's unset and everything lives in the repo folder.
STORAGE_DIR = Path(os.getenv("STORAGE_DIR")) if os.getenv("STORAGE_DIR") else ROOT
CLIENTS_DIR = STORAGE_DIR / "clients"
DATA_DIR = STORAGE_DIR / "data"
EXPORTS_DIR = STORAGE_DIR / "exports"
DB_PATH = DATA_DIR / "drafts.db"

PRODUCTION = os.getenv("APP_ENV", "").lower() == "production"
APP_PASSWORD = os.getenv("APP_PASSWORD", "")
SECRET_KEY = os.getenv("SECRET_KEY", "")
PUBLIC_URL = os.getenv("PUBLIC_URL", "").strip().rstrip("/")  # e.g. https://app.ravenmarkx.com, used in emailed links


def seed_storage():
    """First boot on a fresh disk: copy the clients that ship with the code. Never overwrites."""
    if STORAGE_DIR == ROOT:
        return
    for src in (ROOT / "clients").iterdir():
        dest = CLIENTS_DIR / src.name
        if src.is_dir() and not dest.exists():
            import shutil
            shutil.copytree(src, dest)
    DATA_DIR.mkdir(parents=True, exist_ok=True)

MODEL = os.getenv("MARKETING_AI_MODEL", "claude-opus-5-5")
WORKSPACE_ID = os.getenv("ANTHROPIC_WORKSPACE_ID", "").strip()


def mock_mode() -> bool:
    return os.getenv("MARKETING_AI_MOCK", "0") == "1"
