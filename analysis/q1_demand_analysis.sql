-- Q1.1: Hourly demand pattern
SELECT
    pickup_hour,
    SUM(trips) AS total_trips,
    ROUND(
        SUM(trips)::numeric /
        COUNT(DISTINCT pickup_date), 2
    ) AS avg_daily_trips,
    ROUND(
        100.0 * SUM(trips) /
        NULLIF(SUM(SUM(trips)) OVER (), 0), 2
    ) AS demand_share_pct
FROM gold_zone_hourly_demand
GROUP BY pickup_hour
ORDER BY pickup_hour;

-- Q1.2: Top 10 high-demand taxi zones
SELECT
    z.location_id,
    z.borough,
    z.zone_name,
    SUM(g.trips) AS total_trips,
    DENSE_RANK() OVER (
        ORDER BY SUM(g.trips) DESC
    ) AS demand_rank
FROM gold_zone_hourly_demand AS g
JOIN taxi_zone AS z
    ON g.pickup_location_id = z.location_id
WHERE z.location_id NOT IN (264, 265)
GROUP BY
    z.location_id,
    z.borough,
    z.zone_name
ORDER BY total_trips DESC, z.location_id
LIMIT 10;

-- Q1.3: Top 5 demand zones for each hour
WITH zone_hourly AS (
    SELECT
        g.pickup_hour,
        z.location_id,
        z.borough,
        z.zone_name,
        SUM(g.trips) AS total_trips
    FROM gold_zone_hourly_demand AS g
    JOIN taxi_zone AS z
        ON g.pickup_location_id = z.location_id
    WHERE z.location_id NOT IN (264, 265)
    GROUP BY
        g.pickup_hour,
        z.location_id,
        z.borough,
        z.zone_name
),
ranked_zones AS (
    SELECT
        *,
        ROW_NUMBER() OVER (
            PARTITION BY pickup_hour
            ORDER BY total_trips DESC, location_id
        ) AS hourly_rank
    FROM zone_hourly
)
SELECT *
FROM ranked_zones
WHERE hourly_rank <= 5
ORDER BY pickup_hour, hourly_rank;

-- Q1.4: Weekday vs. weekend demand
WITH daily_hourly AS (
    SELECT
        pickup_date,
        pickup_hour,
        SUM(trips) AS hourly_trips
    FROM gold_zone_hourly_demand
    GROUP BY pickup_date, pickup_hour
)
SELECT
    CASE
        WHEN EXTRACT(ISODOW FROM pickup_date) IN (6, 7)
            THEN 'Weekend'
        ELSE 'Weekday'
    END AS day_type,
    pickup_hour,
    ROUND(AVG(hourly_trips), 2) AS avg_trips
FROM daily_hourly
GROUP BY 1, 2
ORDER BY 1, 2;