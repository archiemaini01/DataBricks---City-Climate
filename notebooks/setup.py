# Databricks notebook source
# Creates the schemas and the raw-file volume. Safe to run repeatedly.
dbutils = globals().get("dbutils")
spark = globals().get("spark")
if dbutils is None or spark is None:
    raise RuntimeError("This notebook must run in a Databricks notebook session.")

dbutils.widgets.text("catalog", "workspace")
catalog = dbutils.widgets.get("catalog")

for schema in ("weather_bronze", "weather_silver", "weather_gold"):
    spark.sql(f"CREATE SCHEMA IF NOT EXISTS `{catalog}`.{schema}")
spark.sql(f"CREATE VOLUME IF NOT EXISTS `{catalog}`.weather_bronze.raw")
