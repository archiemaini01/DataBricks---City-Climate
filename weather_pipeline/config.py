"""Static configuration: the cities tracked, the API variables and the endpoints."""

# city_id, name, country_code, country_name, latitude, longitude, timezone
CITIES = [
    (1, "Toronto", "CA", "Canada", 43.6532, -79.3832, "America/Toronto"),
    (2, "Vancouver", "CA", "Canada", 49.2827, -123.1207, "America/Vancouver"),
    (3, "New York", "US", "United States", 40.7128, -74.0060, "America/New_York"),
    (4, "Mexico City", "MX", "Mexico", 19.4326, -99.1332, "America/Mexico_City"),
    (5, "London", "GB", "United Kingdom", 51.5074, -0.1278, "Europe/London"),
    (6, "Delhi", "IN", "India", 28.6139, 77.2090, "Asia/Kolkata"),
    (7, "Mumbai", "IN", "India", 19.0760, 72.8777, "Asia/Kolkata"),
    (8, "Tokyo", "JP", "Japan", 35.6762, 139.6503, "Asia/Tokyo"),
    (9, "Sydney", "AU", "Australia", -33.8688, 151.2093, "Australia/Sydney"),
    (10, "Cairo", "EG", "Egypt", 30.0444, 31.2357, "Africa/Cairo"),
]

CITY_FIELDS = ("city_id", "city_name", "country_code", "country_name",
               "latitude", "longitude", "timezone")

WEATHER_URL = "https://archive-api.open-meteo.com/v1/archive"
AIR_URL = "https://air-quality-api.open-meteo.com/v1/air-quality"

WEATHER_VARS = [
    "weather_code", "temperature_2m_max", "temperature_2m_min",
    "temperature_2m_mean", "precipitation_sum", "wind_speed_10m_max",
]
AIR_VARS = ["pm2_5", "pm10", "european_aqi"]

# The archive lags real time by about five days.
ARCHIVE_LAG_DAYS = 5
# Daily runs re-fetch this many days so late revisions and missed runs heal.
LOOKBACK_DAYS = 14


def cities():
    return [dict(zip(CITY_FIELDS, row)) for row in CITIES]
