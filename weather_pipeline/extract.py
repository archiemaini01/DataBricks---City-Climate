"""Pull raw API responses and store them unchanged, one JSON file per request.

    python -m weather_pipeline.extract                      # recent window
    python -m weather_pipeline.extract --start 2024-01-01   # backfill
"""
import argparse
import json
import logging
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from . import config
from .api import ApiError, Client

log = logging.getLogger(__name__)


def default_window(today):
    end = today - timedelta(days=config.ARCHIVE_LAG_DAYS)
    return end - timedelta(days=config.LOOKBACK_DAYS - 1), end


def year_chunks(start, end):
    """Split a range by calendar year to keep individual requests modest."""
    while start <= end:
        stop = min(end, date(start.year, 12, 31))
        yield start, stop
        start = stop + timedelta(days=1)


def requests_for(city, start, end):
    base = {
        "latitude": city["latitude"],
        "longitude": city["longitude"],
        "timezone": city["timezone"],
        "start_date": start.isoformat(),
        "end_date": end.isoformat(),
    }
    yield "weather", config.WEATHER_URL, {**base, "daily": ",".join(config.WEATHER_VARS)}
    yield "air_quality", config.AIR_URL, {**base, "hourly": ",".join(config.AIR_VARS)}


def extract(out_dir, start, end, client=None, now=None):
    """Write raw files. Returns (files_written, failures)."""
    client = client or Client()
    now = now or datetime.now(timezone.utc)
    stamp = now.strftime("%Y%m%dT%H%M%SZ")
    written, failures = [], []
    for city in config.cities():
        for chunk_start, chunk_end in year_chunks(start, end):
            for source, url, params in requests_for(city, chunk_start, chunk_end):
                try:
                    payload = client.get_json(url, params)
                except ApiError as error:
                    # One bad city must not lose the rest of the run.
                    log.error("%s %s: %s", source, city["city_name"], error)
                    failures.append((source, city["city_id"], str(error)))
                    continue
                name = (f"{source}__city{city['city_id']}__{chunk_start}_"
                        f"{chunk_end}__{stamp}.json")
                path = Path(out_dir) / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(json.dumps({
                    "source": source,
                    "city_id": city["city_id"],
                    "extracted_at": now.isoformat(timespec="seconds"),
                    "request": params,
                    "payload": payload,
                }), encoding="utf-8")
                written.append(path)
                log.info("wrote %s", name)
    return written, failures


def main(argv=None):
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    start_default, end_default = default_window(date.today())
    description = __doc__.splitlines()[0] if __doc__ else "Extract weather and air-quality data."
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("--start", type=date.fromisoformat, default=start_default)
    parser.add_argument("--end", type=date.fromisoformat, default=end_default)
    parser.add_argument("--out", default="data/raw")
    args = parser.parse_args(argv)
    if args.start > args.end:
        parser.error("--start is after --end")
    written, failures = extract(args.out, args.start, args.end)
    log.info("%d files written, %d requests failed", len(written), len(failures))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
