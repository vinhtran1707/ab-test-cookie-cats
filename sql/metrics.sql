-- Experiment metrics by variant, computed in DuckDB straight from the CSV.
-- gate_30 is the control (the original design), gate_40 is the treatment.

-- 1. Assignment counts and primary metrics
CREATE OR REPLACE VIEW variant_summary AS
SELECT
    version,
    COUNT(*)                                   AS users,
    SUM(CASE WHEN retention_1 THEN 1 ELSE 0 END) AS retained_d1,
    SUM(CASE WHEN retention_7 THEN 1 ELSE 0 END) AS retained_d7,
    AVG(CASE WHEN retention_1 THEN 1.0 ELSE 0 END) AS d1_rate,
    AVG(CASE WHEN retention_7 THEN 1.0 ELSE 0 END) AS d7_rate,
    AVG(sum_gamerounds)                        AS avg_rounds,
    MEDIAN(sum_gamerounds)                     AS median_rounds,
    AVG(CASE WHEN sum_gamerounds = 0 THEN 1.0 ELSE 0 END) AS never_played_rate
FROM players
GROUP BY version
ORDER BY version;

-- 2. Data quality checks: duplicate users and extreme outliers
CREATE OR REPLACE VIEW quality_checks AS
SELECT
    COUNT(*)                                        AS rows_total,
    COUNT(DISTINCT userid)                          AS distinct_users,
    SUM(CASE WHEN sum_gamerounds IS NULL THEN 1 ELSE 0 END) AS null_rounds,
    MAX(sum_gamerounds)                             AS max_rounds,
    QUANTILE_CONT(sum_gamerounds, 0.999)            AS p999_rounds
FROM players;

-- 3. Segments by early engagement, used for the segment readout.
--    Players who never reached level 30 never saw either gate, so the change
--    could not affect them. That makes engagement a natural segment.
CREATE OR REPLACE VIEW segment_summary AS
SELECT
    CASE
        WHEN sum_gamerounds < 30  THEN '1: under 30 rounds'
        WHEN sum_gamerounds < 100 THEN '2: 30 to 99 rounds'
        ELSE                           '3: 100+ rounds'
    END                                            AS segment,
    version,
    COUNT(*)                                       AS users,
    SUM(CASE WHEN retention_7 THEN 1 ELSE 0 END)   AS retained_d7
FROM players
GROUP BY 1, 2
ORDER BY 1, 2;
