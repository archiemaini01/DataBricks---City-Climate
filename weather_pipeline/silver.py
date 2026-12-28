"""Bronze records -> cleaned, deduplicated 3NF rows.

Plain Python so the same code runs on Databricks and on a laptop. The data is
small (about 3,650 city-days per year), so it fits comfortably on the driver.
"""
import json
import logging
from datetime import date, timedelta
from typing import cast

from . import config

log = logging.getLogger(__name__)

# table -> [(column, SQL type)]; the types work in both Spark SQL and DuckDB.
SCHEMAS = {
    "country": [("country_code", "STRING"), ("country_name", "STRING")],
    "city": [("city_id", "INT"), ("city_name", "STRING"), ("country_code", "STRING"),
             ("latitude", "DOUBLE"), ("longitude", "DOUBLE"), ("timezone", "STRING")],
    "weather_condition": [("weather_code", "INT"), ("description", "STRING"),
                          ("category", "STRING")],
    "weather_daily": [("city_id", "INT"), ("obs_date", "DATE"), ("weather_code", "INT"),
                      ("temp_max_c", "DOUBLE"), ("temp_min_c", "DOUBLE"),
                      ("temp_mean_c", "DOUBLE"), ("precipitation_mm", "DOUBLE"),
                      ("wind_max_kmh", "DOUBLE"), ("extracted_at", "STRING")],
    "air_quality_daily": [("city_id", "INT"), ("obs_date", "DATE"),
                          ("pm2_5_avg", "DOUBLE"), ("pm10_avg", "DOUBLE"),
                          ("european_aqi_max", "DOUBLE"), ("hours_observed", "INT"),
                          ("extracted_at", "STRING")],
    "dim_date_seed": [("date_key", "INT"), ("full_date", "DATE"), ("year", "INT"),
                      ("quarter", "INT"), ("month", "INT"), ("month_name", "STRING"),
                      ("day", "INT"), ("day_name", "STRING"), ("is_weekend", "BOOLEAN")],
    "schema_drift": [("source", "STRING"), ("field", "STRING"), ("change", "STRING")],
}

# WMO weather interpretation codes used by Open-Meteo.
WEATHER_CODES = {
    0: ("Clear sky", "Clear"), 1: ("Mainly clear", "Clear"),
    2: ("Partly cloudy", "Cloudy"), 3: ("Overcast", "Cloudy"),
    45: ("Fog", "Fog"), 48: ("Rime fog", "Fog"),
    51: ("Light drizzle", "Drizzle"), 53: ("Drizzle", "Drizzle"),
    55: ("Dense drizzle", "Drizzle"), 56: ("Freezing drizzle", "Drizzle"),
    57: ("Dense freezing drizzle", "Drizzle"),
    61: ("Light rain", "Rain"), 63: ("Rain", "Rain"), 65: ("Heavy rain", "Rain"),
    66: ("Freezing rain", "Rain"), 67: ("Heavy freezing rain", "Rain"),
    71: ("Light snow", "Snow"), 73: ("Snow", "Snow"), 75: ("Heavy snow", "Snow"),
    77: ("Snow grains", "Snow"),
    80: ("Light rain showers", "Rain"), 81: ("Rain showers", "Rain"),
    82: ("Violent rain showers", "Rain"),
    85: ("Snow showers", "Snow"), 86: ("Heavy snow showers", "Snow"),
    95: ("Thunderstorm", "Storm"), 96: ("Thunderstorm with hail", "Storm"),
    99: ("Thunderstorm with heavy hail", "Storm"),
}

WEATHER_COLUMNS = {
    "weather_code": "weather_code",
    "temperature_2m_max": "temp_max_c",
    "temperature_2m_min": "temp_min_c",
    "temperature_2m_mean": "temp_mean_c",
    "precipitation_sum": "precipitation_mm",
    "wind_speed_10m_max": "wind_max_kmh",
}


def _series(block, name, length):
    """A column from the API block, padded with nulls if the field disappeared."""
    values = block.get(name) or []
    return values if len(values) == length else [None] * length


def _weather_rows(record):
    daily = record["payload"].get("daily") or {}
    days = daily.get("time") or []
    columns = {out: _series(daily, src, len(days)) for src, out in WEATHER_COLUMNS.items()}
    for i, day in enumerate(days):
        values = {name: series[i] for name, series in columns.items()}
        # Days the archive has not filled yet come back entirely null.
        if all(v is None for v in values.values()):
            continue
        if values["weather_code"] is not None:
            values["weather_code"] = int(values["weather_code"])
        yield {"city_id": record["city_id"], "obs_date": date.fromisoformat(day),
               "extracted_at": record["extracted_at"], **values}


def _mean(values):
    return round(sum(values) / len(values), 2) if values else None


def _air_rows(record):
    hourly = record["payload"].get("hourly") or {}
    stamps = hourly.get("time") or []
    series = {name: _series(hourly, name, len(stamps)) for name in config.AIR_VARS}
    by_day = {}
    for i, stamp in enumerate(stamps):
        bucket = by_day.setdefault(stamp[:10], {name: [] for name in config.AIR_VARS})
        for name in config.AIR_VARS:
            value = series[name][i]
            # Negative concentrations are physically impossible.
            if value is not None and value >= 0:
                bucket[name].append(value)
    for day, bucket in by_day.items():
        hours = max(len(v) for v in bucket.values())
        if not hours:
            continue
        aqi = bucket["european_aqi"]
        yield {"city_id": record["city_id"], "obs_date": date.fromisoformat(day),
               "pm2_5_avg": _mean(bucket["pm2_5"]), "pm10_avg": _mean(bucket["pm10"]),
               "european_aqi_max": float(max(aqi)) if aqi else None,
               "hours_observed": hours, "extracted_at": record["extracted_at"]}


def detect_drift(records):
    """Report API fields that appeared or disappeared compared with what we expect."""
    expected = {"weather": ("daily", set(config.WEATHER_VARS)),
                "air_quality": ("hourly", set(config.AIR_VARS))}
    found = set()
    for record in records:
        block, wanted = expected[record["source"]]
        actual = set(record["payload"].get(block) or {}) - {"time"}
        found |= {(record["source"], f, "added") for f in actual - wanted}
        found |= {(record["source"], f, "missing") for f in wanted - actual}
    return [dict(zip(("source", "field", "change"), row)) for row in sorted(found)]


def _latest(rows):
    """One row per (city, day): the most recently extracted version wins."""
    keep = {}
    for row in rows:
        key = (row["city_id"], row["obs_date"])
        if key not in keep or row["extracted_at"] >= keep[key]["extracted_at"]:
            keep[key] = row
    return [keep[key] for key in sorted(keep)]


def date_rows(first, last):
    day = first
    while day <= last:
        yield {"date_key": int(day.strftime("%Y%m%d")), "full_date": day, "year": day.year,
               "quarter": (day.month - 1) // 3 + 1, "month": day.month,
               "month_name": day.strftime("%B"), "day": day.day,
               "day_name": day.strftime("%A"), "is_weekend": day.weekday() >= 5}
        day += timedelta(days=1)


def build(records):
    """records: dicts with source, city_id, extracted_at, payload (dict or JSON text)."""
    records = [{**r, "payload": json.loads(r["payload"]) if isinstance(r["payload"], str)
                else r["payload"]} for r in records]
    weather = _latest(row for r in records if r["source"] == "weather"
                      for row in _weather_rows(r))
    air = _latest(row for r in records if r["source"] == "air_quality"
                  for row in _air_rows(r))
    if not weather:
        raise ValueError("No usable weather rows in bronze; refusing to overwrite tables")

    cities = config.cities()
    countries = {c["country_code"]: c["country_name"] for c in cities}
    days = [row["obs_date"] for row in weather + air]
    drift = detect_drift(records)
    for item in drift:
        log.warning("schema drift: %(source)s field %(field)s %(change)s", item)

    return {
        "country": [{"country_code": k, "country_name": v}
                    for k, v in sorted(countries.items())],
        "city": [{col: cast(dict, c)[col] for col, _ in SCHEMAS["city"]} for c in cities],
        "weather_condition": [{"weather_code": k, "description": d, "category": c}
                              for k, (d, c) in WEATHER_CODES.items()],
        "weather_daily": weather,
        "air_quality_daily": air,
        "dim_date_seed": list(date_rows(min(days), max(days))),
        "schema_drift": drift,
    }

