-- ============================================================
-- analytics_queries.sql
-- Production-grade SQL analytics for smart meter MDMS database
-- Author: Ansh Singh
-- ============================================================


-- ────────────────────────────────────────────────────────────
-- 1. MONTHLY KPI DASHBOARD
--    Overall SLA metrics per month
-- ────────────────────────────────────────────────────────────
SELECT
    month_year,
    COUNT(DISTINCT consumer_id)                                    AS active_consumers,
    ROUND(AVG(data_availability_pct), 2)                           AS avg_data_availability_pct,
    ROUND(SUM(total_energy_kwh), 2)                                AS total_energy_kwh,
    ROUND(SUM(total_bill_inr), 2)                                  AS total_billing_inr,   -- energy + fixed charges
    ROUND(AVG(total_energy_kwh), 2)                                AS avg_consumption_per_consumer,
    SUM(comm_failure_days)                                         AS total_comm_failure_days,
    SUM(estimated_days)                                            AS total_estimated_days
FROM fact_monthly_kpi
GROUP BY month_year
ORDER BY month_year;

-- ────────────────────────────────────────────────────────────
-- 2. DATA AVAILABILITY BY ZONE AND FEEDER
--    Which part of the network loses the most readings
-- ────────────────────────────────────────────────────────────
SELECT
    b.zone,
    b.feeder_id,
    COUNT(*)                                                          AS readings,
    SUM(CASE WHEN b.communication_status = 'FAILED' THEN 1 ELSE 0 END) AS comm_failures,
    ROUND(100.0 * SUM(CASE WHEN b.communication_status = 'OK' THEN 1 ELSE 0 END)
          / COUNT(*), 2)                                              AS availability_pct
FROM fact_billing b
GROUP BY b.zone, b.feeder_id
ORDER BY availability_pct ASC, comm_failures DESC;


-- ────────────────────────────────────────────────────────────
-- 3. REVENUE AND CONSUMPTION BY CONSUMER TYPE
--    Each tariff category's share of energy and billing
-- ────────────────────────────────────────────────────────────
SELECT
    consumer_type,
    COUNT(DISTINCT consumer_id)                                       AS consumers,
    ROUND(SUM(energy_kwh), 2)                                         AS total_energy_kwh,
    ROUND(SUM(billing_amount), 2)                                     AS total_billing_inr,
    ROUND(100.0 * SUM(billing_amount)
          / (SELECT SUM(billing_amount) FROM fact_billing), 2)        AS billing_share_pct,
    ROUND(SUM(billing_amount) / SUM(energy_kwh), 2)                   AS avg_rate_inr_per_kwh
FROM fact_billing
GROUP BY consumer_type
ORDER BY total_billing_inr DESC;


-- ────────────────────────────────────────────────────────────
-- 4. TOP 10 CONSUMERS BY CONSUMPTION, WITH RANK IN THEIR TYPE
--    Window function: rank inside each consumer type
-- ────────────────────────────────────────────────────────────
WITH totals AS (
    SELECT consumer_id, consumer_type, zone,
           SUM(energy_kwh)     AS total_energy_kwh,
           SUM(billing_amount) AS total_billing_inr
    FROM fact_billing
    GROUP BY consumer_id, consumer_type, zone
)
SELECT
    consumer_id, consumer_type, zone,
    ROUND(total_energy_kwh, 2)                                        AS total_energy_kwh,
    ROUND(total_billing_inr, 2)                                       AS total_billing_inr,
    RANK() OVER (PARTITION BY consumer_type
                 ORDER BY total_energy_kwh DESC)                      AS rank_in_type
FROM totals
ORDER BY total_energy_kwh DESC
LIMIT 10;


-- ────────────────────────────────────────────────────────────
-- 5. MONTH-OVER-MONTH CONSUMPTION GROWTH BY CONSUMER TYPE
--    Window function LAG over a monthly aggregate
-- ────────────────────────────────────────────────────────────
WITH monthly AS (
    SELECT consumer_type, month_year, SUM(energy_kwh) AS energy_kwh
    FROM fact_billing
    GROUP BY consumer_type, month_year
)
SELECT
    consumer_type,
    month_year,
    ROUND(energy_kwh, 2)                                              AS energy_kwh,
    ROUND(100.0 * (energy_kwh - LAG(energy_kwh) OVER w)
          / LAG(energy_kwh) OVER w, 2)                                AS mom_growth_pct
FROM monthly
WINDOW w AS (PARTITION BY consumer_type ORDER BY month_year)
ORDER BY consumer_type, month_year;


-- ────────────────────────────────────────────────────────────
-- 6. DEMAND UTILISATION: CONSUMERS NEAR OR OVER CONTRACT
--    Peak daily max demand against contracted demand
-- ────────────────────────────────────────────────────────────
SELECT
    consumer_id,
    consumer_type,
    ROUND(MAX(contracted_demand_kva), 2)                              AS contracted_kva,
    ROUND(MAX(max_demand_kva), 2)                                     AS peak_demand_kva,
    ROUND(MAX(demand_utilisation_pct), 2)                             AS peak_utilisation_pct,
    SUM(CASE WHEN demand_utilisation_pct >= 90 THEN 1 ELSE 0 END)     AS days_at_90pct_or_more
FROM fact_billing
WHERE max_demand_kva IS NOT NULL
GROUP BY consumer_id, consumer_type
HAVING MAX(demand_utilisation_pct) >= 90
ORDER BY peak_utilisation_pct DESC
LIMIT 20;


-- ────────────────────────────────────────────────────────────
-- 7. CONSUMERS WITH REPEATED COMMUNICATION FAILURES
--    Candidates for a field visit (3 or more failed days)
-- ────────────────────────────────────────────────────────────
SELECT
    b.consumer_id,
    c.meter_serial_no,
    b.zone,
    b.feeder_id,
    SUM(CASE WHEN b.communication_status = 'FAILED' THEN 1 ELSE 0 END) AS failed_days,
    MAX(CASE WHEN b.communication_status = 'FAILED'
             THEN DATE(b.reading_date) END)                           AS last_failure
FROM fact_billing b
JOIN dim_consumers c ON c.consumer_id = b.consumer_id
GROUP BY b.consumer_id, c.meter_serial_no, b.zone, b.feeder_id
HAVING failed_days >= 3
ORDER BY failed_days DESC, last_failure DESC;


-- ────────────────────────────────────────────────────────────
-- 8. ANOMALY HOTSPOTS BY FEEDER AND MONTH
-- ────────────────────────────────────────────────────────────
SELECT
    feeder_id,
    month_year,
    COUNT(*)                                                          AS readings,
    SUM(is_anomaly)                                                   AS anomalies,
    ROUND(100.0 * SUM(is_anomaly) / COUNT(*), 2)                      AS anomaly_rate_pct
FROM fact_billing
GROUP BY feeder_id, month_year
HAVING SUM(is_anomaly) > 0
ORDER BY anomaly_rate_pct DESC
LIMIT 15;
