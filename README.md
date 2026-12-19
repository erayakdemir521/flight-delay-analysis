# What makes US flights late? An analysis of 5.8 million flights

An analysis of every US domestic flight in 2015 (US DOT on-time performance data):
when flights are delayed, where, why, and how much that depends on the airline and the time of day.

**In 2015, 18.6% of flights that landed as planned arrived 15+ minutes late, and 1.5% of flights were cancelled.**
When you fly matters as much as who you fly with:

![Delay rate by hour of day](results/delay_by_hour.png)

## Key findings

| # | Finding | Evidence |
|---|---|---|
| 1 | **Time of day matters as much as the airline.** 7.3% of 05:00 departures arrive late; at 20:00 it is 26.3%. That 19-point spread is as wide as the gap between the best and worst airline, and nearly twice the gap between the best and worst month. | [delay_by_hour](results/tables/delay_by_hour.csv) |
| 2 | **Delays are contagious.** A late incoming aircraft is the largest cause of delay (39.8% of delay minutes). Its share grows from 4% in the first morning wave to 51% in the evening as one delay passes to the aircraft's next flights. | [delay_by_cause](results/tables/delay_by_cause.csv) |
| 3 | **The airline matters.** Spirit (29.7%) and Frontier (26.2%) are late most often. Hawaiian (11.3%), Alaska (13.0%) and Delta (13.6%) are the most punctual. American Eagle cancels 5.1% of its flights, 3x the average. | [delay_by_airline](results/tables/delay_by_airline.csv) |
| 4 | **Two seasonal peaks.** Delays peak in February (23.3%) and June (23.5%) and are lowest in September-October (12-13%). Cancellations are a winter problem: in February 4.8% of flights were cancelled, three quarters of them for weather. | [delay_by_month](results/tables/delay_by_month.csv), [cancellations](results/tables/cancellations_by_month.csv) |
| 5 | **The worst airports are mostly Southwest bases.** Four of the five large airports with the most late departures are BWI, MDW, DAL and HOU, where Southwest flies 74-94% of departures. | [delay_by_airport](results/tables/delay_by_airport.csv) |

Most flights are on time: 63.5% landed on time or early and the median arrival delay is -5 minutes.
When a flight is late, the median delay is 37 minutes; 2.0% of flights arrive 2+ hours late.

## Charts

| | |
|---|---|
| ![](results/delay_by_month.png) | ![](results/cancellations_by_month.png) |
| ![](results/delay_by_airline.png) | ![](results/delay_by_airport.png) |
| ![](results/delay_by_cause.png) | |

Each chart has a matching CSV in [results/tables/](results/tables/), and the headline numbers are in
[results/summary.json](results/summary.json).

## Data

[2015 Flight Delays and Cancellations](https://www.kaggle.com/datasets/usdot/flight-delays) (US DOT, Bureau of
Transportation Statistics), via Kaggle: `flights.csv` (5,819,079 flights, 31 columns), `airlines.csv`, `airports.csv`.
The files are too large for git: download them and put them in `data/raw/`.

### Data-quality issues found and fixed

- **October airport codes.** In the raw file every October flight (486,165 rows) uses a 5-digit BTS airport ID
  (e.g. `10397`) instead of the IATA code (`ATL`), so October could not be joined to `airports.csv`. The IDs are
  recovered by matching each October flight to the same scheduled flight (airline, flight number, scheduled departure,
  distance) in the other months and taking the majority vote. Including departure time stops an outbound flight
  from matching its return leg. 304 of 307 codes are recovered one-to-one. All 3,908 recovered routes have the
  same distance as in the other months (within 5 miles). The 3 codes that cannot be recovered cover 352 flights
  (0.006%) and are left out of the airport analysis.
- **Missing values are not errors.** Delay and time columns are empty exactly when the event never happened
  (no departure delay for cancelled flights, no arrival delay for cancelled or diverted flights). They are not filled;
  each analysis uses the flights for which the measure exists. The checks are in `cleaning.validate_clean`.
- **Delay causes** are reported only for flights arriving 15+ minutes late (exactly 1,063,439 flights), so cause
  shares describe late flights only.

## Definitions

- **Delayed** = arrived 15 or more minutes after schedule (the DOT definition).
- Arrival-delay figures use the 5,714,008 flights that landed where planned. Cancelled and diverted flights have
  no arrival delay.
- Airport figures use departure delay at the origin, for every flight that left the gate, at airports with
  20,000+ departures in the year (56 airports).
- Hour of day is the scheduled local departure hour. The chart starts at 05:00; overnight departures (<1% of
  flights) are in the table.

## Limitations

- One year (2015). The patterns are consistent and the samples are huge, but they show association, not cause.
  Airline differences partly reflect where each airline flies.
- DOT's *Weather* cause covers only extreme weather. Ordinary bad weather is reported under *Air system* (NAS), so
  weather's real share of delay is larger than 4.9%, by an amount this data cannot separate.

## Project structure

```
data/raw/                 input CSVs (not in git)
data/processed/           flights_clean.parquet (not in git)
notebooks/
  01_explore.ipynb        first look at the data, missing-value investigation
  02_cleaning.ipynb       cleaning decisions step by step, incl. the October code recovery
  03_analysis.ipynb       every analysis with charts and written conclusions (Turkish)
src/flight_delay/
  cleaning.py             raw CSV -> clean table (the steps from 02, as functions)
  analysis.py             aggregations behind every table and chart
  plots.py                the charts, in one shared style
  pipeline.py             rebuilds everything in results/ in one command
tests/                    pytest tests on small synthetic data
results/                  charts (PNG), tables (CSV), summary.json
```

## Reproduce

```bash
python -m venv venv
venv\Scripts\activate            # macOS/Linux: source venv/bin/activate
pip install -r requirements.txt
pip install -e .                 # makes src/flight_delay importable

python -m flight_delay.pipeline --rebuild   # raw CSV -> clean parquet -> results/ (~2 min)
pytest                                      # 14 tests
```

Without `--rebuild`, the pipeline reuses `data/processed/flights_clean.parquet` (and rebuilds it automatically if
it predates the October code fix). The notebooks run from `notebooks/` and import the same package.
