"""Create Supabase (PostgreSQL) tables and load the Zippto Night Owl CSVs.

Reads connection credentials strictly from .env (never hardcoded).
Uses PostgreSQL COPY FROM STDIN for fast, reliable bulk loading.
"""

from __future__ import annotations

import os
import pathlib
import sys

import psycopg
from dotenv import load_dotenv

ROOT = pathlib.Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"

DDL = """
DROP TABLE IF EXISTS orders_raw;
DROP TABLE IF EXISTS riders;
DROP TABLE IF EXISTS stores;
DROP TABLE IF EXISTS customers;
DROP TABLE IF EXISTS experiment_assignment;
DROP TABLE IF EXISTS cost_rider_by_hour;

CREATE TABLE orders_raw (
    order_id          TEXT,
    customer_id       TEXT,
    store_id          TEXT,
    rider_id          TEXT,
    city              TEXT,
    created_at        TEXT,
    source_system     TEXT,
    status            TEXT,
    gmv               NUMERIC(12, 2),
    discount          NUMERIC(12, 2),
    delivery_fee      NUMERIC(10, 2),
    promo_code        TEXT,
    promised_minutes  INTEGER,
    delivered_minutes NUMERIC(8, 2),
    is_test           BOOLEAN
);

CREATE TABLE riders (
    rider_id TEXT PRIMARY KEY,
    city     TEXT NOT NULL
);

CREATE TABLE stores (
    store_id      TEXT PRIMARY KEY,
    city          TEXT NOT NULL,
    night_enabled BOOLEAN NOT NULL
);

CREATE TABLE customers (
    customer_id TEXT PRIMARY KEY,
    city        TEXT NOT NULL,
    signup_date DATE NOT NULL
);

CREATE TABLE experiment_assignment (
    customer_id      TEXT PRIMARY KEY,
    experiment_group TEXT NOT NULL,
    assigned_at      DATE NOT NULL
);

CREATE TABLE cost_rider_by_hour (
    hour                 INTEGER PRIMARY KEY,
    rider_cost_per_order NUMERIC(10, 2) NOT NULL
);
"""

LOADS = [
    ("stores", "stores.csv"),
    ("riders", "riders.csv"),
    ("customers", "customers.csv"),
    ("experiment_assignment", "experiment_assignment.csv"),
    ("cost_rider_by_hour", "cost_rider_by_hour.csv"),
    ("orders_raw", "orders.csv"),
]

TABLE_DDL = {
    "orders_raw": """
        CREATE TABLE orders_raw (
            order_id          TEXT,
            customer_id       TEXT,
            store_id          TEXT,
            rider_id          TEXT,
            city              TEXT,
            created_at        TEXT,
            source_system     TEXT,
            status            TEXT,
            gmv               NUMERIC(12, 2),
            discount          NUMERIC(12, 2),
            delivery_fee      NUMERIC(10, 2),
            promo_code        TEXT,
            promised_minutes  INTEGER,
            delivered_minutes NUMERIC(8, 2),
            is_test           BOOLEAN
        );
    """,
    "riders": """
        CREATE TABLE riders (
            rider_id TEXT PRIMARY KEY,
            city     TEXT NOT NULL
        );
    """,
    "stores": """
        CREATE TABLE stores (
            store_id      TEXT PRIMARY KEY,
            city          TEXT NOT NULL,
            night_enabled BOOLEAN NOT NULL
        );
    """,
    "customers": """
        CREATE TABLE customers (
            customer_id TEXT PRIMARY KEY,
            city        TEXT NOT NULL,
            signup_date DATE NOT NULL
        );
    """,
    "experiment_assignment": """
        CREATE TABLE experiment_assignment (
            customer_id      TEXT PRIMARY KEY,
            experiment_group TEXT NOT NULL,
            assigned_at      DATE NOT NULL
        );
    """,
    "cost_rider_by_hour": """
        CREATE TABLE cost_rider_by_hour (
            hour                 INTEGER PRIMARY KEY,
            rider_cost_per_order NUMERIC(10, 2) NOT NULL
        );
    """,
}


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

    raise RuntimeError(
        "Missing Supabase credentials in .env. "
        "Set DATABASE_URL or SUPABASE_DB_HOST / SUPABASE_DB_PASSWORD."
    )


def copy_csv_chunked(
    cur: psycopg.Cursor,
    conn: psycopg.Connection,
    table: str,
    csv_path: pathlib.Path,
    chunk_rows: int = 50_000,
) -> int:
    """Load a CSV via chunked COPY statements so no single statement times out."""
    total = 0
    with csv_path.open("r", encoding="utf-8") as f:
        header = f.readline()
        if not header:
            return 0
        while True:
            lines = []
            for _ in range(chunk_rows):
                line = f.readline()
                if not line:
                    break
                lines.append(line)
            if not lines:
                break
            with cur.copy(
                f"COPY {table} ({header.strip()}) FROM STDIN WITH (FORMAT csv)"
            ) as copy:
                copy.write("".join(lines))
            conn.commit()
            total += len(lines)
            print(f"  ... {total:,} rows uploaded to {table}", flush=True)
    return total


def main() -> int:
    only: str | None = None
    if len(sys.argv) == 3 and sys.argv[1] == "--only":
        only = sys.argv[2]
        valid = {t for t, _ in LOADS}
        if only not in valid:
            print(f"ERROR: Unknown table '{only}'. Valid: {sorted(valid)}", file=sys.stderr)
            return 1

    targets = [(t, f) for t, f in LOADS if only is None or t == only]

    for _, filename in targets:
        path = DATA_DIR / filename
        if not path.exists():
            print(f"ERROR: Missing file {path}", file=sys.stderr)
            return 1

    print("Connecting to Supabase PostgreSQL...", flush=True)
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SET statement_timeout = '10min'")
            if only is None:
                print("Creating tables...", flush=True)
                cur.execute(DDL)
                conn.commit()
            else:
                print(f"Recreating table {only}...", flush=True)
                cur.execute(f"DROP TABLE IF EXISTS {only}")
                cur.execute(TABLE_DDL[only])
                conn.commit()

            for table, filename in targets:
                csv_path = DATA_DIR / filename
                print(f"Loading {filename} -> {table} ...", flush=True)
                copy_csv_chunked(cur, conn, table, csv_path, chunk_rows=50_000)
                cur.execute(f"SELECT COUNT(*) FROM {table}")
                count = cur.fetchone()[0]
                print(f"  Verified {count:,} rows in {table}.", flush=True)

    print("All requested tables created and loaded successfully.", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
