"""Run the whole pipeline on your machine with DuckDB.

    python -m weather_pipeline.local --raw data/raw --db data/weather.duckdb
"""
import argparse
import json
import logging
import sys
from pathlib import Path

import duckdb

from . import quality, transform


class DuckEngine:
    def __init__(self, path=":memory:"):
        self.con = duckdb.connect(path)

    def sql(self, query):
        self.con.execute(query)

    def scalar(self, query):
        row = self.con.execute(query).fetchone()
        if row is None:
            raise RuntimeError(f"Query returned no result: {query}")
        return row[0]

    def write(self, table, schema, rows):
        columns = ", ".join(f"{name} {kind}" for name, kind in schema)
        self.con.execute(f"CREATE OR REPLACE TABLE {table} ({columns})")
        if rows:
            marks = ", ".join("?" for _ in schema)
            self.con.executemany(f"INSERT INTO {table} VALUES ({marks})",
                                 [[row[name] for name, _ in schema] for row in rows])


def read_raw(raw_dir):
    return [json.loads(p.read_text(encoding="utf-8")) for p in sorted(Path(raw_dir).glob("*.json"))]


def main(argv=None):
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    description = __doc__.splitlines()[0] if __doc__ else "Build the local weather warehouse."
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("--raw", default="data/raw")
    parser.add_argument("--db", default="data/weather.duckdb")
    args = parser.parse_args(argv)
    records = read_raw(args.raw)
    if not records:
        parser.error(f"no raw files in {args.raw}; run weather_pipeline.extract first")
    Path(args.db).parent.mkdir(parents=True, exist_ok=True)
    engine = DuckEngine(args.db)
    try:
        results = transform.run(engine, records)
        quality.enforce(results)
    finally:
        engine.con.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
