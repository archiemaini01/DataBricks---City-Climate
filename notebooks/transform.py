# Databricks notebook source
# Bronze -> silver (3NF) -> gold (star schema) -> quality checks.
import logging
import os
import sys
from typing import Any, cast

sys.path.append(os.path.abspath(".."))
logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s", force=True)
logging.getLogger("py4j").setLevel(logging.WARNING)

from weather_pipeline import quality, transform

dbutils = cast(Any, globals().get("dbutils"))
spark = cast(Any, globals().get("spark"))
if dbutils is None or spark is None:
    raise RuntimeError("This notebook must run in a Databricks notebook session.")
assert spark is not None

dbutils.widgets.text("catalog", "workspace")
catalog = dbutils.widgets.get("catalog")
spark.sql(f"USE CATALOG `{catalog}`")


class SparkEngine:
    def sql(self, query):
        spark.sql(query)

    def scalar(self, query):
        return spark.sql(query).collect()[0][0]

    def write(self, table, schema, rows):
        ddl = ", ".join(f"{name} {kind}" for name, kind in schema)
        data = [tuple(row[name] for name, _ in schema) for row in rows]
        (spark.createDataFrame(data, ddl).write.mode("overwrite")
            .option("overwriteSchema", "true").saveAsTable(table))


# COMMAND ----------

records = [row.asDict() for row in spark.sql(
    "SELECT source, city_id, extracted_at, payload FROM weather_bronze.api_response").collect()]
results = transform.run(SparkEngine(), records)

# COMMAND ----------

# Keep a history of check results, then fail the task if any "error" check failed.
(spark.createDataFrame(results)
    .selectExpr("check_name", "severity", "violations", "passed", "current_timestamp() AS run_at")
    .write.mode("append").saveAsTable("weather_gold.quality_results"))
quality.enforce(results)
