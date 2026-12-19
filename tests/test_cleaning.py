import numpy as np
import pandas as pd
import pytest

from flight_delay import cleaning


def flights(**cols):
    """A small flights frame; columns not given get harmless defaults."""
    n = len(next(iter(cols.values())))
    base = {
        "YEAR": [2015] * n, "MONTH": [1] * n, "DAY": [1] * n, "SCHEDULED_DEPARTURE": [900] * n,
        "ARRIVAL_DELAY": [0.0] * n, "CANCELLED": [0] * n, "DIVERTED": [0] * n,
    }
    base.update(cols)
    return pd.DataFrame(base)


def test_time_features_split_hhmm():
    df = cleaning.add_time_features(flights(SCHEDULED_DEPARTURE=[5, 1530, 2359], DAY=[1, 2, 3]))
    assert df["SCHED_DEP_HOUR"].tolist() == [0, 15, 23]
    assert df["SCHED_DEP_DT"].tolist() == [
        pd.Timestamp("2015-01-01 00:05"), pd.Timestamp("2015-01-02 15:30"), pd.Timestamp("2015-01-03 23:59")]


def test_status_and_delay_flag():
    df = cleaning.add_status_columns(flights(
        ARRIVAL_DELAY=[14.0, 15.0, np.nan, np.nan],
        CANCELLED=[0, 0, 1, 0],
        DIVERTED=[0, 0, 0, 1],
    ))
    assert df["FLIGHT_STATUS"].tolist() == ["normal", "normal", "cancelled", "diverted"]
    flag = df["IS_DELAYED_15"]
    assert flag.iloc[0] == False and flag.iloc[1] == True  # noqa: E712
    assert flag.iloc[2:].isna().all(), "flights that never arrived have no delay flag"


def _code_frame():
    """September uses IATA codes, October uses numeric IDs for the same schedule.

    Flight 10 goes AAA->BBB at 08:00 and flight 10 also returns BBB->AAA at 18:00 on the
    same distance: matching without the departure time would vote AAA for both IDs.
    """
    rows = []
    for month, a, b in [(9, "AAA", "BBB"), (10, "100", "200")]:
        for _ in range(3):
            rows.append((month, "XX", 10, 800, 500, a, b))
            rows.append((month, "XX", 10, 1800, 500, b, a))
    # A code needs at least two distinct matching schedules (min_votes=2).
    for number, dep in [(20, 900), (21, 1300)]:
        rows.append((9, "XX", number, dep, 300, "CCC", "AAA"))
        rows.append((10, "XX", number, dep, 300, "300", "100"))
    return pd.DataFrame(rows, columns=["MONTH", "AIRLINE", "FLIGHT_NUMBER", "SCHEDULED_DEPARTURE",
                                       "DISTANCE", "ORIGIN_AIRPORT", "DESTINATION_AIRPORT"])


def test_airport_code_map_recovers_ids_one_to_one():
    code_map = cleaning.build_airport_code_map(_code_frame(), {"AAA", "BBB", "CCC"})
    mapping = dict(zip(code_map["code"], code_map["iata"]))
    assert mapping == {"100": "AAA", "200": "BBB", "300": "CCC"}
    assert code_map["iata"].is_unique


def test_airport_code_map_skips_codes_without_support():
    df = _code_frame()
    df.loc[len(df)] = (10, "YY", 99, 700, 999, "999", "100")  # no matching flight elsewhere
    code_map = cleaning.build_airport_code_map(df, {"AAA", "BBB", "CCC"})
    assert "999" not in set(code_map["code"])


def test_recover_airport_codes_replaces_and_flags():
    df = _code_frame()
    code_map = cleaning.build_airport_code_map(df, {"AAA", "BBB", "CCC"})
    out = cleaning.recover_airport_codes(df, code_map)
    assert set(out["ORIGIN_AIRPORT"]) == {"AAA", "BBB", "CCC"}
    assert out["AIRPORT_CODE_RECOVERED"].tolist() == (df["MONTH"] == 10).tolist()
    check = cleaning.route_distance_agreement(out)
    assert check["share_agreeing"] == 1.0


def test_attach_airports_keeps_rows_and_flags_unknown():
    airports = pd.DataFrame({"IATA_CODE": ["AAA"], "AIRPORT": ["A field"], "CITY": ["A"],
                             "STATE": ["AA"], "COUNTRY": ["USA"], "LATITUDE": [1.0], "LONGITUDE": [2.0]})
    df = pd.DataFrame({"ORIGIN_AIRPORT": ["AAA", "ZZZ"], "DESTINATION_AIRPORT": ["ZZZ", "AAA"]})
    out = cleaning.attach_airports(df, airports)
    assert len(out) == 2
    assert out["ORIGIN_KNOWN"].tolist() == [True, False]
    assert out["DEST_AIRPORT_NAME"].tolist()[1] == "A field"


def test_attach_airlines_rejects_duplicate_codes():
    airlines = pd.DataFrame({"IATA_CODE": ["AA", "AA"], "AIRLINE": ["One", "Two"]})
    with pytest.raises(pd.errors.MergeError):
        cleaning.attach_airlines(pd.DataFrame({"AIRLINE": ["AA"]}), airlines)
