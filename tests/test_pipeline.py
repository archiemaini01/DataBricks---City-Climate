import io
import json
import urllib.error
from email.message import Message
from datetime import date, datetime, timezone
from pathlib import Path

import pytest

from tools import make_dashboard
from weather_pipeline import config, extract, quality, silver, transform
from weather_pipeline.api import ApiError, Client
from weather_pipeline.local import DuckEngine

ROOT = Path(__file__).resolve().parents[1]


def weather(city_id, stamp, days, high=10.0, **extra):
    n = len(days)
    return {"source": "weather", "city_id": city_id, "extracted_at": stamp, "payload": {"daily": {
        "time": days, "weather_code": [61] * n, "temperature_2m_max": [high] * n,
        "temperature_2m_min": [1.0] * n, "temperature_2m_mean": [5.0] * n,
        "precipitation_sum": [2.0] * n, "wind_speed_10m_max": [12.0] * n, **extra}}}


def air(city_id, stamp, day, values):
    n = len(values)
    return {"source": "air_quality", "city_id": city_id, "extracted_at": stamp, "payload": {
        "hourly": {"time": [f"{day}T{h:02d}:00" for h in range(n)], "pm2_5": values,
                   "pm10": [20] * n, "european_aqi": [30] * n}}}


def all_cities(stamp="2024-01-10T00:00:00", days=("2024-01-01", "2024-01-02")):
    return [weather(c["city_id"], stamp, list(days)) for c in config.cities()]


def test_latest_extraction_wins():
    records = [weather(1, "2024-01-09", ["2024-01-01"], high=20.0),
               weather(1, "2024-01-05", ["2024-01-01"], high=10.0)]
    rows = silver.build(records)["weather_daily"]
    assert [r["temp_max_c"] for r in rows] == [20.0]


def test_hourly_air_quality_aggregates_and_drops_bad_values():
    records = all_cities() + [air(1, "x", "2024-01-01", [10, None, -5, 20])]
    row = silver.build(records)["air_quality_daily"][0]
    assert row["pm2_5_avg"] == 15
    assert row["hours_observed"] == 4


def test_unfilled_days_are_skipped():
    record = weather(1, "x", ["2024-01-01", "2024-01-02"])
    daily = record["payload"]["daily"]
    for key in daily:
        if key != "time":
            daily[key][1] = None
    assert len(silver.build([record])["weather_daily"]) == 1


def test_schema_drift_is_reported_not_fatal():
    record = weather(1, "x", ["2024-01-01"], uv_index=[3])
    del record["payload"]["daily"]["wind_speed_10m_max"]
    tables = silver.build([record])
    assert tables["weather_daily"][0]["wind_max_kmh"] is None
    assert {(d["field"], d["change"]) for d in tables["schema_drift"]} == {
        ("uv_index", "added"), ("wind_speed_10m_max", "missing")}


def test_empty_bronze_does_not_overwrite():
    with pytest.raises(ValueError):
        silver.build([])


def test_end_to_end_passes_quality_and_is_idempotent():
    engine = DuckEngine()
    records = all_cities() + [air(1, "x", "2024-01-01", [10] * 24)]
    for _ in range(2):
        results = transform.run(engine, records)
    quality.enforce(results)
    assert engine.scalar("SELECT COUNT(*) FROM weather_gold.fact_daily_weather") == 20
    assert engine.scalar("SELECT SUM(wet_days) FROM weather_gold.agg_city_month") == 20


def test_bad_data_fails_quality():
    engine = DuckEngine()
    results = transform.run(engine, all_cities() + [weather(1, "z", ["2024-01-01"], high=99.0)])
    with pytest.raises(quality.QualityError, match="temperature_range"):
        quality.enforce(results)


class Response(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *args):
        pass


def scripted(*outcomes):
    queue = list(outcomes)

    def opener(url, timeout):
        item = queue.pop(0)
        if isinstance(item, int):
            headers = Message()
            headers["Retry-After"] = "7"
            raise urllib.error.HTTPError(url, item, "err", headers, io.BytesIO(b""))
        return Response(json.dumps(item).encode())

    return opener


def test_client_honours_retry_after():
    sleeps = []
    client = Client(min_interval=0, opener=scripted(429, {"ok": 1}), sleep=sleeps.append)
    assert client.get_json("https://x", {}) == {"ok": 1}
    assert sleeps == [7]


def test_client_does_not_retry_bad_requests():
    client = Client(opener=scripted(400), sleep=lambda _: pytest.fail("slept"))
    with pytest.raises(ApiError, match="HTTP 400"):
        client.get_json("https://x", {})


def test_one_failed_request_does_not_lose_the_rest(tmp_path):
    class Flaky:
        calls = 0

        def get_json(self, url, params):
            self.calls += 1
            if self.calls == 1:
                raise ApiError("boom")
            return {}

    written, failures = extract.extract(tmp_path, date(2024, 1, 1), date(2024, 1, 2), Flaky(),
                                        datetime(2024, 1, 10, tzinfo=timezone.utc))
    assert (len(written), len(failures)) == (19, 1)


def test_year_chunks():
    assert list(extract.year_chunks(date(2023, 12, 30), date(2024, 1, 2))) == [
        (date(2023, 12, 30), date(2023, 12, 31)), (date(2024, 1, 1), date(2024, 1, 2))]


def test_committed_dashboard_matches_generator():
    committed = json.loads((ROOT / "dashboards" / "weather.lvdash.json").read_text("utf-8"))
    assert committed == make_dashboard.build()
