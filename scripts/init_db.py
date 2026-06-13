from __future__ import annotations

from pathlib import Path

from app.db import engine


def main() -> None:
    migration = Path("migrations/001_schema.sql").read_text(encoding="utf-8")
    with engine.begin() as conn:
        conn.exec_driver_sql(migration)
    print("Database schema is ready.")


if __name__ == "__main__":
    main()
