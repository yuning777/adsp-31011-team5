-- Q3.1: Provider market share
-- Data source: Six-month Gold Table

SELECT
    p.provider_id,
    p.provider_name,
    SUM(g.trips) AS total_trips,

    ROUND(
        100.0 * SUM(g.trips) /
        NULLIF(SUM(SUM(g.trips)) OVER (), 0),
        2
    ) AS market_share_pct,

    ROUND(
        SUM(g.trips)::numeric / 183,
        2
    ) AS avg_daily_trips,

    DENSE_RANK() OVER (
        ORDER BY SUM(g.trips) DESC
    ) AS market_rank

FROM gold_zone_hourly_demand AS g
JOIN service_provider AS p
    ON g.provider_id = p.provider_id

GROUP BY
    p.provider_id,
    p.provider_name

ORDER BY total_trips DESC;

-- Q3.2: Provider fare and tip performance
-- Data source: Six-month Gold Table

SELECT
    p.provider_id,
    p.provider_name,
    SUM(g.trips) AS total_trips,

    ROUND(
        SUM(g.avg_fare * g.trips) /
        NULLIF(SUM(g.trips) FILTER (
            WHERE g.avg_fare IS NOT NULL
        ), 0), 2
    ) AS weighted_avg_fare,

    ROUND(
        SUM(g.avg_tip * g.trips) /
        NULLIF(SUM(g.trips) FILTER (
            WHERE g.avg_tip IS NOT NULL
        ), 0), 2
    ) AS weighted_avg_tip,

    ROUND(
        SUM(g.avg_distance * g.trips) /
        NULLIF(SUM(g.trips) FILTER (
            WHERE g.avg_distance IS NOT NULL
        ), 0), 2
    ) AS weighted_avg_distance,

    ROUND(
        SUM(g.avg_fare * g.trips) FILTER (
            WHERE g.avg_distance > 0
                AND g.avg_fare IS NOT NULL
        ) /
        NULLIF(
            SUM(g.avg_distance * g.trips) FILTER (
                WHERE g.avg_distance > 0
                    AND g.avg_fare IS NOT NULL
            ), 0
        ), 2
    ) AS fare_per_mile,

    ROUND(
        100.0 * SUM(g.avg_tip * g.trips) FILTER (
            WHERE g.avg_fare IS NOT NULL
                AND g.avg_tip IS NOT NULL
        ) /
        NULLIF(
            SUM(g.avg_fare * g.trips) FILTER (
                WHERE g.avg_fare IS NOT NULL
                    AND g.avg_tip IS NOT NULL
            ), 0
        ), 2
    ) AS overall_tip_rate_pct

FROM gold_zone_hourly_demand AS g
JOIN service_provider AS p
    ON g.provider_id = p.provider_id

GROUP BY
    p.provider_id,
    p.provider_name

ORDER BY total_trips DESC;

-- Q3.3: Hourly demand comparison by provider
-- Data source: Six-month Gold Table

WITH hourly_provider AS (
    SELECT
        g.pickup_hour,
        p.provider_id,
        p.provider_name,
        SUM(g.trips) AS total_trips

    FROM gold_zone_hourly_demand AS g
    JOIN service_provider AS p
        ON g.provider_id = p.provider_id

    GROUP BY
        g.pickup_hour,
        p.provider_id,
        p.provider_name
)

SELECT
    pickup_hour,
    provider_id,
    provider_name,
    total_trips,

    ROUND(
        total_trips::numeric / 183,
        2
    ) AS avg_daily_trips,

    ROUND(
        100.0 * total_trips /
        NULLIF(
            SUM(total_trips) OVER (
                PARTITION BY pickup_hour
            ), 0
        ), 2
    ) AS hourly_market_share_pct,

    ROUND(
        100.0 * total_trips /
        NULLIF(
            SUM(total_trips) OVER (
                PARTITION BY provider_id
            ), 0
        ), 2
    ) AS provider_demand_share_pct,

    DENSE_RANK() OVER (
        PARTITION BY pickup_hour
        ORDER BY total_trips DESC
    ) AS hourly_market_rank

FROM hourly_provider

ORDER BY
    pickup_hour,
    total_trips DESC;