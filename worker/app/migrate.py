"""Apply db/migrations/*.sql in filename order, once each, each in its own transaction."""
from __future__ import annotations

import sys
from pathlib import Path
from typing import List

from sqlalchemy import create_engine, text

MIGRATIONS_DIR = Path(__file__).resolve().parents[2] / "db" / "migrations"


def migration_files(directory: Path = MIGRATIONS_DIR) -> List[Path]:
    return sorted(directory.glob("*.sql"), key=lambda p: p.name)


def apply_all(database_url: str, directory: Path = MIGRATIONS_DIR) -> List[str]:
    engine = create_engine(database_url)
    applied_now: List[str] = []
    with engine.begin() as conn:
        conn.execute(text(
            "create table if not exists schema_migrations "
            "(name text primary key, applied_at timestamptz not null default now())"
        ))
    for path in migration_files(directory):
        with engine.begin() as conn:
            done = conn.execute(
                text("select 1 from schema_migrations where name = :n"), {"n": path.name}
            ).first()
            if done:
                continue
            # psycopg runs a multi-statement string in one go via exec_driver_sql.
            conn.exec_driver_sql(path.read_text())
            conn.execute(text("insert into schema_migrations (name) values (:n)"), {"n": path.name})
            applied_now.append(path.name)
    return applied_now


if __name__ == "__main__":
    from dotenv import load_dotenv
    import os

    load_dotenv()
    url = os.environ.get("DATABASE_URL")
    if not url:
        sys.exit("DATABASE_URL is not set")
    print("applied:", apply_all(url) or "nothing new")
