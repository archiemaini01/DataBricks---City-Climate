# Databricks notebook source
# Appends files not seen before from the volume into the bronze Delta table.
# The payload stays a JSON string, so new API fields can never break ingestion.
import json
import os

dbutils = globals().get("dbutils")
spark = globals().get("spark")
if dbutils is None or spark is None:
    raise RuntimeError("This notebook must run in a Databricks notebook session.")

dbutils.widgets.text("catalog", "workspace")
catalog = dbutils.widgets.get("catalog")
volume = f"/Volumes/{catalog}/weather_bronze/raw"
table = f"`{catalog}`.weather_bronze.api_response"

spark.sql(f"""CREATE TABLE IF NOT EXISTS {table} (
    file_name STRING, source STRING, city_id INT, extracted_at STRING,
    payload STRING, loaded_at TIMESTAMP)""")

# COMMAND ----------

seen = {row.file_name for row in spark.sql(f"SELECT file_name FROM {table}").collect()}
rows, bad = [], []
for name in sorted(os.listdir(volume)):
    if not name.endswith(".json") or name in seen:
        continue
    try:
        with open(f"{volume}/{name}", encoding="utf-8") as handle:
            doc = json.load(handle)
        rows.append((name, doc["source"], int(doc["city_id"]), doc["extracted_at"],
                     json.dumps(doc["payload"])))
    except (ValueError, KeyError, TypeError) as error:
        bad.append(f"{name}: {error!r}")

if rows:
    schema = "file_name STRING, source STRING, city_id INT, extracted_at STRING, payload STRING"
    new = spark.createDataFrame(rows, schema).selectExpr("*", "current_timestamp() AS loaded_at")
    new.write.mode("append").saveAsTable(table)
print(f"loaded {len(rows)} new files")

# Good files are already committed; fail loudly so bad ones get looked at.
if bad:
    raise ValueError("Unreadable raw files: " + "; ".join(bad))
