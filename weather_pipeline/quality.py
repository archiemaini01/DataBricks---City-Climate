"""Data quality checks. Each query counts violations; zero means the check passes."""

S, G = "weather_silver", "weather_gold"

# (name, severity, SQL). "error" fails the run, "warn" is only reported.
CHECKS = [
    ("weather_daily_unique", "error",
     f"SELECT COUNT(*) FROM (SELECT city_id, obs_date FROM {S}.weather_daily "
     "GROUP BY city_id, obs_date HAVING COUNT(*) > 1) t"),
    ("air_quality_unique", "error",
     f"SELECT COUNT(*) FROM (SELECT city_id, obs_date FROM {S}.air_quality_daily "
     "GROUP BY city_id, obs_date HAVING COUNT(*) > 1) t"),
    ("fact_matches_silver", "error",
     f"SELECT ABS((SELECT COUNT(*) FROM {G}.fact_daily_weather) - "
     f"(SELECT COUNT(*) FROM {S}.weather_daily))"),
    ("fact_city_fk", "error",
     f"SELECT COUNT(*) FROM {G}.fact_daily_weather f LEFT JOIN {G}.dim_city c "
     "ON c.city_key = f.city_key WHERE c.city_key IS NULL"),
    ("temperature_range", "error",
     f"SELECT COUNT(*) FROM {S}.weather_daily WHERE temp_max_c > 60 "
     "OR temp_min_c < -90 OR temp_min_c > temp_max_c"),
    ("precipitation_not_negative", "error",
     f"SELECT COUNT(*) FROM {S}.weather_daily WHERE precipitation_mm < 0"),
    ("every_city_present", "error",
     f"SELECT COUNT(*) FROM {S}.city c LEFT JOIN (SELECT DISTINCT city_id FROM "
     f"{S}.weather_daily) w ON w.city_id = c.city_id WHERE w.city_id IS NULL"),
    ("temperature_nulls", "warn",
     f"SELECT COUNT(*) FROM {S}.weather_daily WHERE temp_mean_c IS NULL"),
    ("no_date_gaps", "warn",
     "SELECT COUNT(*) FROM (SELECT city_id FROM "
     f"{S}.weather_daily GROUP BY city_id HAVING COUNT(*) < "
     f"(SELECT COUNT(*) FROM {S}.dim_date_seed)) t"),
    ("no_schema_drift", "warn", f"SELECT COUNT(*) FROM {S}.schema_drift"),
]


class QualityError(RuntimeError):
    pass


def run(scalar, max_age_days=10, today=None):
    """scalar(sql) -> first value of the first row. Returns result dicts."""
    from datetime import date, timedelta

    cutoff = (today or date.today()) - timedelta(days=max_age_days)
    freshness = ("data_is_fresh", "warn",
                 f"SELECT CASE WHEN MAX(obs_date) >= DATE '{cutoff}' THEN 0 ELSE 1 END "
                 f"FROM {S}.weather_daily")
    results = []
    for name, severity, query in [*CHECKS, freshness]:
        violations = int(scalar(query))
        results.append({"check_name": name, "severity": severity,
                        "violations": violations, "passed": violations == 0})
    return results


def enforce(results):
    failed = [r["check_name"] for r in results if r["severity"] == "error" and not r["passed"]]
    if failed:
        raise QualityError(f"Data quality checks failed: {', '.join(failed)}")
