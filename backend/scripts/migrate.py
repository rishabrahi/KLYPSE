"""Apply SQL migrations in backend/migrations sequentially against PostgreSQL."""

from __future__ import annotations

import os
import sys
from pathlib import Path
import psycopg


def main() -> int:
    database_url = os.environ.get("DATABASE_URL", "")
    if not database_url:
        print("DATABASE_URL environment variable is required.", file=sys.stderr)
        return 1

    # Convert SQLAlchemy async DSN (postgresql+asyncpg://) to psycopg DSN
    dsn = database_url.replace("postgresql+asyncpg://", "postgresql://").replace(
        "postgresql+psycopg://", "postgresql://"
    )

    migrations_dir = Path(__file__).resolve().parent.parent / "migrations"
    files = sorted(migrations_dir.glob("*.sql"))
    if not files:
        print("No migration files found.")
        return 0

    with psycopg.connect(dsn, autocommit=False) as conn:
        with conn.cursor() as cur:
            for file in files:
                version = file.stem
                cur.execute(
                    """
                    SELECT EXISTS (
                        SELECT 1 FROM information_schema.tables
                        WHERE table_schema = 'public' AND table_name = 'schema_migrations'
                    );
                    """
                )
                has_table = cur.fetchone()[0]
                if has_table:
                    cur.execute(
                        "SELECT 1 FROM public.schema_migrations WHERE version = %s;",
                        (version,),
                    )
                    if cur.fetchone():
                        print(f"[skip] {file.name} already applied")
                        continue

                print(f"[apply] {file.name}")
                cur.execute(file.read_text(encoding="utf-8"))
                conn.commit()
    print("All migrations applied successfully.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
