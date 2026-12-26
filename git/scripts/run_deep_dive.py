"""Compute verified unit-economics and experiment statistics from Supabase.

Reads credentials strictly from .env and saves CSV summaries to results/.
No hardcoded numbers; every statistic is computed directly from cleaned tables.
"""

from __future__ import annotations

import math
import os
import pathlib

import pandas as pd
import psycopg
from dotenv import load_dotenv

ROOT = pathlib.Path(__file__).resolve().parent.parent
RESULTS = ROOT / "results"


def get_connection() -> psycopg.Connection:
    load_dotenv(ROOT / ".env")
    return psycopg.connect(
        host=os.getenv("SUPABASE_DB_HOST"),
        port=int(os.getenv("SUPABASE_DB_PORT", "5432")),
        dbname=os.getenv("SUPABASE_DB_NAME", "postgres"),
        user=os.getenv("SUPABASE_DB_USER", "postgres"),
        password=os.getenv("SUPABASE_DB_PASSWORD"),
        sslmode="require",
        connect_timeout=15,
    )


def norm_cdf(x: float) -> float:
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def two_sided_p(z: float) -> float:
    return 2.0 * (1.0 - norm_cdf(abs(z)))


def main() -> int:
    RESULTS.mkdir(parents=True, exist_ok=True)
    with get_connection() as conn:
        # 1. Data quality summary
        dq = pd.read_sql(
            "SELECT step_order, metric, row_count, notes "
            "FROM data_quality_summary ORDER BY step_order",
            conn,
        )
        dq.to_csv(RESULTS / "data_quality.csv", index=False)

        # 2. Unit economics build-up: night vs day (overall)
        ue_band = pd.read_sql("""
            WITH base AS (
                SELECT
                    d.hour_band,
                    d.is_night,
                    d.gmv,
                    d.discount,
                    d.delivery_fee,
                    0.22 * (d.gmv - d.discount) + d.delivery_fee AS net_revenue,
                    c.rider_cost_per_order AS rider_cost,
                    7.00::NUMERIC AS packaging_cost,
                    d.is_on_time,
                    ABS(COALESCE(r.gmv, 0)) AS refunded_gmv
                FROM orders_delivered d
                JOIN cost_rider_by_hour c ON d.order_hour_ist = c.hour
                LEFT JOIN orders_refunds r ON d.base_order_id = r.base_order_id
                WHERE d.is_since_launch = TRUE
            ),
            store_cost AS (
                SELECT SUM(night_store_cost) AS total_cost FROM night_store_calendar
            )
            SELECT
                b.hour_band,
                COUNT(*) AS orders,
                ROUND(AVG(b.gmv), 2) AS avg_gmv,
                ROUND(AVG(b.discount), 2) AS avg_discount,
                ROUND(AVG(b.delivery_fee), 2) AS avg_delivery_fee,
                ROUND(AVG(b.net_revenue), 2) AS avg_net_revenue,
                ROUND(AVG(b.rider_cost), 2) AS avg_rider_cost,
                ROUND(AVG(b.packaging_cost), 2) AS avg_packaging_cost,
                ROUND(AVG(b.net_revenue - b.rider_cost - b.packaging_cost), 2) AS avg_var_margin,
                CASE WHEN BOOL_OR(b.is_night) THEN (SELECT total_cost FROM store_cost) ELSE 0 END AS total_night_store_cost,
                ROUND(
                    (SUM(b.net_revenue - b.rider_cost - b.packaging_cost)
                     - CASE WHEN BOOL_OR(b.is_night) THEN (SELECT total_cost FROM store_cost) ELSE 0 END) / COUNT(*),
                    2
                ) AS avg_cm_per_order,
                ROUND(
                    SUM(b.net_revenue - b.rider_cost - b.packaging_cost)
                    - CASE WHEN BOOL_OR(b.is_night) THEN (SELECT total_cost FROM store_cost) ELSE 0 END,
                    2
                ) AS total_cm,
                ROUND(SUM(b.refunded_gmv), 2) AS total_refunded_gmv,
                ROUND(100.0 * SUM(b.refunded_gmv) / SUM(b.gmv), 2) AS refund_rate_pct,
                ROUND(100.0 * AVG(CASE WHEN b.is_on_time THEN 1.0 ELSE 0.0 END), 2) AS on_time_pct
            FROM base b
            GROUP BY b.hour_band
            ORDER BY b.hour_band DESC
        """, conn)
        ue_band.to_csv(RESULTS / "unit_economics_by_band.csv", index=False)

        # 3. Night unit economics by city
        ue_city = pd.read_sql("""
            WITH base AS (
                SELECT
                    d.city,
                    d.gmv,
                    d.discount,
                    d.delivery_fee,
                    0.22 * (d.gmv - d.discount) + d.delivery_fee AS net_revenue,
                    c.rider_cost_per_order AS rider_cost,
                    7.00::NUMERIC AS packaging_cost,
                    d.is_on_time,
                    ABS(COALESCE(r.gmv, 0)) AS refunded_gmv
                FROM orders_delivered d
                JOIN cost_rider_by_hour c ON d.order_hour_ist = c.hour
                LEFT JOIN orders_refunds r ON d.base_order_id = r.base_order_id
                WHERE d.is_since_launch = TRUE AND d.is_night = TRUE
            ),
            csc AS (
                SELECT city, SUM(night_store_cost) AS store_cost, COUNT(*) AS store_nights
                FROM night_store_calendar
                GROUP BY city
            )
            SELECT
                b.city,
                COUNT(*) AS night_orders,
                csc.store_nights,
                ROUND(COUNT(*)::NUMERIC / csc.store_nights, 2) AS orders_per_store_night,
                ROUND(AVG(b.gmv), 2) AS avg_gmv,
                ROUND(AVG(b.discount), 2) AS avg_discount,
                ROUND(AVG(b.delivery_fee), 2) AS avg_delivery_fee,
                ROUND(AVG(b.net_revenue), 2) AS avg_net_revenue,
                ROUND(AVG(b.rider_cost), 2) AS avg_rider_cost,
                ROUND(AVG(b.packaging_cost), 2) AS avg_packaging_cost,
                ROUND(AVG(b.net_revenue - b.rider_cost - b.packaging_cost), 2) AS avg_var_margin,
                ROUND(csc.store_cost / COUNT(*), 2) AS avg_store_cost_per_order,
                csc.store_cost AS total_store_cost,
                ROUND((SUM(b.net_revenue - b.rider_cost - b.packaging_cost) - csc.store_cost) / COUNT(*), 2) AS cm_per_night_order,
                ROUND(SUM(b.net_revenue - b.rider_cost - b.packaging_cost) - csc.store_cost, 2) AS total_night_cm,
                ROUND(100.0 * AVG(CASE WHEN b.is_on_time THEN 1.0 ELSE 0.0 END), 2) AS on_time_pct,
                ROUND(100.0 * SUM(b.refunded_gmv) / SUM(b.gmv), 2) AS refund_rate_pct
            FROM base b
            JOIN csc ON b.city = csc.city
            GROUP BY b.city, csc.store_cost, csc.store_nights
            ORDER BY cm_per_night_order ASC
        """, conn)
        ue_city.to_csv(RESULTS / "unit_economics_night_by_city.csv", index=False)

        # 4. City night order total margin & break-even orders/store-night
        # 5. Experiment user-level metrics (for proper Welch t-test & proportion z-test)
        exp_users = pd.read_sql("""
            WITH user_night AS (
                SELECT
                    d.customer_id,
                    COUNT(*) AS night_orders,
                    SUM(d.gmv) AS total_gmv,
                    SUM(d.discount) AS total_discount,
                    SUM(d.delivery_fee) AS total_delivery_fee,
                    SUM(0.22 * (d.gmv - d.discount) + d.delivery_fee - c.rider_cost_per_order - 7.00) AS total_var_margin
                FROM orders_delivered d
                JOIN cost_rider_by_hour c ON d.order_hour_ist = c.hour
                WHERE d.is_since_launch = TRUE AND d.is_night = TRUE
                GROUP BY d.customer_id
            )
            SELECT
                ea.customer_id,
                ea.experiment_group,
                COALESCE(un.night_orders, 0) AS night_orders,
                CASE WHEN COALESCE(un.night_orders, 0) > 0 THEN 1 ELSE 0 END AS converted,
                COALESCE(un.total_gmv, 0.0) AS total_gmv,
                COALESCE(un.total_discount, 0.0) AS total_discount,
                COALESCE(un.total_delivery_fee, 0.0) AS total_delivery_fee,
                COALESCE(un.total_var_margin, 0.0) AS total_var_margin
            FROM experiment_assignment ea
            LEFT JOIN user_night un ON ea.customer_id = un.customer_id
        """, conn)

        fd = exp_users[exp_users["experiment_group"] == "free_delivery"]
        ct = exp_users[exp_users["experiment_group"] == "control"]

        # SRM chi-square (50/50 split)
        n_fd, n_ct = len(fd), len(ct)
        n_tot = n_fd + n_ct
        exp_n = n_tot / 2.0
        chi2_srm = ((n_fd - exp_n) ** 2 / exp_n) + ((n_ct - exp_n) ** 2 / exp_n)
        # For df=1, p = erfc(sqrt(chi2/2))
        p_srm = math.erfc(math.sqrt(chi2_srm / 2.0))

        # Night orders per assigned user (Welch z-test on large n)
        def diff_stats(col: str, cond_fd=None, cond_ct=None):
            a = fd[col] if cond_fd is None else fd.loc[cond_fd, col]
            b = ct[col] if cond_ct is None else ct.loc[cond_ct, col]
            ma, mb = a.mean(), b.mean()
            va, vb = a.var(ddof=1), b.var(ddof=1)
            se = math.sqrt(va / len(a) + vb / len(b))
            diff = ma - mb
            z = diff / se if se > 0 else 0.0
            ci_lo, ci_hi = diff - 1.96 * se, diff + 1.96 * se
            p = two_sided_p(z)
            lift = (diff / mb * 100.0) if mb != 0 else float("nan")
            return ma, mb, diff, lift, ci_lo, ci_hi, z, p

        opu = diff_stats("night_orders")
        conv = diff_stats("converted")
        vmu = diff_stats("total_var_margin")
        freq = diff_stats("night_orders", fd["converted"] == 1, ct["converted"] == 1)

        # Order-level AOV & delivery_fee & variable margin by experiment group
        exp_orders = pd.read_sql("""
            SELECT
                ea.experiment_group,
                COUNT(*) AS night_orders,
                ROUND(AVG(d.gmv), 2) AS aov,
                ROUND(AVG(d.discount), 2) AS avg_discount,
                ROUND(AVG(d.delivery_fee), 2) AS avg_delivery_fee,
                ROUND(AVG(0.22 * (d.gmv - d.discount) + d.delivery_fee), 2) AS avg_net_revenue,
                ROUND(AVG(c.rider_cost_per_order), 2) AS avg_rider_cost,
                ROUND(AVG(0.22 * (d.gmv - d.discount) + d.delivery_fee - c.rider_cost_per_order - 7.00), 2) AS avg_var_margin_per_order,
                ROUND(SUM(0.22 * (d.gmv - d.discount) + d.delivery_fee - c.rider_cost_per_order - 7.00), 2) AS total_var_margin
            FROM orders_delivered d
            JOIN experiment_assignment ea ON d.customer_id = ea.customer_id
            JOIN cost_rider_by_hour c ON d.order_hour_ist = c.hour
            WHERE d.is_since_launch = TRUE AND d.is_night = TRUE
            GROUP BY ea.experiment_group
            ORDER BY ea.experiment_group DESC
        """, conn)
        exp_orders.to_csv(RESULTS / "experiment_order_metrics.csv", index=False)

        # Weekly novelty check (Weeks 9-16)
        exp_weekly = pd.read_sql("""
            WITH users AS (
                SELECT experiment_group, COUNT(*) AS assigned_users
                FROM experiment_assignment
                GROUP BY experiment_group
            ),
            wk AS (
                SELECT
                    d.week_num,
                    ea.experiment_group,
                    COUNT(*) AS night_orders
                FROM orders_delivered d
                JOIN experiment_assignment ea ON d.customer_id = ea.customer_id
                WHERE d.is_since_launch = TRUE AND d.is_night = TRUE
                GROUP BY d.week_num, ea.experiment_group
            )
            SELECT
                wk.week_num,
                MAX(wk.night_orders) FILTER (WHERE wk.experiment_group = 'free_delivery') AS fd_orders,
                MAX(wk.night_orders) FILTER (WHERE wk.experiment_group = 'control') AS ctrl_orders,
                ROUND(MAX(wk.night_orders::NUMERIC / u.assigned_users) FILTER (WHERE wk.experiment_group = 'free_delivery'), 4) AS fd_opu,
                ROUND(MAX(wk.night_orders::NUMERIC / u.assigned_users) FILTER (WHERE wk.experiment_group = 'control'), 4) AS ctrl_opu,
                ROUND(
                    100.0 * (
                        MAX(wk.night_orders::NUMERIC / u.assigned_users) FILTER (WHERE wk.experiment_group = 'free_delivery')
                        - MAX(wk.night_orders::NUMERIC / u.assigned_users) FILTER (WHERE wk.experiment_group = 'control')
                    ) / MAX(wk.night_orders::NUMERIC / u.assigned_users) FILTER (WHERE wk.experiment_group = 'control'),
                    2
                ) AS lift_pct
            FROM wk
            JOIN users u ON wk.experiment_group = u.experiment_group
            GROUP BY wk.week_num
            ORDER BY wk.week_num
        """, conn)
        exp_weekly.to_csv(RESULTS / "experiment_weekly.csv", index=False)

        # Hourly night breakdown (00, 01, 02, 03)
        hourly_night = pd.read_sql("""
            SELECT
                d.order_hour_ist,
                COUNT(*) AS orders,
                ROUND(AVG(d.gmv), 2) AS avg_gmv,
                ROUND(AVG(0.22 * (d.gmv - d.discount) + d.delivery_fee - c.rider_cost_per_order - 7.00), 2) AS avg_var_margin,
                ROUND(100.0 * AVG(CASE WHEN d.is_on_time THEN 1.0 ELSE 0.0 END), 2) AS on_time_pct
            FROM orders_delivered d
            JOIN cost_rider_by_hour c ON d.order_hour_ist = c.hour
            WHERE d.is_since_launch = TRUE AND d.is_night = TRUE
            GROUP BY d.order_hour_ist
            ORDER BY d.order_hour_ist
        """, conn)
        hourly_night.to_csv(RESULTS / "night_by_hour.csv", index=False)

        # Check randomisation balance: city distribution of experiment_assignment
        rand_city = pd.read_sql("""
            SELECT
                c.city,
                COUNT(*) FILTER (WHERE ea.experiment_group = 'free_delivery') AS fd_users,
                COUNT(*) FILTER (WHERE ea.experiment_group = 'control') AS ctrl_users,
                ROUND(100.0 * COUNT(*) FILTER (WHERE ea.experiment_group = 'free_delivery') / COUNT(*), 2) AS fd_share_pct
            FROM experiment_assignment ea
            JOIN customers c ON ea.customer_id = c.customer_id
            GROUP BY c.city
            ORDER BY c.city
        """, conn)

        # Also check day orders by experiment group (bonus / cannibalization check)
        day_exp = pd.read_sql("""
            SELECT
                ea.experiment_group,
                COUNT(d.order_id) AS day_orders,
                COUNT(DISTINCT ea.customer_id) AS assigned_users,
                ROUND(COUNT(d.order_id)::NUMERIC / COUNT(DISTINCT ea.customer_id), 4) AS day_orders_per_user
            FROM experiment_assignment ea
            LEFT JOIN orders_delivered d
                ON ea.customer_id = d.customer_id
               AND d.is_since_launch = TRUE
               AND d.is_night = FALSE
            GROUP BY ea.experiment_group
            ORDER BY ea.experiment_group DESC
        """, conn)

    print("=== UNIT ECONOMICS BY HOUR BAND ===")
    print(ue_band.to_string(index=False))
    print("\n=== NIGHT UNIT ECONOMICS BY CITY ===")
    print(ue_city.to_string(index=False))
    print("\n=== NIGHT BY HOUR ===")
    print(hourly_night.to_string(index=False))
    print("\n=== EXPERIMENT SRM ===")
    print(f"free_delivery={n_fd}, control={n_ct}, total={n_tot}, chi2={chi2_srm:.4f}, p={p_srm:.4f}")
    print("\n=== EXPERIMENT CITY BALANCE ===")
    print(rand_city.to_string(index=False))
    print("\n=== EXPERIMENT USER-LEVEL TESTS (fd - ctrl) ===")
    for label, s in [
        ("Night orders/assigned user", opu),
        ("Conversion rate (0->1+ night)", conv),
        ("Frequency (among converters)", freq),
        ("Variable margin/assigned user (Rs)", vmu),
    ]:
        ma, mb, diff, lift, lo, hi, z, p = s
        print(f"  {label}: fd={ma:.4f}, ctrl={mb:.4f}, diff={diff:+.4f} ({lift:+.2f}%), 95%CI=[{lo:+.4f}, {hi:+.4f}], z={z:+.2f}, p={p:.6g}")
    print("\n=== EXPERIMENT ORDER-LEVEL METRICS ===")
    print(exp_orders.to_string(index=False))
    print("\n=== EXPERIMENT WEEKLY NOVELTY CHECK ===")
    print(exp_weekly.to_string(index=False))
    print("\n=== DAY ORDERS BY EXPERIMENT GROUP (check) ===")
    print(day_exp.to_string(index=False))

    # Save summary stats CSV
    pd.DataFrame([
        {"metric": "srm_chi2", "fd": n_fd, "ctrl": n_ct, "diff": n_fd - n_ct, "lift_pct": None, "ci_lo": None, "ci_hi": None, "stat": chi2_srm, "p_value": p_srm},
        {"metric": "night_orders_per_user", "fd": opu[0], "ctrl": opu[1], "diff": opu[2], "lift_pct": opu[3], "ci_lo": opu[4], "ci_hi": opu[5], "stat": opu[6], "p_value": opu[7]},
        {"metric": "conversion_rate", "fd": conv[0], "ctrl": conv[1], "diff": conv[2], "lift_pct": conv[3], "ci_lo": conv[4], "ci_hi": conv[5], "stat": conv[6], "p_value": conv[7]},
        {"metric": "orders_per_converter", "fd": freq[0], "ctrl": freq[1], "diff": freq[2], "lift_pct": freq[3], "ci_lo": freq[4], "ci_hi": freq[5], "stat": freq[6], "p_value": freq[7]},
        {"metric": "var_margin_per_assigned_user", "fd": vmu[0], "ctrl": vmu[1], "diff": vmu[2], "lift_pct": vmu[3], "ci_lo": vmu[4], "ci_hi": vmu[5], "stat": vmu[6], "p_value": vmu[7]},
    ]).to_csv(RESULTS / "experiment_stats.csv", index=False)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
