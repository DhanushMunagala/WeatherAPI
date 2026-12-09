import streamlit as st
import requests
import pandas as pd
from sqlalchemy import create_engine, URL

st.title("Weather App")

city = st.text_input("City", "Mobile")
state = st.text_input("State", "Alabama")
password = st.text_input("PostgreSQL password", type="password")

if st.button("Get Weather and Save"):
    if not city.strip() or not state.strip() or not password:
        st.warning("Enter a city, state, and database password.")
        st.stop()

    # Find the city's coordinates.
    response = requests.get(
        "https://geocoding-api.open-meteo.com/v1/search",
        params={"name": city, "countryCode": "US", "count": 100},
        timeout=30
    )
    response.raise_for_status()

    places = response.json().get("results", [])
    places = [
        place for place in places
        if place.get("admin1", "").lower() == state.strip().lower()
    ]

    if not places:
        st.error("City not found. Check the city and full state name.")
        st.stop()

    place = places[0]

    # Download hourly weather forecasts.
    response = requests.get(
        "https://api.open-meteo.com/v1/forecast",
        params={
            "latitude": place["latitude"],
            "longitude": place["longitude"],
            "hourly": "temperature_2m",
            "forecast_days": 1,
            "timezone": "UTC"
        },
        timeout=30
    )
    response.raise_for_status()

    # Convert the data into a table and clean it.
    df = pd.DataFrame(response.json()["hourly"])
    df = df.rename(columns={
        "time": "weather_time",
        "temperature_2m": "temperature_c"
    })
    df["weather_time"] = pd.to_datetime(df["weather_time"], utc=True)
    df["temperature_c"] = pd.to_numeric(df["temperature_c"], errors="coerce")
    df = df.dropna().drop_duplicates()
    df["temperature_f"] = (df["temperature_c"] * 9 / 5 + 32).round(2)
    df["city"] = place["name"]
    df["state"] = place["admin1"]

    if df.empty:
        st.error("No valid weather data returned.")
        st.stop()

    # Display the weather.
    st.write(f"Forecast for {place['name']}, {place['admin1']}")
    st.dataframe(df)
    st.line_chart(df.set_index("weather_time")["temperature_c"])

    # Save the weather to PostgreSQL.
    connection = URL.create(
        "postgresql+psycopg2",
        username="postgres",
        password=password,
        host="localhost",
        port=5433,
        database="weather_db"
    )
    engine = create_engine(connection)

    try:
        with engine.begin() as database:
            df.to_sql("weather_ui", database, if_exists="replace", index=False)
        st.success(f"Saved {len(df)} records to PostgreSQL!")
    except Exception:
        st.error("Could not save. Check your database password and server.")
    finally:
        engine.dispose()

st.caption("Weather: Open-Meteo. Times: UTC. Each save replaces weather_ui.")

# python -m streamlit run weather_app.py code to get ui