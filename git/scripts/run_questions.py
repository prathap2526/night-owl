"""Run sql/questions.sql on Supabase and export results/answers.csv + diagnostics."""

from __future__ import annotations

import csv
import os
import pathlib

import psycopg
from dotenv import load_dotenv

ROOT = pathlib.Path(__file__).resolve().parent.parent
SQL_PATH = ROOT / "sql" / "questions.sql"
OUT_CSV = ROOT / "results" / "answers.csv"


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
    OUT_CSV.parent.mkdir(parents=True, exist_ok=True)
    sql_text = SQL_PATH.read_text(encoding="utf-8")

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SET statement_timeout = '10min'")
            cur.execute(sql_text)
            cur.execute(
                "SELECT question_no, question, answer, notes "
                "FROM question_answers ORDER BY question_no"
            )
            rows = cur.fetchall()
            cols = [desc.name for desc in cur.description]

            # Save results/answers.csv
            with OUT_CSV.open("w", encoding="utf-8", newline="") as f:
                writer = csv.writer(f)
                writer.writerow(cols)
                writer.writerows(rows)

            print("=== The 12 Answers (saved to results/answers.csv) ===")
            for qno, q, a, notes in rows:
                print(f"Q{qno:2d}: {q}")
                print(f"     -> {a}")
                if notes:
                    print(f"     [{notes}]")

            # Also check empty store-nights and non-night-enabled stores placing night orders
            cur.execute("""
                SELECT
                    COUNT(*) AS total_store_nights,
                    COUNT(*) FILTER (WHERE COALESCE(o.orders, 0) = 0) AS empty_store_nights,
                    SUM(COALESCE(o.orders, 0)) AS orders_at_night_enabled
                FROM night_store_calendar nsc
                LEFT JOIN (
                    SELECT store_id, order_date_ist, COUNT(*) AS orders
                    FROM orders_delivered
                    WHERE is_since_launch = TRUE AND is_night = TRUE
                    GROUP BY store_id, order_date_ist
                ) o ON nsc.store_id = o.store_id AND nsc.night_date = o.order_date_ist
            """)
            print("\nNight store calendar check (total, empty, orders_at_night_enabled):", cur.fetchone())

            cur.execute("""
                SELECT COUNT(*) FROM orders_delivered d
                JOIN stores s ON d.store_id = s.store_id
                WHERE d.is_since_launch = TRUE AND d.is_night = TRUE AND s.night_enabled = FALSE
            """)
            print("Night orders at non-night-enabled stores:", cur.fetchone()[0])

            cur.execute("""
                SELECT COUNT(*) FROM orders_delivered d
                LEFT JOIN experiment_assignment ea ON d.customer_id = ea.customer_id
                WHERE d.is_since_launch = TRUE AND d.is_night = TRUE AND ea.customer_id IS NULL
            """)
            print("Night orders missing experiment_assignment:", cur.fetchone()[0])

        conn.commit()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
