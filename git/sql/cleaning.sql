-- =============================================================================
-- Zippto Night Owl: Data Cleaning Pipeline (PostgreSQL / Supabase)
-- =============================================================================
-- Source table : orders_raw (340,249 raw rows across 16 weeks)
-- Output tables: orders_clean (335,647 cleaned rows: DELIVERED, REFUNDED, CANCELLED)
--                data_quality_summary (before/after audit log)
-- Output views : orders_delivered (316,981 rows)
--                orders_refunds   (10,005 rows, linked via base_order_id)
--
-- Cleaning rules applied:
--   1. Parse timestamps into IST: legacy_pos rows are UTC (+5h 30m); app rows
--      are already IST.
--   2. Standardize city names (trim spaces, unify casing & aliases like
--      BLR/Bangalore -> Bengaluru, Bombay -> Mumbai, Gurgaon -> Gurugram,
--      Hyd -> Hyderabad).
--   3. Remove test orders (is_test = TRUE).
--   4. Deduplicate to one row per (order_id, status), preferring the primary
--      'app' source record when both app and legacy_pos exist.
--   5. Link refund rows (status = 'REFUNDED', negative amounts, '-R' suffix)
--      back to their original order via base_order_id = order_id without '-R'.
--   6. Add business flags: Night (00:00-03:59 IST), Since Launch (>= 2026-09-28
--      00:00 IST), Week number (1-16 starting 2026-08-03), and On-Time flag.
-- =============================================================================

DROP VIEW IF EXISTS orders_delivered;
DROP VIEW IF EXISTS orders_refunds;
DROP TABLE IF EXISTS orders_clean;
DROP TABLE IF EXISTS data_quality_summary;

-- -----------------------------------------------------------------------------
-- Step 1: Audit raw data quality issues before transforming
-- -----------------------------------------------------------------------------
CREATE TABLE data_quality_summary AS
WITH raw_flags AS (
    SELECT
        order_id,
        status,
        city,
        source_system,
        is_test,
        ROW_NUMBER() OVER (
            PARTITION BY order_id, status
            ORDER BY CASE WHEN source_system = 'app' THEN 0 ELSE 1 END, created_at
        ) AS rn_all
    FROM orders_raw
),
no_test_flags AS (
    SELECT
        order_id,
        status,
        ROW_NUMBER() OVER (
            PARTITION BY order_id, status
            ORDER BY CASE WHEN source_system = 'app' THEN 0 ELSE 1 END, created_at
        ) AS rn_no_test
    FROM orders_raw
    WHERE is_test = FALSE
)
SELECT 1 AS step_order, 'raw_rows_total' AS metric, COUNT(*)::BIGINT AS row_count,
       'Total rows loaded from orders.csv' AS notes
FROM orders_raw
UNION ALL
SELECT 2, 'utc_rows_legacy_pos', COUNT(*)::BIGINT,
       'Raw rows from legacy_pos stamped in UTC (converted +5h 30m to IST)'
FROM orders_raw WHERE source_system = 'legacy_pos'
UNION ALL
SELECT 3, 'non_standard_city_rows', COUNT(*)::BIGINT,
       'Raw rows whose city did not match Bengaluru/Mumbai/Gurugram/Hyderabad exactly'
FROM orders_raw WHERE city NOT IN ('Bengaluru', 'Mumbai', 'Gurugram', 'Hyderabad')
UNION ALL
SELECT 4, 'duplicate_rows_all_raw', COUNT(*)::BIGINT,
       'Extra rows sharing (order_id, status) across all raw rows (matches Q10)'
FROM raw_flags WHERE rn_all > 1
UNION ALL
SELECT 5, 'test_rows_removed', COUNT(*)::BIGINT,
       'Rows flagged is_test = TRUE (includes 17 duplicates on test orders)'
FROM orders_raw WHERE is_test = TRUE
UNION ALL
SELECT 6, 'duplicate_rows_after_test_removal', COUNT(*)::BIGINT,
       'Extra non-test rows sharing (order_id, status) removed during dedup'
FROM no_test_flags WHERE rn_no_test > 1;

-- -----------------------------------------------------------------------------
-- Step 2: Build orders_clean
-- -----------------------------------------------------------------------------
CREATE TABLE orders_clean AS
WITH parsed AS (
    SELECT
        order_id,
        -- Remove trailing '-R' from refund order_ids so refunds join cleanly to orders
        REGEXP_REPLACE(order_id, '-R$', '') AS base_order_id,
        customer_id,
        store_id,
        rider_id,
        -- Standardize city spellings, casing, and trailing whitespace
        CASE LOWER(TRIM(city))
            WHEN 'bengaluru' THEN 'Bengaluru'
            WHEN 'bangalore' THEN 'Bengaluru'
            WHEN 'blr'       THEN 'Bengaluru'
            WHEN 'mumbai'    THEN 'Mumbai'
            WHEN 'bombay'    THEN 'Mumbai'
            WHEN 'gurugram'  THEN 'Gurugram'
            WHEN 'gurgaon'   THEN 'Gurugram'
            WHEN 'hyderabad' THEN 'Hyderabad'
            WHEN 'hyd'       THEN 'Hyderabad'
            ELSE INITCAP(TRIM(city))
        END AS city,
        city AS city_raw,
        created_at AS created_at_raw,
        -- legacy_pos timestamps are UTC (ISO with 'Z'): parse as naive timestamp and add 5h 30m.
        -- app timestamps are already naive IST.
        CASE
            WHEN source_system = 'legacy_pos' THEN
                REPLACE(REPLACE(created_at, 'T', ' '), 'Z', '')::TIMESTAMP
                + INTERVAL '5 hours 30 minutes'
            ELSE
                created_at::TIMESTAMP
        END AS created_at_ist,
        source_system,
        UPPER(TRIM(status)) AS status,
        gmv,
        discount,
        delivery_fee,
        NULLIF(TRIM(promo_code), '') AS promo_code,
        promised_minutes,
        delivered_minutes,
        is_test
    FROM orders_raw
    -- Remove test orders before deduplication
    WHERE is_test = FALSE
),
deduped AS (
    SELECT
        *,
        -- Keep one row per (order_id, status); prefer 'app' over 'legacy_pos'
        -- (duplicate pairs only ever differ in city spelling, source_system, and UTC vs IST string)
        ROW_NUMBER() OVER (
            PARTITION BY order_id, status
            ORDER BY CASE WHEN source_system = 'app' THEN 0 ELSE 1 END,
                     created_at_ist
        ) AS rn
    FROM parsed
)
SELECT
    order_id,
    base_order_id,
    customer_id,
    store_id,
    rider_id,
    city,
    city_raw,
    created_at_raw,
    created_at_ist,
    created_at_ist::DATE AS order_date_ist,
    EXTRACT(HOUR FROM created_at_ist)::INTEGER AS order_hour_ist,
    -- Night = 00:00:00 to 03:59:59 IST; everything else is Day
    (EXTRACT(HOUR FROM created_at_ist) BETWEEN 0 AND 3) AS is_night,
    CASE
        WHEN EXTRACT(HOUR FROM created_at_ist) BETWEEN 0 AND 3 THEN 'Night (00-04)'
        ELSE 'Day (04-24)'
    END AS hour_band,
    -- Launch = 28 September 2026 00:00:00 IST (Week 9)
    (created_at_ist >= TIMESTAMP '2026-09-28 00:00:00') AS is_since_launch,
    -- Week 1 starts Monday 2026-08-03
    (FLOOR((created_at_ist::DATE - DATE '2026-08-03') / 7.0)::INTEGER + 1) AS week_num,
    source_system,
    status,
    gmv,
    discount,
    delivery_fee,
    promo_code,
    promised_minutes,
    delivered_minutes,
    CASE
        WHEN status = 'DELIVERED' AND delivered_minutes IS NOT NULL
            THEN (delivered_minutes <= promised_minutes)
        ELSE NULL
    END AS is_on_time
FROM deduped
WHERE rn = 1;

-- Add helpful indexes for analysis queries and Power BI
CREATE INDEX idx_orders_clean_base_order_id ON orders_clean (base_order_id);
CREATE INDEX idx_orders_clean_status_launch ON orders_clean (status, is_since_launch, is_night);
CREATE INDEX idx_orders_clean_city ON orders_clean (city);
CREATE INDEX idx_orders_clean_store_date ON orders_clean (store_id, order_date_ist);
CREATE INDEX idx_orders_clean_customer ON orders_clean (customer_id);

-- -----------------------------------------------------------------------------
-- Step 3: Convenience views for delivered orders and refunds
-- -----------------------------------------------------------------------------
CREATE VIEW orders_delivered AS
SELECT *
FROM orders_clean
WHERE status = 'DELIVERED';

CREATE VIEW orders_refunds AS
SELECT *
FROM orders_clean
WHERE status = 'REFUNDED';

-- -----------------------------------------------------------------------------
-- Step 4: Append after-cleaning counts to data_quality_summary
-- -----------------------------------------------------------------------------
INSERT INTO data_quality_summary (step_order, metric, row_count, notes)
SELECT 7, 'clean_rows_total', COUNT(*)::BIGINT, 'All cleaned rows (DELIVERED + REFUNDED + CANCELLED)'
FROM orders_clean
UNION ALL
SELECT 8, 'clean_delivered_orders', COUNT(*)::BIGINT, 'Expected 316,981 delivered orders'
FROM orders_delivered
UNION ALL
SELECT 9, 'clean_refund_rows', COUNT(*)::BIGINT, 'Negative refund rows linked by base_order_id'
FROM orders_refunds
UNION ALL
SELECT 10, 'clean_cancelled_rows', COUNT(*)::BIGINT, 'Cancelled orders excluded from delivered analysis'
FROM orders_clean WHERE status = 'CANCELLED';
