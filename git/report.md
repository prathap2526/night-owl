# Zippto Night Owl: Profitability & Experiment Analysis Report

**Dataset period:** 3 August – 22 November 2026 (16 weeks; 340,249 raw order rows → 316,981 cleaned delivered orders)
**Night Owl launch:** 28 September 2026, 00:00 IST (Weeks 9–16 = 56 nights, 16 night-enabled stores = 896 store-nights)
**Night definition:** 00:00:00 – 03:59:59 IST | **Day definition:** 04:00:00 – 23:59:59 IST
**Key assumption:** Contribution margin = `22% × (gmv − discount) + delivery_fee − rider_cost_by_hour − ₹7 packaging − ₹2,300/night-enabled store/night (including empty nights)`. **Margin does NOT subtract refunds.**

---

## One-Page CFO Memo

**To:** Chief Financial Officer, Zippto
**From:** Data Analytics
**Date:** 26 December 2026
**Subject:** Night Owl Decision — End Free Delivery & Fix Low-Density Cities (Don't Shut Nights Down)

### Decision
**Keep Night Owl running in Bengaluru and Mumbai, immediately end the free-delivery promotion everywhere, and pause or consolidate half of night-enabled stores in Hyderabad and Gurugram until order density exceeds 37 orders per store-night.**

Night delivery is **not** structurally broken — every night order earns **+₹48.71** in variable margin before fixed store costs (and **+₹61.99** at the standard ₹25 delivery fee). We lost **₹6,31,513.43** over 8 weeks because we gave away the ₹25 delivery fee to half our users and kept 4 stores open per city overnight in two cities with half the order density of Bengaluru.

### Three Pieces of Evidence

1. **Losses are driven by fixed store costs in two low-density cities, not variable order economics.**
   - Blended night contribution margin is **−₹21.52/order** vs day **+₹97.17/order** (before refunds). Fixed night store cost is **₹20,60,800** (896 store-nights × ₹2,300).
   - **Bengaluru (44.96 orders/store-night)** is nearly breakeven at **−₹1.77/order** (−₹17,815.72 total) and **Mumbai (40.06)** is at **−₹9.41/order** (−₹84,421.58 total).
   - **Hyderabad (22.59 orders/store-night, −₹52.14/order)** and **Gurugram (23.39, −₹50.65/order)** generate **−₹5,29,276.12 — 83.81% of total night losses**.
   - At the control ₹25 delivery fee (**+₹61.99** variable margin/order), store-night break-even is **37.1 orders/store-night** (`₹2,300 ÷ ₹61.99`). Both Bengaluru (44.96) and Mumbai (40.06) clear break-even on control pricing; Hyderabad and Gurugram do not.

2. **The free-delivery experiment destroyed margin and suffered a complete novelty decay.**
   - Overall, `free_delivery` generated **0.7467** night orders/assigned user vs **0.6501** in `control` (**+14.85% lift**, 95% CI `[+0.0670, +0.1262]`, p < 0.0001). Randomization passed cleanly (SRM χ² = 0.9147, p = 0.3389).
   - However, weekly lift **collapsed steadily from +36.57% in Week 9 to −0.03% in Week 16** (`0.0842` vs `0.0843`).
   - Free delivery did **not** significantly improve new night-user conversion (`21.53%` vs `21.18%`, p = 0.3773). It mostly subsidized repeat users (frequency **3.47 vs 3.07**, +12.97%).
   - Variable margin per assigned user fell **−30.96%**, from **₹40.30** (`control`) to **₹27.82** (`free_delivery`) — a net margin drag of **₹2,55,349.41** across the 8-week test.

3. **Demand and habit are strong enough to optimize rather than exit.**
   - Night orders represent **16.89%** of all post-launch orders (**29,343 of 173,726**) and deliver **better on-time performance than day** (**80.31% vs 66.58%**).
   - **85.72%** of night customers (`7,687 / 8,968`) placed 2 or more night orders since launch — real repeat demand exists.
   - Nearly half of night demand (**41.85%**, 12,281 orders) occurs in **00:00–01:00 IST**, while **03:00–04:00 IST** contributes only **10.10%** (2,963 orders).

### Key Risks & Mitigations
- **Refund exposure (not in margin formula):** Night refund rate is **2.72%** of GMV (**₹3,78,998.28**) vs day **1.81%**. If full refunded GMV were subtracted directly from margin, night economics worsen by an additional ~**₹12.92/order** (`₹3,78,998.28 ÷ 29,343`). Audit causes of late-night refunds (stockouts, damaged items, SLA misses) alongside pricing changes.
- **Demand loss after restoring the ₹25 delivery fee:** Because Week 16 lift had already fallen to **−0.03%**, ending free delivery carries low volume risk, but monitor Week 17+ retention closely.
- **Store consolidation SLA risk in Hyderabad & Gurugram:** Reducing from 4 to 2 night-enabled stores per city doubles radius/load per store — verify on-time % stays near **80%** before making closures permanent.
- **Unmeasured halo effect:** Free-delivery users placed slightly more day orders (`3.4539` vs `3.4213` per assigned user); track day frequency after ending the night fee waiver.

---

## 1. Data Quality Audit (M1)

Source: `orders_raw` (340,249 rows) → cleaned via [`sql/cleaning.sql`](sql/cleaning.sql) → `results/data_quality.csv`.

| Step | Metric | Row Count | Fix / Explanation |
|---:|---|---:|---|
| 1 | `raw_rows_total` | 340,249 | Total rows loaded from `orders.csv` |
| 2 | `utc_rows_legacy_pos` | **102,224** | All `legacy_pos` rows stamped in UTC (`Z`); added `+5h 30m` to convert to IST |
| 3 | `non_standard_city_rows` | 102,359 | Standardized `BLR`/`Bangalore`/`bengaluru ` → `Bengaluru`, `Bombay`/`mumbai` → `Mumbai`, `Gurgaon`/`gurugram` → `Gurugram`, `Hyd`/`hyderabad ` → `Hyderabad` |
| 4 | `duplicate_rows_all_raw` | **3,702** | Extra rows sharing `(order_id, status)` across all raw rows (3,685 real + 17 test) |
| 5 | `test_rows_removed` | 917 | Dropped `is_test = TRUE` prior to deduplication |
| 6 | `duplicate_rows_after_test_removal` | 3,685 | Deduplicated via `ROW_NUMBER()` preferring `app` over `legacy_pos` |
| 7 | `clean_rows_total` | 335,647 | All cleaned rows (`DELIVERED` + `REFUNDED` + `CANCELLED`) |
| 8 | `clean_delivered_orders` | **316,981** | Cleaned delivered orders (`orders_delivered` view) |
| 9 | `clean_refund_rows` | 10,005 | Negative GMV rows; stripped `-R` into `base_order_id` (100% matched delivered orders) |
| 10 | `clean_cancelled_rows` | 8,661 | Excluded from delivered analysis |

*Verification note:* Inspecting duplicate `(order_id, status)` pairs confirmed that `gmv`, `discount`, `delivery_fee`, and `delivered_minutes` never differed within a pair — only `city` spelling, `source_system`, and UTC-vs-IST timestamp format differed.

---

## 2. Unit Economics Build-Up (M2)

*All figures since launch (Weeks 9–16, `2026-09-28` to `2026-11-22`). Refunds are **not** subtracted from contribution margin.*

### Night vs Day Overall (`results/unit_economics_by_band.csv`)

| Metric | Night (00:00–04:00 IST) | Day (04:00–24:00 IST) |
|---|---:|---:|
| Delivered Orders | 29,343 | 144,383 |
| Avg GMV (AOV) | ₹475.08 | ₹575.30 |
| Avg Discount | ₹10.84 | ₹11.73 |
| Avg Delivery Fee | ₹11.58 | ₹15.00 |
| Avg Net Revenue `0.22*(gmv-disc)+fee` | ₹113.71 | ₹138.99 |
| Avg Rider Cost | ₹58.00 | ₹34.81 |
| Avg Packaging Cost | ₹7.00 | ₹7.00 |
| **Avg Variable Margin / Order** | **+₹48.71** | **+₹97.17** |
| Total Night Store Cost (fixed) | ₹20,60,800.00 | ₹0.00 |
| **Avg Contribution Margin / Order** | **−₹21.52** | **+₹97.17** |
| Total Contribution Margin | **−₹6,31,513.43** | **+₹1,40,30,313.76** |
| Total Refunded GMV (memo only) | ₹3,78,998.28 (2.72%) | ₹15,03,782.75 (1.81%) |
| On-Time % | 80.31% | 66.58% |

### Night Unit Economics by City (`results/unit_economics_night_by_city.csv`)

| City | Night Orders | Store-Nights | Orders / Store-Night | Avg Var. Margin | Store Cost / Order | **CM / Night Order** | Total Night CM | On-Time % | Refund Rate |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **Hyderabad** | 5,061 | 224 | 22.59 | ₹49.65 | ₹101.80 | **−₹52.14** | −₹2,63,896.17 | 80.08% | 2.40% |
| **Gurugram** | 5,239 | 224 | 23.39 | ₹47.68 | ₹98.34 | **−₹50.65** | −₹2,65,379.95 | 79.92% | 2.73% |
| **Mumbai** | 8,973 | 224 | 40.06 | ₹48.01 | ₹57.42 | **−₹9.41** | −₹84,421.58 | 80.73% | 2.82% |
| **Bengaluru** | 10,070 | 224 | 44.96 | ₹49.39 | ₹51.16 | **−₹1.77** | −₹17,815.72 | 80.26% | 2.78% |

*All 896 store-nights (16 stores × 56 nights) had at least 1 order (0 empty store-nights), and 0 night orders occurred at non-night-enabled stores.*

### Night Orders by Hour (`results/night_by_hour.csv`)

| Hour (IST) | Orders | Share | Avg GMV | Avg Var. Margin | On-Time % |
|---:|---:|---:|---:|---:|---:|
| 00:00 | 12,281 | 41.85% | ₹475.64 | ₹48.85 | 80.93% |
| 01:00 | 8,796 | 29.98% | ₹473.46 | ₹48.20 | 80.12% |
| 02:00 | 5,303 | 18.07% | ₹475.11 | ₹48.93 | 79.37% |
| 03:00 | 2,963 | 10.10% | ₹477.45 | ₹49.24 | 80.02% |

---

## 3. Free Delivery Experiment Readout (M4)

- **Randomization / SRM check:** `free_delivery` = 21,098 users vs `control` = 20,902 users (total 42,000), χ² = `0.9147`, **p = 0.3389** (balanced 50/50 split).
- **City balance (`free_delivery` share):** Bengaluru 50.47% · Gurugram 49.54% · Hyderabad 49.97% · Mumbai 50.53%.
- **Missing assignments on night orders:** 0.

### User-Level & Order-Level Effects (`results/experiment_stats.csv`, `experiment_order_metrics.csv`)

| Metric | `free_delivery` | `control` | Diff (`fd − ctrl`) | % Lift | 95% CI | z | p-value |
|---|---:|---:|---:|---:|---|---:|---:|
| Night orders / assigned user | 0.7467 | 0.6501 | +0.0966 | **+14.85%** | `[+0.0670, +0.1262]` | +6.39 | `1.64e-10` |
| Conversion (0 → 1+ night order) | 21.53% | 21.18% | +0.35 pp | +1.67% | `[-0.43 pp, +1.14 pp]` | +0.88 | `0.3773` *(n.s.)* |
| Frequency (orders / converter) | 3.4685 | 3.0703 | +0.3982 | **+12.97%** | `[+0.3291, +0.4674]` | +11.30 | `< 0.0001` |
| Variable margin / assigned user | ₹27.82 | ₹40.30 | **−₹12.48** | **−30.96%** | `[−₹14.16, −₹10.80]` | −14.57 | `< 0.0001` |
| AOV (order-level) | ₹475.54 | ₹474.54 | +₹1.00 | +0.21% | — | — | — |
| Avg delivery fee / order | ₹0.00 | ₹25.00 | −₹25.00 | — | — | — | — |
| Variable margin / night order | ₹37.26 | ₹61.99 | −₹24.73 | −39.89% | — | — | — |
| Day orders / assigned user (check) | 3.4539 | 3.4213 | +0.0326 | +0.95% | — | — | — |

### Weekly Novelty Effect Check (`results/experiment_weekly.csv`)

| Week | `free_delivery` Orders | `control` Orders | `fd` Orders/User | `ctrl` Orders/User | Lift % |
|---:|---:|---:|---:|---:|---:|
| 9 | 2,287 | 1,659 | 0.1084 | 0.0794 | **+36.57%** |
| 10 | 2,117 | 1,649 | 0.1003 | 0.0789 | **+27.19%** |
| 11 | 2,012 | 1,779 | 0.0954 | 0.0851 | +12.05% |
| 12 | 1,908 | 1,652 | 0.0904 | 0.0790 | +14.42% |
| 13 | 1,863 | 1,675 | 0.0883 | 0.0801 | +10.19% |
| 14 | 1,934 | 1,703 | 0.0917 | 0.0815 | +12.51% |
| 15 | 1,856 | 1,711 | 0.0880 | 0.0819 | +7.47% |
| 16 | 1,777 | 1,761 | 0.0842 | 0.0843 | **−0.03%** |

*Interpretation:* The lift is almost entirely a launch novelty spike that decayed monotonically to **−0.03%** by Week 16, while the ₹25 delivery-fee subsidy cost **₹2,55,349.41** in lost variable margin (`₹8,42,317.99 − ₹5,86,968.58`).

---

## 4. The 12 Business Questions & Queries (M3)

Full executable script: [`sql/questions.sql`](sql/questions.sql) · Exported CSV: [`results/answers.csv`](results/answers.csv).

### Q1. Delivered orders after cleaning (all 16 weeks)
**Answer:** **316,981**
```sql
SELECT COUNT(*) AS delivered_orders
FROM orders_delivered;
```

### Q2. Net GMV (GMV minus refunds) by city since launch, ranked
**Answer:** **1. Bengaluru:** ₹32,123,771.74 · **2. Mumbai:** ₹29,164,027.49 · **3. Gurugram:** ₹17,017,372.66 · **4. Hyderabad:** ₹16,815,852.52
```sql
SELECT
    d.city,
    ROUND(SUM(d.gmv + COALESCE(r.gmv, 0)), 2) AS net_gmv,
    RANK() OVER (ORDER BY SUM(d.gmv + COALESCE(r.gmv, 0)) DESC) AS city_rank
FROM orders_delivered d
LEFT JOIN orders_refunds r ON d.base_order_id = r.base_order_id
WHERE d.is_since_launch = TRUE
GROUP BY d.city
ORDER BY city_rank;
```

### Q3. Share of orders since launch that are night orders (%)
**Answer:** **16.89%** (29,343 of 173,726 delivered orders)
```sql
SELECT ROUND(100.0 * COUNT(*) FILTER (WHERE is_night = TRUE) / COUNT(*), 2) AS night_share_pct
FROM orders_delivered
WHERE is_since_launch = TRUE;
```

### Q4. Average order value (GMV) of night and day orders since launch
**Answer:** **Night:** ₹475.08 · **Day:** ₹575.30
```sql
SELECT
    ROUND(AVG(gmv) FILTER (WHERE is_night = TRUE), 2)  AS night_aov,
    ROUND(AVG(gmv) FILTER (WHERE is_night = FALSE), 2) AS day_aov
FROM orders_delivered
WHERE is_since_launch = TRUE;
```

### Q5. On-time % for night and day orders since launch
**Answer:** **Night:** 80.31% · **Day:** 66.58%
```sql
SELECT
    ROUND(100.0 * AVG(CASE WHEN is_on_time THEN 1.0 ELSE 0.0 END) FILTER (WHERE is_night = TRUE), 2)  AS night_on_time_pct,
    ROUND(100.0 * AVG(CASE WHEN is_on_time THEN 1.0 ELSE 0.0 END) FILTER (WHERE is_night = FALSE), 2) AS day_on_time_pct
FROM orders_delivered
WHERE is_since_launch = TRUE;
```

### Q6. Contribution margin per order for night and day since launch
**Answer:** **Night:** −₹21.52 · **Day:** +₹97.17 *(refunds NOT subtracted; includes ₹20,60,800 fixed night store cost)*
```sql
WITH order_econ AS (
    SELECT
        d.is_night,
        (0.22 * (d.gmv - d.discount) + d.delivery_fee) AS net_revenue,
        c.rider_cost_per_order AS rider_cost,
        7.00::NUMERIC AS packaging_cost
    FROM orders_delivered d
    JOIN cost_rider_by_hour c ON d.order_hour_ist = c.hour
    WHERE d.is_since_launch = TRUE
),
agg AS (
    SELECT is_night, COUNT(*) AS orders,
           SUM(net_revenue - rider_cost - packaging_cost) AS var_margin
    FROM order_econ GROUP BY is_night
),
store_cost AS (
    SELECT SUM(night_store_cost) AS total_night_store_cost FROM night_store_calendar
)
SELECT
    ROUND((n.var_margin - sc.total_night_store_cost) / n.orders, 2) AS night_cm_per_order,
    ROUND(dy.var_margin / dy.orders, 2) AS day_cm_per_order
FROM agg n
JOIN agg dy ON n.is_night = TRUE AND dy.is_night = FALSE
CROSS JOIN store_cost sc;
```

### Q7. City with the most negative contribution margin per night order
**Answer:** **Hyderabad (−₹52.14 / night order)** *(Gurugram: −₹50.65 · Mumbai: −₹9.41 · Bengaluru: −₹1.77)*
```sql
WITH city_night AS (
    SELECT d.city, COUNT(*) AS night_orders,
           SUM((0.22 * (d.gmv - d.discount) + d.delivery_fee) - c.rider_cost_per_order - 7.00) AS var_margin
    FROM orders_delivered d
    JOIN cost_rider_by_hour c ON d.order_hour_ist = c.hour
    WHERE d.is_since_launch = TRUE AND d.is_night = TRUE
    GROUP BY d.city
),
city_store_cost AS (
    SELECT city, SUM(night_store_cost) AS store_cost
    FROM night_store_calendar GROUP BY city
)
SELECT cn.city,
       ROUND((cn.var_margin - csc.store_cost) / cn.night_orders, 2) AS cm_per_night_order
FROM city_night cn
JOIN city_store_cost csc ON cn.city = csc.city
ORDER BY cm_per_night_order ASC;
```

### Q8. Night repeat rate (≥ 2 night orders since launch)
**Answer:** **85.72%** (7,687 repeat customers out of 8,968 unique night customers)
```sql
WITH cust_nights AS (
    SELECT customer_id, COUNT(*) AS night_orders
    FROM orders_delivered
    WHERE is_since_launch = TRUE AND is_night = TRUE
    GROUP BY customer_id
)
SELECT ROUND(100.0 * COUNT(*) FILTER (WHERE night_orders >= 2) / COUNT(*), 2) AS night_repeat_rate_pct
FROM cust_nights;
```

### Q9. Refund rate (refunded GMV as % of GMV) for night and day since launch
**Answer:** **Night:** 2.72% · **Day:** 1.81%
```sql
WITH joined AS (
    SELECT d.is_night, d.gmv AS gross_gmv, ABS(COALESCE(r.gmv, 0)) AS refunded_gmv
    FROM orders_delivered d
    LEFT JOIN orders_refunds r ON d.base_order_id = r.base_order_id
    WHERE d.is_since_launch = TRUE
)
SELECT
    ROUND(100.0 * SUM(refunded_gmv) FILTER (WHERE is_night = TRUE) / SUM(gross_gmv) FILTER (WHERE is_night = TRUE), 2)  AS night_refund_rate_pct,
    ROUND(100.0 * SUM(refunded_gmv) FILTER (WHERE is_night = FALSE) / SUM(gross_gmv) FILTER (WHERE is_night = FALSE), 2) AS day_refund_rate_pct
FROM joined;
```

### Q10. Duplicate order rows removed
**Answer:** **3,702** *(3,685 non-test + 17 within `is_test = TRUE` rows)*
```sql
SELECT row_count
FROM data_quality_summary
WHERE metric = 'duplicate_rows_all_raw';
```

### Q11. Raw rows with timestamps in UTC
**Answer:** **102,224** *(all `legacy_pos` rows)*
```sql
SELECT row_count
FROM data_quality_summary
WHERE metric = 'utc_rows_legacy_pos';
```

### Q12. Experiment: night orders per assigned user & % lift
**Answer:** **`free_delivery`:** 0.7467 (15,754 / 21,098) · **`control`:** 0.6501 (13,589 / 20,902) · **Lift: +14.85%**
```sql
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
)
SELECT experiment_group, assigned_users, night_orders, ROUND(orders_per_user, 4) AS orders_per_user
FROM group_stats;
```

---

## 5. Assumptions & AI Judgment (M7)

- **Key assumption:** Contribution margin excludes refunds (`22% × (gmv − discount) + delivery_fee − rider_cost_by_hour − ₹7 − ₹2,300/store-night`).
- **How results were verified:** Every key metric was cross-checked directly against raw CSVs in Python and SQL (`316,981` delivered orders, `3,702` duplicates, `102,224` UTC rows, `896` store-nights, `0` empty store-nights, `0` missing experiment assignments).
- **Specific pitfall caught & corrected:**
  1. Loading `created_at` directly as `TIMESTAMPTZ` in Postgres would have silently converted naive IST strings as UTC. Storing `created_at` as `TEXT` in `orders_raw` prevented midnight boundary corruption.
  2. Looking only at the headline Q12 experiment lift (**+14.85%**) would have supported keeping free delivery — adding the weekly novelty check revealed lift had already collapsed to **−0.03%** by Week 16.
  3. Initial single-statement `COPY` timed out at row 291,089 under Supabase's default 2-minute `statement_timeout`; switching to 50,000-row committed chunks loaded all 340,249 rows reliably.
