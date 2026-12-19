"""Aggregations behind every table and chart in results/.

Definitions (same as notebooks/03_analysis.ipynb):
- Arrival delay is measured on flights that landed where planned
  (FLIGHT_STATUS == "normal"); cancelled and diverted flights have no arrival delay.
- A flight is "delayed" when it arrives DELAY_THRESHOLD_MIN (15) minutes late or more.
- Airport departure delay uses every flight that left the gate (not cancelled).
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from . import config


def load_clean(columns: list[str] | None = None, path: Path = config.CLEAN_PARQUET) -> pd.DataFrame:
    """Read the cleaned parquet, optionally only some columns (the full file is ~5.8M rows)."""
    return pd.read_parquet(path, columns=columns)


def arrivals(df: pd.DataFrame) -> pd.DataFrame:
    """Flights that landed where planned, with a boolean `delayed` column."""
    landed = df[df["FLIGHT_STATUS"] == "normal"]
    return landed.assign(delayed=landed["ARRIVAL_DELAY"] >= config.DELAY_THRESHOLD_MIN)


def delay_summary(df: pd.DataFrame, by: str | list[str]) -> pd.DataFrame:
    """Flights, mean and median arrival delay (minutes) and % delayed per group."""
    out = arrivals(df).groupby(by).agg(
        flights=("delayed", "size"),
        mean_delay=("ARRIVAL_DELAY", "mean"),
        median_delay=("ARRIVAL_DELAY", "median"),
        delayed_pct=("delayed", "mean"),
    )
    out["delayed_pct"] *= 100
    return out


def airline_summary(df: pd.DataFrame) -> pd.DataFrame:
    """delay_summary by airline plus the % of its scheduled flights that were cancelled."""
    out = delay_summary(df, "AIRLINE_NAME")
    out["cancelled_pct"] = df.groupby("AIRLINE_NAME")["CANCELLED"].mean() * 100
    return out.sort_values("delayed_pct", ascending=False)


def cause_share(df: pd.DataFrame) -> pd.Series:
    """Share (%) of all reported delay minutes that each cause accounts for."""
    minutes = df[config.CAUSE_COLUMNS].sum()
    return (minutes / minutes.sum() * 100).sort_values(ascending=False)


def cause_share_by(df: pd.DataFrame, by: str) -> pd.DataFrame:
    """Share (%) of reported delay minutes per cause, within each group (rows sum to 100)."""
    minutes = df.groupby(by)[config.CAUSE_COLUMNS].sum()
    return minutes.div(minutes.sum(axis=1), axis=0) * 100


def airport_departure_summary(df: pd.DataFrame, min_flights: int = 20_000) -> pd.DataFrame:
    """Departure delay per origin airport with at least min_flights departures.

    Needs ORIGIN_AIRPORT, ORIGIN_AIRPORT_NAME, ORIGIN_KNOWN, FLIGHT_STATUS, DEPARTURE_DELAY.
    """
    dep = df[df["ORIGIN_KNOWN"] & (df["FLIGHT_STATUS"] != "cancelled")]
    dep = dep.assign(delayed=dep["DEPARTURE_DELAY"] >= config.DELAY_THRESHOLD_MIN)
    out = dep.groupby("ORIGIN_AIRPORT").agg(
        name=("ORIGIN_AIRPORT_NAME", "first"),
        flights=("delayed", "size"),
        median_dep_delay=("DEPARTURE_DELAY", "median"),
        delayed_pct=("delayed", "mean"),
    )
    out["delayed_pct"] *= 100
    return out[out["flights"] >= min_flights].sort_values("delayed_pct", ascending=False)


def cancellations_by_month(df: pd.DataFrame) -> pd.DataFrame:
    """% of each month's scheduled flights cancelled, split by cancellation reason."""
    scheduled = df.groupby("MONTH").size()
    cancelled = df[df["CANCELLED"] == 1]
    counts = pd.crosstab(cancelled["MONTH"], cancelled["CANCELLATION_REASON"])
    counts = counts.reindex(index=scheduled.index, columns=list(config.CANCELLATION_REASONS), fill_value=0)
    pct = counts.div(scheduled, axis=0) * 100
    return pct.rename(columns=config.CANCELLATION_REASONS)


def headline_numbers(df: pd.DataFrame) -> dict[str, float]:
    """The handful of numbers that summarise the year.

    Needs FLIGHT_STATUS, ARRIVAL_DELAY, CANCELLED and the cause columns.
    """
    arr = arrivals(df)
    delayed = arr[arr["delayed"]]
    causes = cause_share(df)
    return {
        "scheduled_flights": int(len(df)),
        "cancelled_pct": float(df["CANCELLED"].mean() * 100),
        "diverted_pct": float((df["FLIGHT_STATUS"] == "diverted").mean() * 100),
        "landed_flights": int(len(arr)),
        "delayed_pct": float(arr["delayed"].mean() * 100),
        "median_arrival_delay_min": float(arr["ARRIVAL_DELAY"].median()),
        "on_time_or_early_pct": float((arr["ARRIVAL_DELAY"] <= 0).mean() * 100),
        "mean_delay_when_delayed_min": float(delayed["ARRIVAL_DELAY"].mean()),
        "median_delay_when_delayed_min": float(delayed["ARRIVAL_DELAY"].median()),
        "delayed_2h_plus_pct": float((arr["ARRIVAL_DELAY"] >= 120).mean() * 100),
        "late_aircraft_minutes_pct": float(causes["LATE_AIRCRAFT_DELAY"]),
        "weather_minutes_pct": float(causes["WEATHER_DELAY"]),
        "total_delay_hours": float(df[config.CAUSE_COLUMNS].sum().sum() / 60),
    }
