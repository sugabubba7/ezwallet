"""Local convenience: read tracker/.env.local (git-ignored) if it exists. Real environment variables win, so on Render, where
the file does not exist, the dashboard's settings are what the services see."""
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]


def load_local_env() -> None:
    load_dotenv(ROOT / "tracker" / ".env.local", override=False)
