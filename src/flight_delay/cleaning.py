"""Turn the raw DOT flight files into one analysis-ready table.

The steps follow notebooks/02_cleaning.ipynb, where each decision was
investigated. The one step the notebook did not have at first is
recover_airport_codes: in the raw file every October 2015 flight carries a
5-digit BTS airport ID instead of the 3-letter IATA code, so October could not
be joined to airports.csv. The IDs are recovered by matching October flights to
the same scheduled flight in the other months.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from . import config

AIRPORT_COLUMNS = ["ORIGIN_AIRPORT", "DESTINATION_AIRPORT"]

# Keys that identify "the same scheduled flight" across months. The strict key
# includes the departure time, which keeps an outbound flight from matching its
# return leg (same flight number and distance, opposite direction). The loose
# key is a second pass for the few airports whose schedule changed.
STRICT_KEY = ["AIRLINE", "FLIGHT_NUMBER", "SCHEDULED_DEPARTURE", "DISTANCE"]
LOOSE_KEY = ["AIRLINE", "FLIGHT_NUMBER", "DISTANCE"]


def load_raw_flights(path: Path = config.FLIGHTS_CSV) -> pd.DataFrame:
    """Read flights.csv with airport codes as strings (they mix letters and digits)."""
    return pd.read_csv(path, dtype={col: "string" for col in AIRPORT_COLUMNS})


def add_time_features(df: pd.DataFrame) -> pd.DataFrame:
    """Add DATE, SCHED_DEP_HOUR and SCHED_DEP_DT from the YEAR/MONTH/DAY and hhmm columns."""
    df = df.copy()
    df["DATE"] = pd.to_datetime(df[["YEAR", "MONTH", "DAY"]].rename(columns=str.lower))
    sd = df["SCHEDULED_DEPARTURE"]
    df["SCHED_DEP_HOUR"] = (sd // 100) % 24
    minutes = ((sd // 100) * 60 + sd % 100) % 1440
    df["SCHED_DEP_DT"] = df["DATE"] + pd.to_timedelta(minutes, unit="min")
    return df


def add_status_columns(df: pd.DataFrame) -> pd.DataFrame:
    """Add IS_DELAYED_15 (nullable: missing when the flight never arrived) and FLIGHT_STATUS."""
    df = df.copy()
    arr = df["ARRIVAL_DELAY"]
    df["IS_DELAYED_15"] = (arr >= config.DELAY_THRESHOLD_MIN).astype("boolean").mask(arr.isna())
    df["FLIGHT_STATUS"] = "normal"
    df.loc[df["DIVERTED"] == 1, "FLIGHT_STATUS"] = "diverted"
    df.loc[df["CANCELLED"] == 1, "FLIGHT_STATUS"] = "cancelled"
    return df


def _code_votes(unknown: pd.DataFrame, reference: pd.DataFrame, key: list[str],
                known_codes: set[str]) -> pd.DataFrame:
    """Count, for each unknown code, which known code sits in the same position of the same flight."""
    cols = key + AIRPORT_COLUMNS
    matched = unknown[cols].drop_duplicates().merge(
        reference[cols].drop_duplicates(), on=key, suffixes=("_num", "_iata"))
    votes = pd.concat([
        matched[[f"{c}_num", f"{c}_iata"]].set_axis(["code", "iata"], axis=1)
        for c in AIRPORT_COLUMNS
    ])
    votes = votes[~votes["code"].isin(known_codes)]
    counts = votes.value_counts().rename("votes").reset_index()
    counts["share"] = counts["votes"] / counts.groupby("code")["votes"].transform("sum")
    return counts.sort_values(["votes", "share"], ascending=False)


def build_airport_code_map(df: pd.DataFrame, known_codes: set[str], *,
                           min_share: float = 0.5, min_votes: int = 2) -> pd.DataFrame:
    """Map unknown airport codes to IATA codes by matching flights against other months.

    Returns one row per mapped code: code, iata, votes, share (the winning
    code's share of all votes) and method ("strict" or "loose"). The mapping
    is one-to-one; codes that cannot be mapped with enough support are left out.
    """
    unknown_rows = ~df["ORIGIN_AIRPORT"].isin(known_codes) | ~df["DESTINATION_AIRPORT"].isin(known_codes)
    unknown = df[unknown_rows]
    reference = df[~unknown_rows]

    chosen: list[pd.DataFrame] = []
    taken_codes: set[str] = set()
    taken_iata: set[str] = set()
    for method, key in [("strict", STRICT_KEY), ("loose", LOOSE_KEY)]:
        remaining = unknown[
            ~unknown["ORIGIN_AIRPORT"].isin(taken_codes | known_codes)
            | ~unknown["DESTINATION_AIRPORT"].isin(taken_codes | known_codes)
        ]
        counts = _code_votes(remaining, reference, key, known_codes)
        counts = counts[~counts["code"].isin(taken_codes) & ~counts["iata"].isin(taken_iata)]
        best = counts.drop_duplicates("code").drop_duplicates("iata")
        best = best[(best["share"] >= min_share) & (best["votes"] >= min_votes)]
        best = best.assign(method=method)
        chosen.append(best)
        taken_codes |= set(best["code"])
        taken_iata |= set(best["iata"])

    return pd.concat(chosen, ignore_index=True)[["code", "iata", "votes", "share", "method"]]


def recover_airport_codes(df: pd.DataFrame, code_map: pd.DataFrame) -> pd.DataFrame:
    """Replace mapped codes with IATA codes and flag the rows that were changed."""
    df = df.copy()
    lookup = dict(zip(code_map["code"], code_map["iata"]))
    recovered = df["ORIGIN_AIRPORT"].isin(lookup) | df["DESTINATION_AIRPORT"].isin(lookup)
    for col in AIRPORT_COLUMNS:
        df[col] = df[col].replace(lookup)
    df["AIRPORT_CODE_RECOVERED"] = recovered
    return df


def route_distance_agreement(df: pd.DataFrame, tolerance_miles: int = 5) -> pd.Series:
    """Check recovered codes: a route's distance should match the same route in other months.

    Returns the number of routes compared and the share whose median distance
    agrees within tolerance_miles.
    """
    flag = df["AIRPORT_CODE_RECOVERED"]
    route = AIRPORT_COLUMNS
    recovered = df[flag].groupby(route)["DISTANCE"].median()
    other = df[~flag].groupby(route)["DISTANCE"].median()
    both = pd.concat([recovered.rename("recovered"), other.rename("other")], axis=1, join="inner")
    agree = (both["recovered"] - both["other"]).abs() <= tolerance_miles
    return pd.Series({"routes_compared": len(both), "share_agreeing": agree.mean()})


def attach_airlines(df: pd.DataFrame, airlines: pd.DataFrame) -> pd.DataFrame:
    """Add AIRLINE_NAME from airlines.csv."""
    names = airlines.rename(columns={"IATA_CODE": "AIRLINE", "AIRLINE": "AIRLINE_NAME"})
    out = df.merge(names, on="AIRLINE", how="left", validate="many_to_one")
    assert len(out) == len(df)
    return out


def attach_airports(df: pd.DataFrame, airports: pd.DataFrame) -> pd.DataFrame:
    """Add name, city, state and coordinates for origin and destination airports."""
    codes = set(airports["IATA_CODE"])
    fields = {"AIRPORT": "AIRPORT_NAME", "CITY": "CITY", "STATE": "STATE",
              "COUNTRY": "COUNTRY", "LATITUDE": "LAT", "LONGITUDE": "LON"}
    origin = airports.rename(columns={"IATA_CODE": "ORIGIN_AIRPORT",
                                      **{k: f"ORIGIN_{v}" for k, v in fields.items()}})
    dest = airports.rename(columns={"IATA_CODE": "DESTINATION_AIRPORT",
                                    **{k: f"DEST_{v}" for k, v in fields.items()}})
    df = df.copy()
    df["ORIGIN_KNOWN"] = df["ORIGIN_AIRPORT"].isin(codes)
    df["DEST_KNOWN"] = df["DESTINATION_AIRPORT"].isin(codes)
    out = df.merge(origin, on="ORIGIN_AIRPORT", how="left", validate="many_to_one")
    out = out.merge(dest, on="DESTINATION_AIRPORT", how="left", validate="many_to_one")
    assert len(out) == len(df)
    return out


def validate_clean(df: pd.DataFrame) -> None:
    """Fail loudly if an invariant found during exploration no longer holds."""
    status = df["FLIGHT_STATUS"]
    assert status.isin(["normal", "cancelled", "diverted"]).all()
    # Arrival delay exists exactly for flights that landed where planned.
    assert (df["ARRIVAL_DELAY"].notna() == (status == "normal")).all()
    # Cancellation reason exists exactly for cancelled flights.
    assert (df["CANCELLATION_REASON"].notna() == (status == "cancelled")).all()
    # Delay causes are reported exactly for flights at or past the threshold.
    has_cause = df[config.CAUSE_COLUMNS].notna().any(axis=1)
    delayed = df["IS_DELAYED_15"].fillna(False).astype(bool)
    assert (has_cause == delayed).all()
    assert df["SCHED_DEP_HOUR"].between(0, 23).all()
    assert df["AIRLINE_NAME"].notna().all()


def build_clean_dataset(raw_dir: Path = config.RAW_DIR) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Run every cleaning step; return the clean table and the airport code map used."""
    flights = load_raw_flights(raw_dir / "flights.csv")
    airlines = pd.read_csv(raw_dir / "airlines.csv")
    airports = pd.read_csv(raw_dir / "airports.csv")

    df = add_time_features(flights)
    df = add_status_columns(df)
    df = attach_airlines(df, airlines)
    code_map = build_airport_code_map(df, set(airports["IATA_CODE"]))
    df = recover_airport_codes(df, code_map)
    df = attach_airports(df, airports)
    validate_clean(df)
    return df, code_map
