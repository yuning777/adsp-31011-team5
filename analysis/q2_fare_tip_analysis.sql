-- Q2.1: Hourly fare and tip analysis
-- Data source: Six-month Gold Table

SELECT
    pickup_hour,
    SUM(trips) AS total_trips,

    ROUND(
        SUM(avg_fare * trips) /
        NULLIF(SUM(trips) FILTER (
            WHERE avg_fare IS NOT NULL
        ), 0), 2
    ) AS weighted_avg_fare,

    ROUND(
        SUM(avg_tip * trips) /
        NULLIF(SUM(trips) FILTER (
            WHERE avg_tip IS NOT NULL
        ), 0), 2
    ) AS weighted_avg_tip,

    ROUND(
        SUM(avg_distance * trips) /
        NULLIF(SUM(trips) FILTER (
            WHERE avg_distance IS NOT NULL
        ), 0), 2
    ) AS weighted_avg_distance

FROM gold_zone_hourly_demand
GROUP BY pickup_hour
ORDER BY pickup_hour;

-- Q2.2: Fare and tip by trip distance
-- Data source: September 15, 2026

WITH distance_groups AS (
    SELECT
        trip_distance,
        fare_amount,
        tip_amount,
        CASE
            WHEN trip_distance <= 1 THEN 1
            WHEN trip_distance <= 3 THEN 2
            WHEN trip_distance <= 5 THEN 3
            WHEN trip_distance <= 10 THEN 4
            ELSE 5
        END AS distance_group
    FROM trip
    WHERE trip_distance > 0
        AND fare_amount >= 0
)
SELECT
    distance_group,
    CASE distance_group
        WHEN 1 THEN '0-1 mile'
        WHEN 2 THEN '1-3 miles'
        WHEN 3 THEN '3-5 miles'
        WHEN 4 THEN '5-10 miles'
        WHEN 5 THEN '10+ miles'
    END AS distance_range,

    COUNT(*) AS total_trips,
    ROUND(AVG(trip_distance), 2) AS avg_distance,
    ROUND(AVG(fare_amount), 2) AS avg_fare,
    ROUND(AVG(tip_amount), 2) AS avg_tip,

    ROUND(
        SUM(fare_amount) /
        NULLIF(SUM(trip_distance), 0), 2
    ) AS fare_per_mile

FROM distance_groups
GROUP BY distance_group
ORDER BY distance_group;

-- Q2.3: Tipping behavior by trip distance
-- Data source: September 15, 2026

WITH distance_groups AS (
    SELECT
        fare_amount,
        tip_amount,
        CASE
            WHEN trip_distance <= 1 THEN 1
            WHEN trip_distance <= 3 THEN 2
            WHEN trip_distance <= 5 THEN 3
            WHEN trip_distance <= 10 THEN 4
            ELSE 5
        END AS distance_group
    FROM trip
    WHERE trip_distance > 0
        AND fare_amount > 0
        AND tip_amount >= 0
)
SELECT
    distance_group,
    CASE distance_group
        WHEN 1 THEN '0-1 mile'
        WHEN 2 THEN '1-3 miles'
        WHEN 3 THEN '3-5 miles'
        WHEN 4 THEN '5-10 miles'
        WHEN 5 THEN '10+ miles'
    END AS distance_range,

    COUNT(*) AS total_trips,

    COUNT(*) FILTER (
        WHERE tip_amount > 0
    ) AS tipped_trips,

    ROUND(
        100.0 * COUNT(*) FILTER (
            WHERE tip_amount > 0
        ) / NULLIF(COUNT(*), 0), 2
    ) AS tipped_trip_pct,

    ROUND(
        AVG(100.0 * tip_amount / fare_amount), 2
    ) AS avg_tip_rate_pct,

    ROUND(
        AVG(tip_amount) FILTER (
            WHERE tip_amount > 0
        ), 2
    ) AS avg_positive_tip

FROM distance_groups
GROUP BY distance_group
ORDER BY distance_group;