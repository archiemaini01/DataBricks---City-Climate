# Demo video outline (about 5 minutes)

1. **Problem and data (30 s):** comparing weather and air quality across 10 cities.
2. **Architecture (60 s):** the diagram in the README, and why extraction runs on GitHub Actions.
3. **Ingestion (60 s):** `api.py` retries and throttling; a raw JSON file in the volume.
4. **Modelling (60 s):** bronze, silver and gold tables in Catalog Explorer; the two diagrams.
5. **Quality (45 s):** `quality_results` table; `test_bad_data_fails_quality`.
6. **Automation (45 s):** a green GitHub Actions run and the Lakeflow job graph.
7. **Dashboard (45 s):** temperature, rainfall and PM2.5 trends; one insight you found.
8. **Lessons (15 s):** what you would change at larger scale.
