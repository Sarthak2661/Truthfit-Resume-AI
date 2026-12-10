"""Fail abandoned analyses without automatically repeating external provider calls."""
from pathlib import Path
import sys

ROOT_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT_DIR))

from dotenv import load_dotenv  # noqa: E402
from apps.api.app.db.database import initialize_database, session_scope  # noqa: E402
from apps.api.app.db.repositories import recover_stalled_analyses  # noqa: E402


def main():
    load_dotenv(ROOT_DIR / ".env")
    initialize_database()
    with session_scope() as session:
        count = recover_stalled_analyses(session)
    print(f"Marked {count} stalled analyses failed.")


if __name__ == "__main__":
    main()
