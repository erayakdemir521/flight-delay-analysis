"""Rebuild every result from the raw data.

    python -m flight_delay.pipeline            # reuse data/processed if it is current
    python -m flight_delay.pipeline --rebuild  # always re-run cleaning from data/raw
"""

from __future__ import annotations

import argparse
import json
import time

import matplotlib

matplotlib.use("Agg")  # write files only, never open a window

import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

from . import analysis, cleaning, config, plots  # noqa: E402

# The operating day starts at 05:00; the few overnight departures (00:00-04:59,
# under 1% of flights) are kept in the table but left out of the hourly chart.
FIRST_HOUR = 5


def ensure_clean_dataset(rebuild: bool = False) -> None:
    """Write the clean parquet if it is missing, stale (no October code fix) or rebuild is asked."""
    path = config.CLEAN_PARQUET
    if path.exists() and not rebuild:
        import pyarrow.parquet as pq
        if "AIRPORT_CODE_RECOVERED" in pq.read_schema(path).names:
            return
        print("Clean data predates the October airport-code fix; rebuilding.")
    t = time.time()
    df, code_map = cleaning.build_clean_dataset()
    check = cleaning.route_distance_agreement(df)
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(path, index=False)
    config.TABLES_DIR.mkdir(parents=True, exist_ok=True)
    code_map.to_csv(config.TABLES_DIR / "october_airport_code_map.csv", index=False)
    print(f"Cleaned {len(df):,} flights in {time.time() - t:.0f}s; "
          f"recovered {len(code_map)} October airport codes "
          f"({check['share_agreeing']:.1%} of {int(check['routes_compared'])} routes match on distance).")


def run_analysis() -> dict:
    tables = config.TABLES_DIR
    tables.mkdir(parents=True, exist_ok=True)
    out = config.RESULTS_DIR

    df = analysis.load_clean([
        "MONTH", "DAY_OF_WEEK", "SCHED_DEP_HOUR", "AIRLINE_NAME", "FLIGHT_STATUS", "CANCELLED",
        "CANCELLATION_REASON", "ARRIVAL_DELAY", "DEPARTURE_DELAY", "ORIGIN_AIRPORT",
        "ORIGIN_AIRPORT_NAME", "ORIGIN_KNOWN", *config.CAUSE_COLUMNS,
    ])
    headline = analysis.headline_numbers(df)
    overall = headline["delayed_pct"]

    monthly = analysis.delay_summary(df, "MONTH")
    weekday = analysis.delay_summary(df, "DAY_OF_WEEK").set_axis(config.WEEKDAY_LABELS)
    airline = analysis.airline_summary(df)
    causes = analysis.cause_share(df)
    airports_all = analysis.airport_departure_summary(df, min_flights=1)
    airports = airports_all[airports_all["flights"] >= 20_000]
    dep_overall = float(
        (df.loc[df["FLIGHT_STATUS"] != "cancelled", "DEPARTURE_DELAY"] >= config.DELAY_THRESHOLD_MIN).mean() * 100)
    hourly_all = analysis.delay_summary(df, "SCHED_DEP_HOUR")
    cause_hour_all = analysis.cause_share_by(df, "SCHED_DEP_HOUR")
    hourly = hourly_all.loc[FIRST_HOUR:]
    cause_hour = cause_hour_all.loc[FIRST_HOUR:]
    cancel = analysis.cancellations_by_month(df)

    named = {
        "delay_by_month": monthly, "delay_by_weekday": weekday, "delay_by_airline": airline,
        "delay_by_airport": airports, "delay_by_hour": hourly_all.join(cause_hour_all),
        "cancellations_by_month": cancel,
    }
    for name, table in named.items():
        table.round(2).to_csv(tables / f"{name}.csv")
    causes.rename("share_of_delay_minutes_pct").round(2).to_csv(tables / "delay_by_cause.csv")

    figures = [
        plots.plot_delay_by_month(monthly, overall, out / "delay_by_month.png"),
        plots.plot_delay_by_airline(airline, overall, out / "delay_by_airline.png"),
        plots.plot_delay_by_cause(causes, out / "delay_by_cause.png"),
        plots.plot_delay_by_airport(airports, dep_overall, path=out / "delay_by_airport.png"),
        plots.plot_delay_by_hour(hourly, cause_hour["LATE_AIRCRAFT_DELAY"], out / "delay_by_hour.png"),
        plots.plot_cancellations_by_month(cancel, out / "cancellations_by_month.png"),
    ]
    for fig in figures:
        plt.close(fig)

    headline.update({
        "departures_delayed_pct": dep_overall,
        "best_hour": int(hourly["delayed_pct"].idxmin()),
        "best_hour_delayed_pct": float(hourly["delayed_pct"].min()),
        "worst_hour": int(hourly["delayed_pct"].idxmax()),
        "worst_hour_delayed_pct": float(hourly["delayed_pct"].max()),
        "worst_month": int(monthly["delayed_pct"].idxmax()),
        "best_month": int(monthly["delayed_pct"].idxmin()),
        "worst_airline": airline.index[0],
        "best_airline": airline.index[-1],
        "worst_airport": airports.index[0],
    })
    with open(out / "summary.json", "w", encoding="utf-8") as f:
        json.dump(headline, f, indent=2)
    return headline


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--rebuild", action="store_true", help="re-run cleaning from data/raw")
    args = parser.parse_args()
    ensure_clean_dataset(rebuild=args.rebuild)
    headline = run_analysis()
    print(pd.Series(headline).to_string())
    print(f"Charts and tables written to {config.RESULTS_DIR}")


if __name__ == "__main__":
    main()
