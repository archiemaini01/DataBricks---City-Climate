-- Star schema. Portable between Spark SQL and DuckDB.
-- Statements are separated by semicolons; do not use semicolons elsewhere.

CREATE OR REPLACE TABLE weather_gold.dim_date AS
SELECT * FROM weather_silver.dim_date_seed;

CREATE OR REPLACE TABLE weather_gold.dim_city AS
SELECT c.city_id AS city_key, c.city_name, c.country_code, co.country_name,
       c.latitude, c.longitude, c.timezone,
       CASE WHEN c.latitude >= 0 THEN 'Northern' ELSE 'Southern' END AS hemisphere
FROM weather_silver.city c
JOIN weather_silver.country co ON co.country_code = c.country_code;

CREATE OR REPLACE TABLE weather_gold.dim_weather_condition AS
SELECT weather_code AS condition_key, description, category
FROM weather_silver.weather_condition
UNION ALL
SELECT -1, 'Unknown', 'Unknown';

-- Grain: one row per city per day.
CREATE OR REPLACE TABLE weather_gold.fact_daily_weather AS
SELECT d.date_key,
       w.city_id AS city_key,
       COALESCE(c.weather_code, -1) AS condition_key,
       w.temp_max_c, w.temp_min_c, w.temp_mean_c,
       w.precipitation_mm, w.wind_max_kmh,
       a.pm2_5_avg, a.pm10_avg, a.european_aqi_max,
       CASE WHEN w.precipitation_mm >= 1 THEN 1 ELSE 0 END AS is_wet_day
FROM weather_silver.weather_daily w
JOIN weather_silver.dim_date_seed d ON d.full_date = w.obs_date
LEFT JOIN weather_silver.weather_condition c ON c.weather_code = w.weather_code
LEFT JOIN weather_silver.air_quality_daily a
       ON a.city_id = w.city_id AND a.obs_date = w.obs_date;

CREATE OR REPLACE TABLE weather_gold.agg_city_month AS
SELECT f.city_key, c.city_name, c.country_name, d.year, d.month,
       MIN(d.full_date) AS month_start,
       COUNT(*) AS days_observed,
       ROUND(AVG(f.temp_mean_c), 2) AS avg_temp_c,
       MAX(f.temp_max_c) AS max_temp_c,
       MIN(f.temp_min_c) AS min_temp_c,
       ROUND(SUM(f.precipitation_mm), 1) AS total_precip_mm,
       SUM(f.is_wet_day) AS wet_days,
       ROUND(AVG(f.pm2_5_avg), 2) AS avg_pm2_5
FROM weather_gold.fact_daily_weather f
JOIN weather_gold.dim_city c ON c.city_key = f.city_key
JOIN weather_gold.dim_date d ON d.date_key = f.date_key
GROUP BY f.city_key, c.city_name, c.country_name, d.year, d.month;
