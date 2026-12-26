"""Execute a SQL file against Supabase PostgreSQL using credentials from .env."""

from __future__ import annotations

import os
import pathlib
import sys

import psycopg
from dotenv import load_dotenv

ROOT = pathlib.Path(__file__).resolve().parent.parent


def get_connection() -> psycopg.Connection:
    load_dotenv(ROOT / ".env")
    host = os.getenv("SUPABASE_DB_HOST")
    port = os.getenv("SUPABASE_DB_PORT", "5432")
    dbname = os.getenv("SUPABASE_DB_NAME", "postgres")
    user = os.getenv("SUPABASE_DB_USER", "postgres")
    password = os.getenv("SUPABASE_DB_PASSWORD")

    if host and password:
        return psycopg.connect(
            host=host,
            port=int(port),
            dbname=dbname,
            user=user,
            password=password,
            sslmode="require",
            connect_timeout=15,
        )

    database_url = os.getenv("DATABASE_URL")
    if database_url:
        return psycopg.connect(database_url, connect_timeout=15)

    raise RuntimeError("Missing Supabase credentials in .env.")


def main() -> int:
    if len(sys.argv) < 2:
        print("Usage: python scripts/run_sql.py <path-to-sql-file>", file=sys.stderr)
        return 1

    sql_path = pathlib.Path(sys.argv[1])
    if not sql_path.is_absolute():
        sql_path = ROOT / sql_path
    if not sql_path.exists():
        print(f"ERROR: SQL file not found: {sql_path}", file=sys.stderr)
        return 1

    sql_text = sql_path.read_text(encoding="utf-8")
    print(f"Running {sql_path.name} on Supabase...", flush=True)

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SET statement_timeout = '10min'")
            cur.execute(sql_text)
        conn.commit()
        print("Execution committed successfully.", flush=True)

        if sql_path.name == "cleaning.sql":
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT step_order, metric, row_count, notes "
                    "FROM data_quality_summary ORDER BY step_order"
                )
                print("\n=== data_quality_summary ===", flush=True)
                for step_order, metric, row_count, notes in cur.fetchall():
                    print(f"  {step_order:2d}. {metric:<34s} {row_count:>9,}  | {notes}")

                cur.execute("SELECT DISTINCT city FROM orders_clean ORDER BY city")
                cities = [r[0] for r in cur.fetchall()]
                print(f"\nDistinct cleaned cities: {cities}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
