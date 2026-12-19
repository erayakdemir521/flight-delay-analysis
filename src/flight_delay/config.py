"""Paths and constants shared by the cleaning, analysis and plotting code."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

RAW_DIR = ROOT / "data" / "raw"
PROCESSED_DIR = ROOT / "data" / "processed"
RESULTS_DIR = ROOT / "results"
TABLES_DIR = RESULTS_DIR / "tables"

FLIGHTS_CSV = RAW_DIR / "flights.csv"
AIRLINES_CSV = RAW_DIR / "airlines.csv"
AIRPORTS_CSV = RAW_DIR / "airports.csv"
CLEAN_PARQUET = PROCESSED_DIR / "flights_clean.parquet"

# A flight counts as delayed when it arrives this many minutes late or more.
# This is the US DOT definition, and the dataset only reports delay causes
# for flights at or above it.
DELAY_THRESHOLD_MIN = 15

CAUSE_LABELS = {
    "LATE_AIRCRAFT_DELAY": "Late aircraft",
    "AIRLINE_DELAY": "Airline",
    "AIR_SYSTEM_DELAY": "Air system",
    "WEATHER_DELAY": "Weather",
    "SECURITY_DELAY": "Security",
}
CAUSE_COLUMNS = list(CAUSE_LABELS)

CANCELLATION_REASONS = {
    "A": "Airline",
    "B": "Weather",
    "C": "Air system",
    "D": "Security",
}

MONTH_LABELS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun",
                "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
WEEKDAY_LABELS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
