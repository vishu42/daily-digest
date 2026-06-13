from __future__ import annotations

from pathlib import Path

from app.db import engine


def main() -> None:
    seed_sql = Path("seeds/sources.sql").read_text(encoding="utf-8")
    with engine.begin() as conn:
        conn.exec_driver_sql(seed_sql)
    print("Seed sources loaded.")


if __name__ == "__main__":
    main()
