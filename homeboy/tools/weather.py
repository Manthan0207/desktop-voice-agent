"""Weather from Open-Meteo: free, no key needed.

We fetch the facts (now, today and the next two days) and hand them to the LLM,
which picks out what the user asked about and says it in a sentence.
"""
from datetime import date, datetime, timedelta, timezone

import requests

from homeboy import config
from homeboy.tools.base import Result, log

PLACES_URL = "https://geocoding-api.open-meteo.com/v1/search"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"

# Open-Meteo describes the weather with a number. What each number means:
WEATHER_WORDS = {
    0: "clear sky", 1: "mostly clear", 2: "partly cloudy", 3: "cloudy",
    45: "foggy", 48: "foggy",
    51: "light drizzle", 53: "drizzle", 55: "heavy drizzle",
    56: "freezing drizzle", 57: "freezing drizzle",
    61: "light rain", 63: "rain", 65: "heavy rain",
    66: "freezing rain", 67: "freezing rain",
    71: "light snow", 73: "snow", 75: "heavy snow", 77: "snow grains",
    80: "light showers", 81: "showers", 82: "heavy showers",
    85: "snow showers", 86: "heavy snow showers",
    95: "thunderstorms", 96: "thunderstorms with hail", 99: "thunderstorms with hail",
}


def _find_place(city: str) -> dict | None:
    """Look up a city's name, country and position. None if there's no such place."""
    found = requests.get(PLACES_URL, params={"name": city, "count": 1}, timeout=10).json()
    places = found.get("results") or []
    return places[0] if places else None


def weather(city: str = "") -> Result:
    """Get the weather for a city (or HOME_CITY if none was said)."""
    city = city or config.HOME_CITY
    if not city:
        return Result(say="Which city? Say something like: weather in Mumbai.")

    try:
        place = _find_place(city)
        if place is None:
            return Result(say=f"I couldn't find a place called {city}.")

        forecast = requests.get(FORECAST_URL, timeout=10, params={
            "latitude": place["latitude"],
            "longitude": place["longitude"],
            "current": "temperature_2m,weather_code,relative_humidity_2m",
            "daily": "temperature_2m_max,temperature_2m_min,precipitation_probability_max,weather_code",
            "forecast_days": 4,  # one extra, in case the forecast still starts at yesterday
            "timezone": "auto",
        }).json()
    except (requests.RequestException, ValueError) as error:
        log.warning("weather lookup failed: %s", type(error).__name__)
        return Result(say="Sorry, I couldn't get the weather right now.")

    # Short and plain, so the LLM can't misread it. "degrees" instead of "°C",
    # because the voice reads words more reliably than symbols.
    now = forecast["current"]
    lines = [
        f"Place: {place['name']}, {place.get('country', '')}.",
        f"Right now: {round(now['temperature_2m'])} degrees, {WEATHER_WORDS.get(now['weather_code'], 'unknown')}, "
        f"humidity {now['relative_humidity_2m']} percent.",
    ]
    # Work out "today" from the place's own clock, not from the forecast: just
    # after midnight the forecast can still start at yesterday.
    place_today = (datetime.now(timezone.utc) + timedelta(seconds=forecast["utc_offset_seconds"])).date()
    names = {place_today: "Today", place_today + timedelta(days=1): "Tomorrow",
             place_today + timedelta(days=2): "Day after tomorrow"}

    daily = forecast["daily"]
    for i, day in enumerate(daily["time"]):
        day = date.fromisoformat(day)
        if day not in names:
            continue  # yesterday, or too far ahead
        name, weekday = names[day], day.strftime("%A")
        lines.append(
            f"{name} ({weekday}): {round(daily['temperature_2m_min'][i])} to "
            f"{round(daily['temperature_2m_max'][i])} degrees, {WEATHER_WORDS.get(daily['weather_code'][i], 'unknown')}, "
            f"{daily['precipitation_probability_max'][i]} percent chance of rain."
        )
    return Result(facts="\n".join(lines))
