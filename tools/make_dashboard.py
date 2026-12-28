"""Generate dashboards/weather.lvdash.json (easier to maintain than hand-edited JSON).

The dashboard reads the `workspace` catalog; change CATALOG if yours differs.
"""
import json
from pathlib import Path

CATALOG = "workspace"
GOLD = f"{CATALOG}.weather_gold"

DATASETS = {
    "monthly": f"SELECT city_name, month_start, avg_temp_c, total_precip_mm, avg_pm2_5 "
               f"FROM {GOLD}.agg_city_month",
    "latest": f"SELECT c.city_name, d.full_date, w.description, f.temp_max_c, f.temp_min_c, "
              f"f.precipitation_mm, f.pm2_5_avg FROM {GOLD}.fact_daily_weather f "
              f"JOIN {GOLD}.dim_city c ON c.city_key = f.city_key "
              f"JOIN {GOLD}.dim_date d ON d.date_key = f.date_key "
              f"JOIN {GOLD}.dim_weather_condition w ON w.condition_key = f.condition_key "
              f"QUALIFY ROW_NUMBER() OVER (PARTITION BY f.city_key ORDER BY d.full_date DESC) = 1",
    "conditions": f"SELECT c.city_name, w.category, COUNT(*) AS days "
                  f"FROM {GOLD}.fact_daily_weather f "
                  f"JOIN {GOLD}.dim_city c ON c.city_key = f.city_key "
                  f"JOIN {GOLD}.dim_weather_condition w ON w.condition_key = f.condition_key "
                  f"GROUP BY c.city_name, w.category",
}


def _query(dataset, columns):
    return [{"name": "main_query", "query": {
        "datasetName": dataset,
        "fields": [{"name": c, "expression": f"`{c}`"} for c in columns],
        "disaggregated": True}}]


def chart(name, title, dataset, kind, x, x_scale, y, color, position):
    def field(column, scale):
        return {"fieldName": column, "scale": {"type": scale}, "displayName": column}

    return {"widget": {"name": name, "queries": _query(dataset, [x, y, color]), "spec": {
        "version": 3, "widgetType": kind,
        "encodings": {"x": field(x, x_scale), "y": field(y, "quantitative"),
                      "color": field(color, "categorical")},
        "frame": {"showTitle": True, "title": title}}}, "position": position}


def table(name, title, dataset, columns, position):
    return {"widget": {"name": name, "queries": _query(dataset, columns), "spec": {
        "version": 1, "widgetType": "table",
        "encodings": {"columns": [{"fieldName": c, "displayName": c} for c in columns]},
        "frame": {"showTitle": True, "title": title}}}, "position": position}


def pos(x, y, width, height):
    return {"x": x, "y": y, "width": width, "height": height}


def build():
    layout = [
        table("latest_table", "Latest observed day per city", "latest",
              ["city_name", "full_date", "description", "temp_max_c", "temp_min_c",
               "precipitation_mm", "pm2_5_avg"], pos(0, 0, 6, 6)),
        chart("temp_trend", "Average temperature by month (°C)", "monthly", "line",
              "month_start", "temporal", "avg_temp_c", "city_name", pos(0, 6, 6, 7)),
        chart("rain_trend", "Precipitation by month (mm)", "monthly", "line",
              "month_start", "temporal", "total_precip_mm", "city_name", pos(0, 13, 3, 7)),
        chart("air_trend", "PM2.5 by month (µg/m³)", "monthly", "line",
              "month_start", "temporal", "avg_pm2_5", "city_name", pos(3, 13, 3, 7)),
        chart("condition_mix", "Days by weather condition", "conditions", "bar",
              "city_name", "categorical", "days", "category", pos(0, 20, 6, 7)),
    ]
    return {
        "datasets": [{"name": k, "displayName": k, "queryLines": [v]} for k, v in DATASETS.items()],
        "pages": [{"name": "overview", "displayName": "Overview", "layout": layout,
                   "pageType": "PAGE_TYPE_CANVAS"}],
    }


if __name__ == "__main__":
    out = Path(__file__).resolve().parents[1] / "dashboards" / "weather.lvdash.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(build(), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(out)
