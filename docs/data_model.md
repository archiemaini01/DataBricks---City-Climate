# Data model

## Bronze

`weather_bronze.api_response`: one row per raw file (`file_name`, `source`, `city_id`,
`extracted_at`, `payload` as JSON text, `loaded_at`). Append only.

## Silver (3NF)

```mermaid
erDiagram
    country ||--o{ city : contains
    city ||--o{ weather_daily : observes
    city ||--o{ air_quality_daily : observes
    weather_condition ||--o{ weather_daily : classifies
    country { string country_code PK
              string country_name }
    city { int city_id PK
           string city_name
           string country_code FK
           double latitude
           double longitude
           string timezone }
    weather_condition { int weather_code PK
                        string description
                        string category }
    weather_daily { int city_id PK, FK
                    date obs_date PK
                    int weather_code FK
                    double temp_max_c
                    double temp_min_c
                    double temp_mean_c
                    double precipitation_mm
                    double wind_max_kmh
                    string extracted_at }
    air_quality_daily { int city_id PK, FK
                        date obs_date PK
                        double pm2_5_avg
                        double pm10_avg
                        double european_aqi_max
                        int hours_observed
                        string extracted_at }
```

Keys are enforced by the quality checks, not by table constraints. Two helper tables also
live here: `dim_date_seed` (calendar) and `schema_drift`.

## Gold (star schema)

Fact grain: one city, one day.

```mermaid
erDiagram
    dim_date ||--o{ fact_daily_weather : date_key
    dim_city ||--o{ fact_daily_weather : city_key
    dim_weather_condition ||--o{ fact_daily_weather : condition_key
    fact_daily_weather { int date_key FK
                         int city_key FK
                         int condition_key FK
                         double temp_max_c
                         double temp_min_c
                         double temp_mean_c
                         double precipitation_mm
                         double wind_max_kmh
                         double pm2_5_avg
                         double pm10_avg
                         double european_aqi_max
                         int is_wet_day }
    dim_date { int date_key PK
               date full_date
               int year
               int month
               string day_name
               boolean is_weekend }
    dim_city { int city_key PK
               string city_name
               string country_name
               string hemisphere }
    dim_weather_condition { int condition_key PK
                            string description
                            string category }
```

`agg_city_month` summarises the fact table per city and month for the dashboard.
`condition_key = -1` means the API gave no weather code.
