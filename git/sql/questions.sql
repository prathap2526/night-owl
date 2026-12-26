-- =============================================================================
-- Zippto Night Owl: The 12 Business Questions (PostgreSQL / Supabase)
-- =============================================================================
-- Definitions:
--   * Night         = orders placed 00:00:00 to 03:59:59 IST (is_night = TRUE)
--   * Day           = all other hours 04:00:00 to 23:59:59 IST
--   * Since launch  = created_at_ist >= '2026-09-28 00:00:00' (Weeks 9-16)
--   * Launch nights = 56 nights (2026-09-28 through 2026-11-22)
--   * Revenue       = 22% * (gmv - discount) + delivery_fee
--   * Costs         = rider_cost_by_hour + Rs. 7 packaging/order
--                     + Rs. 2,300/night-enabled store/night (incl. empty nights)
--   * Assumption    = Contribution margin does NOT subtract refunds.
-- =============================================================================

-- Sanity helper view: night-enabled store-nights since launch (16 * 56 = 896)
DROP VIEW IF EXISTS night_store_calendar;
CREATE VIEW night_store_calendar AS
SELECT
    d::DATE AS night_date,
    s.store_id,
    s.city,
    2300.00::NUMERIC(12, 2) AS night_store_cost
FROM generate_series(DATE '2026-09-28', DATE '2026-11-22', INTERVAL '1 day') AS d
CROSS JOIN stores s
WHERE s.night_enabled = TRUE;

-- Store all 12 answers in a single table for easy export & Power BI / reporting
DROP TABLE IF EXISTS question_answers;

CREATE TABLE question_answers (
    question_no INTEGER PRIMARY KEY,
    question    TEXT NOT NULL,
    answer      TEXT NOT NULL,
    notes       TEXT
);

-- -----------------------------------------------------------------------------
-- Q1: How many delivered orders are there after cleaning (all 16 weeks)?
-- -----------------------------------------------------------------------------
INSERT INTO question_answers (question_no, question, answer, notes)
SELECT
    1,
    'Delivered orders after cleaning (all 16 weeks)',
    COUNT(*)::TEXT,
    'Excludes test orders, duplicates on (order_id, status), CANCELLED, and REFUNDED rows.'
FROM orders_delivered;

-- -----------------------------------------------------------------------------
-- Q2: Net GMV (GMV minus refunds) by city since launch, ranked.
-- (Refund rows have negative gmv and link to delivered orders via base_order_id.)
-- -----------------------------------------------------------------------------
INSERT INTO question_answers (question_no, question, answer, notes)
WITH city_net AS (
    SELECT
        d.city,
        ROUND(SUM(d.gmv + COALESCE(r.gmv, 0)), 2) AS net_gmv,
        RANK() OVER (ORDER BY SUM(d.gmv + COALESCE(r.gmv, 0)) DESC) AS city_rank
    FROM orders_delivered d
    LEFT JOIN orders_refunds r
        ON d.base_order_id = r.base_order_id
    WHERE d.is_since_launch = TRUE
    GROUP BY d.city
)
SELECT
    2,
    'Net GMV by city since launch (ranked)',
    STRING_AGG(city_rank || '. ' || city || ': Rs. ' || TO_CHAR(net_gmv, 'FM999,999,999,990.00'), ' | ' ORDER BY city_rank),
    'Delivered GMV plus negative refund GMV (since 2026-09-28 00:00 IST).'
FROM city_net;

-- -----------------------------------------------------------------------------
-- Q3: Share of orders since launch that are night orders (%).
-- -----------------------------------------------------------------------------
INSERT INTO question_answers (question_no, question, answer, notes)
SELECT
    3,
    'Share of orders since launch that are night orders (%)',
    ROUND(100.0 * COUNT(*) FILTER (WHERE is_night = TRUE) / COUNT(*), 2)::TEXT || '%',
    COUNT(*) FILTER (WHERE is_night = TRUE)::TEXT || ' night orders out of ' || COUNT(*)::TEXT || ' delivered orders since launch.'
FROM orders_delivered
WHERE is_since_launch = TRUE;

-- -----------------------------------------------------------------------------
-- Q4: Average order value (GMV) of night and day orders since launch.
-- -----------------------------------------------------------------------------
INSERT INTO question_answers (question_no, question, answer, notes)
SELECT
    4,
    'Average order value (GMV) for night and day orders since launch',
    'Night: Rs. ' || ROUND(AVG(gmv) FILTER (WHERE is_night = TRUE), 2)::TEXT
        || ' | Day: Rs. ' || ROUND(AVG(gmv) FILTER (WHERE is_night = FALSE), 2)::TEXT,
    'Mean gross GMV per delivered order (before refunds and discounts).'
FROM orders_delivered
WHERE is_since_launch = TRUE;

-- -----------------------------------------------------------------------------
-- Q5: On-time % (delivered_minutes <= promised_minutes) for night and day since launch.
-- -----------------------------------------------------------------------------
INSERT INTO question_answers (question_no, question, answer, notes)
SELECT
    5,
    'On-time % for night and day orders since launch',
    'Night: ' || ROUND(100.0 * AVG(CASE WHEN is_on_time THEN 1.0 ELSE 0.0 END) FILTER (WHERE is_night = TRUE), 2)::TEXT || '%'
        || ' | Day: ' || ROUND(100.0 * AVG(CASE WHEN is_on_time THEN 1.0 ELSE 0.0 END) FILTER (WHERE is_night = FALSE), 2)::TEXT || '%',
    'Delivered within promised_minutes (delivered_minutes <= promised_minutes).'
FROM orders_delivered
WHERE is_since_launch = TRUE;

-- -----------------------------------------------------------------------------
-- Q6: Contribution margin per order for night and day since launch.
-- Assumption: margin does NOT subtract refunds.
-- Night store cost includes all 16 night-enabled stores x 56 nights (incl. empty nights).
-- -----------------------------------------------------------------------------
INSERT INTO question_answers (question_no, question, answer, notes)
WITH order_econ AS (
    SELECT
        d.is_night,
        (0.22 * (d.gmv - d.discount) + d.delivery_fee) AS net_revenue,
        c.rider_cost_per_order AS rider_cost,
        7.00::NUMERIC AS packaging_cost
    FROM orders_delivered d
    JOIN cost_rider_by_hour c
        ON d.order_hour_ist = c.hour
    WHERE d.is_since_launch = TRUE
),
agg AS (
    SELECT
        is_night,
        COUNT(*) AS orders,
        SUM(net_revenue - rider_cost - packaging_cost) AS var_margin
    FROM order_econ
    GROUP BY is_night
),
store_cost AS (
    SELECT SUM(night_store_cost) AS total_night_store_cost,
           COUNT(*) AS store_nights
    FROM night_store_calendar
)
SELECT
    6,
    'Contribution margin per order (night vs day, since launch)',
    'Night: Rs. ' || ROUND((n.var_margin - sc.total_night_store_cost) / n.orders, 2)::TEXT
        || ' | Day: Rs. ' || ROUND(dy.var_margin / dy.orders, 2)::TEXT,
    'Includes Rs. ' || TO_CHAR(sc.total_night_store_cost, 'FM999,999,990')
        || ' night store cost (' || sc.store_nights || ' store-nights x Rs. 2,300). Assumption: refunds NOT subtracted.'
FROM agg n
JOIN agg dy ON n.is_night = TRUE AND dy.is_night = FALSE
CROSS JOIN store_cost sc;

-- -----------------------------------------------------------------------------
-- Q7: Which city has the most negative contribution margin per night order?
-- -----------------------------------------------------------------------------
INSERT INTO question_answers (question_no, question, answer, notes)
WITH city_night AS (
    SELECT
        d.city,
        COUNT(*) AS night_orders,
        SUM((0.22 * (d.gmv - d.discount) + d.delivery_fee) - c.rider_cost_per_order - 7.00) AS var_margin
    FROM orders_delivered d
    JOIN cost_rider_by_hour c
        ON d.order_hour_ist = c.hour
    WHERE d.is_since_launch = TRUE
      AND d.is_night = TRUE
    GROUP BY d.city
),
city_store_cost AS (
    SELECT city, SUM(night_store_cost) AS store_cost, COUNT(*) AS store_nights
    FROM night_store_calendar
    GROUP BY city
),
city_cm AS (
    SELECT
        cn.city,
        cn.night_orders,
        ROUND((cn.var_margin - csc.store_cost) / cn.night_orders, 2) AS cm_per_night_order
    FROM city_night cn
    JOIN city_store_cost csc ON cn.city = csc.city
    ORDER BY cm_per_night_order ASC
)
SELECT
    7,
    'City with the most negative contribution margin per night order',
    (SELECT city || ' (Rs. ' || cm_per_night_order::TEXT || ' / night order)' FROM city_cm LIMIT 1),
    (SELECT STRING_AGG(city || ': Rs. ' || cm_per_night_order::TEXT, ' | ' ORDER BY cm_per_night_order ASC) FROM city_cm);

-- -----------------------------------------------------------------------------
-- Q8: Night repeat rate (% of night customers since launch with >= 2 night orders).
-- -----------------------------------------------------------------------------
INSERT INTO question_answers (question_no, question, answer, notes)
WITH cust_nights AS (
    SELECT customer_id, COUNT(*) AS night_orders
    FROM orders_delivered
    WHERE is_since_launch = TRUE
      AND is_night = TRUE
    GROUP BY customer_id
)
SELECT
    8,
    'Night repeat rate (>= 2 night orders since launch)',
    ROUND(100.0 * COUNT(*) FILTER (WHERE night_orders >= 2) / COUNT(*), 2)::TEXT || '%',
    COUNT(*) FILTER (WHERE night_orders >= 2)::TEXT || ' repeat customers out of ' || COUNT(*)::TEXT || ' unique night customers.'
FROM cust_nights;

-- -----------------------------------------------------------------------------
-- Q9: Refund rate (refunded GMV as % of GMV) for night and day since launch.
-- -----------------------------------------------------------------------------
INSERT INTO question_answers (question_no, question, answer, notes)
WITH joined AS (
    SELECT
        d.is_night,
        d.gmv AS gross_gmv,
        ABS(COALESCE(r.gmv, 0)) AS refunded_gmv
    FROM orders_delivered d
    LEFT JOIN orders_refunds r
        ON d.base_order_id = r.base_order_id
    WHERE d.is_since_launch = TRUE
)
SELECT
    9,
    'Refund rate (refunded GMV % of GMV) for night and day since launch',
    'Night: ' || ROUND(100.0 * SUM(refunded_gmv) FILTER (WHERE is_night = TRUE) / SUM(gross_gmv) FILTER (WHERE is_night = TRUE), 2)::TEXT || '%'
        || ' | Day: ' || ROUND(100.0 * SUM(refunded_gmv) FILTER (WHERE is_night = FALSE) / SUM(gross_gmv) FILTER (WHERE is_night = FALSE), 2)::TEXT || '%',
    'Refund rows matched by base_order_id (order_id without -R).'
FROM joined;

-- -----------------------------------------------------------------------------
-- Q10: How many duplicate order rows did you remove?
-- (Total duplicates on (order_id, status) across raw orders_raw.)
-- -----------------------------------------------------------------------------
INSERT INTO question_answers (question_no, question, answer, notes)
SELECT
    10,
    'Duplicate order rows removed',
    row_count::TEXT,
    '3,685 non-test duplicates + 17 duplicates within is_test = TRUE rows = 3,702 raw duplicates on (order_id, status).'
FROM data_quality_summary
WHERE metric = 'duplicate_rows_all_raw';

-- -----------------------------------------------------------------------------
-- Q11: How many raw rows have timestamps in UTC?
-- -----------------------------------------------------------------------------
INSERT INTO question_answers (question_no, question, answer, notes)
SELECT
    11,
    'Raw rows with timestamps in UTC',
    row_count::TEXT,
    'All legacy_pos rows end in Z (UTC) and were shifted +5h 30m to IST.'
FROM data_quality_summary
WHERE metric = 'utc_rows_legacy_pos';

-- -----------------------------------------------------------------------------
-- Q12: Experiment - night orders per assigned user (free_delivery vs control) & % lift.
-- -----------------------------------------------------------------------------
INSERT INTO question_answers (question_no, question, answer, notes)
WITH group_stats AS (
    SELECT
        ea.experiment_group,
        COUNT(DISTINCT ea.customer_id) AS assigned_users,
        COUNT(d.order_id) AS night_orders,
        COUNT(d.order_id)::NUMERIC / COUNT(DISTINCT ea.customer_id) AS orders_per_user
    FROM experiment_assignment ea
    LEFT JOIN orders_delivered d
        ON ea.customer_id = d.customer_id
       AND d.is_since_launch = TRUE
       AND d.is_night = TRUE
    GROUP BY ea.experiment_group
),
pivoted AS (
    SELECT
        MAX(orders_per_user) FILTER (WHERE experiment_group = 'free_delivery') AS fd_opu,
        MAX(orders_per_user) FILTER (WHERE experiment_group = 'control') AS ctrl_opu,
        MAX(assigned_users) FILTER (WHERE experiment_group = 'free_delivery') AS fd_users,
        MAX(assigned_users) FILTER (WHERE experiment_group = 'control') AS ctrl_users,
        MAX(night_orders) FILTER (WHERE experiment_group = 'free_delivery') AS fd_orders,
        MAX(night_orders) FILTER (WHERE experiment_group = 'control') AS ctrl_orders
    FROM group_stats
)
SELECT
    12,
    'Experiment: night orders per assigned user & % lift',
    'free_delivery: ' || ROUND(fd_opu, 4)::TEXT
        || ' | control: ' || ROUND(ctrl_opu, 4)::TEXT
        || ' | lift: ' || ROUND(100.0 * (fd_opu - ctrl_opu) / ctrl_opu, 2)::TEXT || '%',
    'free_delivery: ' || fd_orders || ' orders / ' || fd_users || ' users; control: '
        || ctrl_orders || ' orders / ' || ctrl_users || ' users.'
FROM pivoted;

-- Return the complete 12-row answer table
SELECT question_no, question, answer, notes
FROM question_answers
ORDER BY question_no;
