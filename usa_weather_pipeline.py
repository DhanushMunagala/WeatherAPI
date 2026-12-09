import pandas as pd
import requests
from getpass import getpass
from sqlalchemy import create_engine, URL

# 1. READ THE CITY AND COUNTY LOCATION LISTS
tables = []

for file in ["place", "counties"]:
    url = (
        "https://www2.census.gov/geo/docs/maps-data/data/"
        f"gazetteer/2025_Gazetteer/2025_Gaz_{file}_national.zip"
    )
    table = pd.read_csv(
        url, sep="|", compression="zip",
        dtype=str, encoding="utf-8-sig"
    )
    table.columns = table.columns.str.strip()
    tables.append(table)

locations = pd.concat(tables, ignore_index=True)

# 2. CHOOSE YOUR LOCATION
state = input("Enter state abbreviation, such as TN: ").strip().upper()
name = input("Enter city or county, such as Knoxville: ").strip()

if not name:
    raise ValueError("Please enter a city or county name.")

matches = locations[
    (locations["USPS"] == state)
    & locations["NAME"].str.contains(name, case=False, regex=False)
].reset_index(drop=True)

if matches.empty:
    raise ValueError("Location not found. Check the name and state.")

print(matches[["NAME", "USPS"]])
number = int(input("Enter the row number of your location: "))

if not 0 <= number < len(matches):
    raise ValueError("Please enter one of the displayed row numbers.")

place = matches.iloc[number]

# 3. EXTRACT WEATHER DATA
response = requests.get(
    "https://api.open-meteo.com/v1/forecast",
    params={
        "latitude": place["INTPTLAT"],
        "longitude": place["INTPTLONG"],
        "hourly": "temperature_2m,relative_humidity_2m",
        "forecast_days": 1,
        "timezone": "UTC"
    },
    timeout=30
)
response.raise_for_status()
df = pd.DataFrame(response.json()["hourly"])

# 4. CLEAN AND TRANSFORM
df.columns = ["weather_time", "temperature_c", "humidity_percent"]
df["weather_time"] = pd.to_datetime(df["weather_time"], utc=True)
df["temperature_c"] = pd.to_numeric(df["temperature_c"], errors="coerce")
df["humidity_percent"] = pd.to_numeric(df["humidity_percent"], errors="coerce")
df = df.dropna().drop_duplicates(subset="weather_time")
df = df[df["humidity_percent"].between(0, 100)].copy()
df["temperature_f"] = (df["temperature_c"] * 9 / 5 + 32).round(2)
df["location"] = place["NAME"]
df["state"] = state

if df.empty:
    raise ValueError("No valid weather records to save.")

# 5. LOAD INTO POSTGRESQL
password = getpass("Enter your PostgreSQL password: ")
connection = URL.create(
    "postgresql+psycopg2",
    username="postgres", password=password,
    host="localhost", port=5433, database="weather_db"
)
engine = create_engine(connection)

with engine.begin() as database:
    df.to_sql("simple_weather", database, if_exists="replace", index=False)

engine.dispose()
print(df.head())
print(f"Batch completed: {len(df)} weather records saved.")

# python usa_weather_pipeline.py
