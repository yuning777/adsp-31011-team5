SELECT
    DATE_TRUNC('month', pickup_date)::date AS month,
    COUNT(*) AS aggregated_rows,
    COUNT(DISTINCT pickup_date) AS days_covered,
    COUNT(DISTINCT pickup_location_id) AS zones,
    COUNT(DISTINCT provider_id) AS providers,
    SUM(trips) AS total_trips
FROM gold_zone_hourly_demand
GROUP BY 1
ORDER BY 1;

SELECT
    COUNT(*) AS total_trips,
    MIN(pickup_at)::date AS earliest_date,
    MAX(pickup_at)::date AS latest_date
FROM trip;