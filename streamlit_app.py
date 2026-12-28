"""Interactive dashboard over the gold tables.

    streamlit run streamlit_app.py

Reads data/weather.duckdb. If it does not exist, the pipeline builds it from the
last year of data, so the app also works on a fresh host.
"""
from datetime import date, timedelta
from pathlib import Path
from typing import cast

import altair as alt
import duckdb
import streamlit as st

from weather_pipeline import config, extract, quality, transform
from weather_pipeline.local import DuckEngine, read_raw

ROOT = Path(__file__).parent
DB = ROOT / "data" / "weather.duckdb"
RAW = ROOT / "data" / "raw"

# Illuminated green/red palette, assigned in fixed order.
SERIES = ["#22c55e", "#ef4444", "#84cc16", "#fb923c"]
MAX_CITIES = len(SERIES)

st.set_page_config(page_title="City Climate Observatory", page_icon="🌦️", layout="wide")

st.markdown("""
<style>
:root {
  --primary-color: #22c55e;
}
[data-testid="stAppViewContainer"] {
  background:
    radial-gradient(circle at 92% 8%, rgba(34, 197, 94, 0.15), transparent 24rem),
    radial-gradient(circle at 8% 82%, rgba(239, 68, 68, 0.12), transparent 28rem),
    linear-gradient(145deg, #090b0a 0%, #0d110f 58%, #090a09 100%);
  color: #edf5ef;
}
[data-testid="stHeader"] {
  background: rgba(9, 11, 10, 0.72);
  backdrop-filter: blur(14px);
}
[data-testid="stSidebar"] {
  background:
    linear-gradient(180deg, rgba(34, 197, 94, 0.10), transparent 42%),
    linear-gradient(0deg, rgba(239, 68, 68, 0.08), transparent 38%),
    #101512;
  border-right: 1px solid rgba(132, 204, 22, 0.16);
  box-shadow: 12px 0 40px rgba(34, 197, 94, 0.025);
}
[data-testid="stSidebar"] * {
  color: #edf5ef;
}
[data-testid="stMetric"] {
  background: linear-gradient(145deg, rgba(18, 24, 20, 0.96), rgba(12, 16, 13, 0.96));
  border: 1px solid rgba(34, 197, 94, 0.18);
  border-radius: 14px;
  padding: 14px;
  box-shadow:
    0 14px 34px rgba(0, 0, 0, 0.28),
    0 0 22px rgba(34, 197, 94, 0.055),
    inset 0 1px 0 rgba(255, 255, 255, 0.025);
}
[data-testid="stMetric"]:hover {
  border-color: rgba(34, 197, 94, 0.42);
  box-shadow: 0 14px 34px rgba(0, 0, 0, 0.32), 0 0 26px rgba(34, 197, 94, 0.10);
}
[data-testid="stMetricLabel"], [data-testid="stMetricValue"] {
  color: #edf5ef;
}
div[data-testid="stVerticalBlockBorderWrapper"] {
  border-color: rgba(239, 68, 68, 0.10);
}
div[data-baseweb="tab"] {
  font-weight: 600;
}
[data-baseweb="tab"]:hover {
  color: #4ade80;
}
[data-baseweb="tab"][aria-selected="true"] {
  border-bottom-color: #22c55e !important;
  color: #86efac;
  text-shadow: 0 0 14px rgba(34, 197, 94, 0.42);
}
div[data-testid="stDataFrame"] {
  border: 1px solid rgba(239, 68, 68, 0.12);
  border-radius: 12px;
  overflow: hidden;
  box-shadow: 0 0 26px rgba(239, 68, 68, 0.025);
}
.stButton > button, .stDownloadButton > button {
  border: 1px solid rgba(34, 197, 94, 0.30);
  background: rgba(34, 197, 94, 0.08);
  color: #dcfce7;
  box-shadow: 0 0 18px rgba(34, 197, 94, 0.08);
}
.stButton > button:hover, .stDownloadButton > button:hover {
  border-color: #22c55e;
  background: rgba(34, 197, 94, 0.15);
  color: #ffffff;
  box-shadow: 0 0 24px rgba(34, 197, 94, 0.18);
}
</style>
""", unsafe_allow_html=True)


@st.cache_resource(show_spinner="First run: building the warehouse from the Open-Meteo API...")
def ensure_database():
    if DB.exists():
        return
    if not list(RAW.glob("*.json")):
        end = date.today() - timedelta(days=config.ARCHIVE_LAG_DAYS)
        extract.extract(RAW, end - timedelta(days=364), end)
    DB.parent.mkdir(parents=True, exist_ok=True)
    building = DB.with_suffix(".building")
    building.unlink(missing_ok=True)
    engine = DuckEngine(str(building))
    try:
        quality.enforce(transform.run(engine, read_raw(RAW)))
    finally:
        engine.con.close()
    building.replace(DB)  # only a database that passed its checks is published


def query(sql, params=None):
    with duckdb.connect(str(DB), read_only=True) as con:
        return con.execute(sql, params or []).df()


def city_colours(selected):
    """A city keeps its colour while selected; adding or removing others never repaints it."""
    slots = st.session_state.setdefault("slots", {})
    for name in list(slots):
        if name not in selected:
            del slots[name]
    for name in selected:
        if name not in slots:
            slots[name] = next(i for i in range(MAX_CITIES) if i not in slots.values())
    return alt.Scale(domain=selected, range=[SERIES[slots[n]] for n in selected])


def line_chart(data, field, title, scale):
    hover = alt.selection_point(fields=["month_start"], nearest=True, on="pointerover",
                                empty=False)
    base = alt.Chart(data).encode(
        x=alt.X("month_start:T", title=None),
        y=alt.Y(f"{field}:Q", title=title, scale=alt.Scale(zero=False)),
        color=alt.Color("city_name:N", title=None, scale=scale, legend=alt.Legend(orient="top")))
    tooltip = [alt.Tooltip("city_name:N", title="City"),
               alt.Tooltip("month_start:T", title="Month", format="%b %Y"),
               alt.Tooltip(f"{field}:Q", title=title, format=".1f"),
               alt.Tooltip("days_observed:Q", title="Days")]
    points = base.mark_point(size=80, filled=True).encode(
        tooltip=tooltip,
        opacity=alt.condition(hover, alt.value(1), alt.value(0))).add_params(hover)
    return (base.mark_line(strokeWidth=2) + points).properties(height=320)


ensure_database()

cities = query("SELECT city_name FROM weather_gold.dim_city ORDER BY city_key").city_name.tolist()
bounds = query("SELECT MIN(full_date) AS first, MAX(full_date) AS last "
               "FROM weather_gold.dim_date")
first = date.fromisoformat(str(bounds.iloc[0, 0]).split()[0])
last = date.fromisoformat(str(bounds.iloc[0, 1]).split()[0])

with st.sidebar:
    st.title("🌦️ Climate Observatory")
    st.caption("Daily weather and air quality for 10 cities")
    selected = st.multiselect("Compare cities", cities, max_selections=MAX_CITIES,
                              default=["Toronto", "London", "Delhi", "Sydney"])
    picked = st.date_input("Date range", (first, last), min_value=first, max_value=last)
    st.caption(f"Data through {last:%d %b %Y}. Source: Open-Meteo.com (CC BY 4.0).")

picked_values = cast(tuple[date, date], picked) if isinstance(picked, tuple) else None
start, end = picked_values if picked_values else (first, last)

# Monthly figures are computed from the daily fact so partial months respect the filter.
monthly = query("""
    SELECT c.city_name, CAST(date_trunc('month', d.full_date) AS DATE) AS month_start,
           COUNT(*) AS days_observed,
           AVG(f.temp_mean_c) AS avg_temp_c,
           SUM(f.precipitation_mm) AS total_precip_mm,
           AVG(f.pm2_5_avg) AS avg_pm2_5
    FROM weather_gold.fact_daily_weather f
    JOIN weather_gold.dim_city c USING (city_key)
    JOIN weather_gold.dim_date d USING (date_key)
    WHERE d.full_date BETWEEN ? AND ?
    GROUP BY 1, 2 ORDER BY 1, 2""", [start, end])

totals = query("""
    SELECT c.city_name AS "City",
           ROUND(AVG(f.temp_mean_c), 1) AS "Avg temp (°C)",
           ROUND(SUM(f.precipitation_mm)) AS "Rain and snow (mm)",
           CAST(SUM(f.is_wet_day) AS INTEGER) AS "Wet days",
           ROUND(AVG(f.pm2_5_avg), 1) AS "PM2.5 (µg/m³)"
    FROM weather_gold.fact_daily_weather f
    JOIN weather_gold.dim_city c USING (city_key)
    JOIN weather_gold.dim_date d USING (date_key)
    WHERE d.full_date BETWEEN ? AND ?
    GROUP BY 1 ORDER BY 1""", [start, end])

st.title("City Climate Observatory")
st.caption(f"{start:%d %b %Y} to {end:%d %b %Y}")

ranking_tab, compare_tab, pipeline_tab = st.tabs(
    ["🏙️ All cities", "📈 Compare cities", "🛠️ Pipeline health"])

with compare_tab:
    if not selected:
        st.info("Pick at least one city in the sidebar.")
    else:
        scale = city_colours(selected)
        chosen = monthly[monthly.city_name.isin(selected)]
        for column, name in zip(st.columns(MAX_CITIES), selected):
            row = totals[totals.City == name].iloc[0]
            row_values = cast(dict, row.to_dict())
            column.metric(f"{name}: average temperature",
                          f"{float(row_values['Avg temp (°C)']):.1f} °C")
            column.caption(
                f"{float(row_values['Wet days']):.0f} wet days · "
                f"PM2.5 {float(row_values['PM2.5 (µg/m³)']):.1f}")
        for field, title, heading in [
                ("avg_temp_c", "°C", "Average temperature by month"),
                ("total_precip_mm", "mm", "Precipitation by month"),
                ("avg_pm2_5", "µg/m³", "Fine particle pollution (PM2.5) by month")]:
            st.subheader(heading)
            st.altair_chart(line_chart(chosen, field, title, scale), width="stretch")
        with st.expander("Table view"):
            st.dataframe(chosen, hide_index=True, width="stretch")

with ranking_tab:
    metric = st.selectbox("Rank by", [c for c in totals.columns if c != "City"])
    bars = alt.Chart(totals).mark_bar(color=SERIES[0], cornerRadiusEnd=4, size=20).encode(
        x=alt.X(f"{metric}:Q", title=metric),
        y=alt.Y("City:N", sort="-x", title=None),
        tooltip=["City", metric]).properties(height=360)
    st.altair_chart(bars, width="stretch")
    st.dataframe(totals, hide_index=True, width="stretch")

with pipeline_tab:
    with duckdb.connect(str(DB), read_only=True) as con:
        def quality_scalar(sql):
            row = con.execute(sql).fetchone()
            if row is None:
                raise RuntimeError(f"Quality check returned no result: {sql}")
            return row[0]

        results = quality.run(quality_scalar)
    passed = sum(r["passed"] for r in results)
    a, b, c = st.columns(3)
    a.metric("Quality checks passing", f"{passed} of {len(results)}")
    fact_count = int(str(query(
        "SELECT COUNT(*) AS n FROM weather_gold.fact_daily_weather").iloc[0, 0]))
    b.metric("City-days in the fact table",
             f"{fact_count:,}")
    c.metric("Latest observation", f"{last:%d %b %Y}")
    st.dataframe(
        [{"Check": r["check_name"].replace("_", " "), "Severity": r["severity"],
          "Status": "✅ pass" if r["passed"] else
          ("❌ fail" if r["severity"] == "error" else "⚠️ warning"),
          "Violations": r["violations"]} for r in results],
        hide_index=True, width="stretch")
    st.subheader("How the data gets here")
    st.markdown("Open-Meteo API → raw JSON → **bronze** → **silver** (3NF) → "
                "**gold** (star schema) → quality checks → dashboard")
