"""Silver -> gold -> quality, against any engine with `write`, `sql` and `scalar`."""
import logging
from pathlib import Path

from . import quality, silver

log = logging.getLogger(__name__)

GOLD_SQL = Path(__file__).parent / "sql" / "gold.sql"


def statements(text):
    body = "\n".join(line for line in text.splitlines() if not line.lstrip().startswith("--"))
    return [part.strip() for part in body.split(";") if part.strip()]


def run(engine, records):
    for schema in ("weather_silver", "weather_gold"):
        engine.sql(f"CREATE SCHEMA IF NOT EXISTS {schema}")
    for table, rows in silver.build(records).items():
        engine.write(f"weather_silver.{table}", silver.SCHEMAS[table], rows)
        log.info("weather_silver.%s: %d rows", table, len(rows))
    for statement in statements(GOLD_SQL.read_text(encoding="utf-8")):
        engine.sql(statement)
    results = quality.run(engine.scalar)
    for r in results:
        log.info("%-28s %-5s %s", r["check_name"], r["severity"],
                 "ok" if r["passed"] else f"{r['violations']} violation(s)")
    return results
