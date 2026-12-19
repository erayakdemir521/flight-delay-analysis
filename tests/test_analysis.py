import numpy as np
import pandas as pd
import pytest

from flight_delay import analysis, config


@pytest.fixture
def df():
    nan = np.nan
    return pd.DataFrame({
        "MONTH":          [1, 1, 1, 1, 2, 2],
        "AIRLINE_NAME":   ["A", "A", "B", "B", "A", "B"],
        "FLIGHT_STATUS":  ["normal", "normal", "normal", "cancelled", "normal", "diverted"],
        "CANCELLED":      [0, 0, 0, 1, 0, 0],
        "CANCELLATION_REASON": [None, None, None, "B", None, None],
        "ARRIVAL_DELAY":  [-5.0, 30.0, 15.0, nan, 0.0, nan],
        "LATE_AIRCRAFT_DELAY": [nan, 20.0, 0.0, nan, nan, nan],
        "AIRLINE_DELAY":       [nan, 10.0, 15.0, nan, nan, nan],
        "AIR_SYSTEM_DELAY":    [nan, 0.0, 0.0, nan, nan, nan],
        "WEATHER_DELAY":       [nan, 0.0, 0.0, nan, nan, nan],
        "SECURITY_DELAY":      [nan, 0.0, 0.0, nan, nan, nan],
    })


def test_arrivals_only_keeps_landed_flights(df):
    arr = analysis.arrivals(df)
    assert len(arr) == 4
    assert arr["delayed"].tolist() == [False, True, True, False]


def test_delay_summary(df):
    monthly = analysis.delay_summary(df, "MONTH")
    assert monthly.loc[1, "flights"] == 3
    assert monthly.loc[1, "delayed_pct"] == pytest.approx(200 / 3)
    assert monthly.loc[1, "median_delay"] == 15.0
    assert monthly.loc[2, "delayed_pct"] == 0


def test_airline_summary_cancel_rate_uses_all_scheduled_flights(df):
    airline = analysis.airline_summary(df)
    assert airline.loc["B", "cancelled_pct"] == pytest.approx(100 / 3)
    assert airline.loc["B", "flights"] == 1  # only the landed flight counts for delay
    assert airline.index[0] == "B"  # sorted worst first


def test_cause_share_sums_to_100(df):
    share = analysis.cause_share(df)
    assert share.sum() == pytest.approx(100)
    assert share["AIRLINE_DELAY"] == pytest.approx(25 / 45 * 100)
    assert share.index[0] == "AIRLINE_DELAY"


def test_cause_share_by_group_rows_sum_to_100(df):
    by_airline = analysis.cause_share_by(df.fillna({c: 0 for c in config.CAUSE_COLUMNS}), "AIRLINE_NAME")
    assert by_airline.sum(axis=1).tolist() == pytest.approx([100, 100])


def test_cancellations_by_month(df):
    cancel = analysis.cancellations_by_month(df)
    assert list(cancel.columns) == list(config.CANCELLATION_REASONS.values())
    assert cancel.loc[1, "Weather"] == pytest.approx(25)
    assert cancel.loc[2].sum() == 0


def test_airport_departure_summary_excludes_cancelled_and_unknown():
    df = pd.DataFrame({
        "ORIGIN_AIRPORT": ["AAA", "AAA", "AAA", "123"],
        "ORIGIN_AIRPORT_NAME": ["A", "A", "A", None],
        "ORIGIN_KNOWN": [True, True, True, False],
        "FLIGHT_STATUS": ["normal", "diverted", "cancelled", "normal"],
        "DEPARTURE_DELAY": [20.0, 0.0, 50.0, 99.0],
    })
    out = analysis.airport_departure_summary(df, min_flights=1)
    assert out.index.tolist() == ["AAA"]
    assert out.loc["AAA", "flights"] == 2
    assert out.loc["AAA", "delayed_pct"] == 50
