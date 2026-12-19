"""Charts saved to results/. One shared style so every figure reads as one set."""

from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd

from . import config

SURFACE = "#ffffff"
TEXT = "#191919"
TEXT_2 = "#666666"
GRID = "#e6e6e6"
# Categorical slots in fixed order (validated for colour-vision deficiency as adjacent pairs).
SERIES = ["#257de0", "#f47230", "#00b894", "#f2a600"]
MAIN = SERIES[0]

plt.rcParams.update({
    "figure.facecolor": SURFACE,
    "axes.facecolor": SURFACE,
    "axes.edgecolor": GRID,
    "axes.labelcolor": TEXT_2,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "axes.grid": True,
    "grid.color": GRID,
    "grid.linewidth": 0.8,
    "axes.axisbelow": True,
    "xtick.color": TEXT_2,
    "ytick.color": TEXT_2,
    "text.color": TEXT,
    "font.size": 10,
    "legend.frameon": False,
})


def _titles(fig: plt.Figure, title: str, subtitle: str) -> None:
    fig.text(0.012, 0.975, title, fontsize=13, fontweight="bold", color=TEXT, va="top")
    fig.text(0.012, 0.915, subtitle, fontsize=9.5, color=TEXT_2, va="top")


def _reference_line(ax: plt.Axes, value: float, label: str, horizontal: bool) -> None:
    style = dict(color=TEXT_2, linewidth=1.2, linestyle=(0, (5, 3)), zorder=3)
    if horizontal:
        ax.axhline(value, **style)
        ax.text(ax.get_xlim()[1], value, f" {label}", color=TEXT_2, fontsize=8.5,
                va="center", ha="left")
    else:
        ax.axvline(value, **style)
        ax.text(value, ax.get_ylim()[1], label, color=TEXT_2, fontsize=8.5,
                va="bottom", ha="center")


def _save(fig: plt.Figure, path: Path | None, top: float = 0.84) -> plt.Figure:
    fig.tight_layout(rect=(0, 0, 1, top))
    if path is not None:
        path.parent.mkdir(parents=True, exist_ok=True)
        fig.savefig(path, dpi=150, facecolor=SURFACE)
    return fig


def _hbar(ax: plt.Axes, labels: list[str], values: pd.Series, fmt: str = "{:.1f}%") -> None:
    ax.barh(labels, values, height=0.55, color=MAIN, zorder=2)
    for y, v in enumerate(values):
        ax.text(v, y, " " + fmt.format(v), va="center", ha="left", fontsize=8.5, color=TEXT, zorder=4,
                bbox=dict(facecolor=SURFACE, edgecolor="none", pad=0.6))
    ax.grid(axis="y", visible=False)
    ax.tick_params(axis="y", length=0, labelcolor=TEXT)
    ax.set_xlim(0, values.max() * 1.15)


def plot_delay_by_month(monthly: pd.DataFrame, overall_pct: float, path: Path | None = None) -> plt.Figure:
    fig, ax = plt.subplots(figsize=(9, 4.6))
    ax.plot(monthly.index, monthly["delayed_pct"], color=MAIN, linewidth=2,
            marker="o", markersize=6, markeredgecolor=SURFACE, markeredgewidth=1.5, zorder=4)
    ax.set_xticks(range(1, 13), config.MONTH_LABELS)
    ax.set_ylim(0, monthly["delayed_pct"].max() * 1.2)
    ax.set_ylabel("Flights arriving 15+ min late (%)")
    ax.grid(axis="x", visible=False)
    winter_peak = monthly.loc[[1, 2, 12], "delayed_pct"].idxmax()
    for m in {monthly["delayed_pct"].idxmax(), winter_peak, monthly["delayed_pct"].idxmin()}:
        ax.annotate(f"{monthly.loc[m, 'delayed_pct']:.1f}%", (m, monthly.loc[m, "delayed_pct"]),
                    textcoords="offset points", xytext=(0, 9), ha="center", fontsize=8.5)
    _reference_line(ax, overall_pct, f"year {overall_pct:.1f}%", horizontal=True)
    _titles(fig, "Delays peak in winter and early summer and are lowest in September-October",
            "Share of flights arriving 15+ minutes late, by month, 2015")
    return _save(fig, path)


def plot_delay_by_airline(airline: pd.DataFrame, overall_pct: float, path: Path | None = None) -> plt.Figure:
    order = airline.sort_values("delayed_pct")
    fig, ax = plt.subplots(figsize=(9, 6))
    _hbar(ax, list(order.index), order["delayed_pct"])
    ax.set_xlabel("Flights arriving 15+ min late (%)")
    _reference_line(ax, overall_pct, f"all airlines {overall_pct:.1f}%", horizontal=False)
    _titles(fig, "Spirit and Frontier are late most often; Hawaiian, Alaska and Delta least",
            "Share of each airline's flights arriving 15+ minutes late, 2015")
    return _save(fig, path, top=0.88)


def plot_delay_by_cause(share: pd.Series, path: Path | None = None) -> plt.Figure:
    order = share.sort_values()
    fig, ax = plt.subplots(figsize=(8, 4))
    _hbar(ax, [config.CAUSE_LABELS[c] for c in order.index], order)
    ax.set_xlabel("Share of all reported delay minutes (%)")
    _titles(fig, "The biggest single cause of delay is a late incoming aircraft",
            "Reported delay minutes by cause, flights arriving 15+ minutes late, 2015")
    return _save(fig, path, top=0.85)


def plot_delay_by_airport(airports: pd.DataFrame, overall_pct: float, n: int = 12,
                          path: Path | None = None) -> plt.Figure:
    top = airports.head(n).iloc[::-1]
    short = top["name"].str.replace(r" (International )?Airport.*$", "", regex=True)
    labels = [f"{code}  {name}" for code, name in zip(top.index, short)]
    fig, ax = plt.subplots(figsize=(9, 5.5))
    _hbar(ax, labels, top["delayed_pct"])
    ax.set_xlabel("Departures leaving 15+ min late (%)")
    _reference_line(ax, overall_pct, f"all airports {overall_pct:.1f}%", horizontal=False)
    _titles(fig, f"The {n} large airports with the most late departures",
            "Share of departures leaving 15+ minutes late, airports with 20,000+ departures, 2015")
    return _save(fig, path, top=0.87)


def plot_delay_by_hour(hourly: pd.DataFrame, late_aircraft_share: pd.Series,
                       path: Path | None = None) -> plt.Figure:
    """Two panels on one hour axis: % delayed, and the late-aircraft share of delay minutes."""
    fig, (top, bottom) = plt.subplots(2, 1, figsize=(9, 6.6), sharex=True)
    for ax, series, label in [
        (top, hourly["delayed_pct"], "Flights arriving 15+ min late (%)"),
        (bottom, late_aircraft_share, "Delay minutes caused by a\nlate incoming aircraft (%)"),
    ]:
        ax.plot(series.index, series.values, color=MAIN, linewidth=2, marker="o", markersize=5,
                markeredgecolor=SURFACE, markeredgewidth=1.2, zorder=4)
        ax.set_ylim(0, series.max() * 1.25)
        ax.set_ylabel(label)
        ax.grid(axis="x", visible=False)
        for h in (series.idxmin(), series.idxmax()):
            ax.annotate(f"{series[h]:.0f}%", (h, series[h]), textcoords="offset points",
                        xytext=(0, 8), ha="center", fontsize=8.5)
    bottom.set_xticks(range(5, 24, 2), [f"{h:02d}:00" for h in range(5, 24, 2)])
    bottom.set_xlabel("Scheduled departure hour (local time)")
    _titles(fig, "Delays build up through the day as late aircraft pass them on",
            "Flights scheduled to depart 05:00-23:59; the few overnight departures are left out")
    return _save(fig, path, top=0.89)


def plot_cancellations_by_month(cancel: pd.DataFrame, path: Path | None = None) -> plt.Figure:
    # Security cancelled 22 flights all year: too small to see, so it is left out of the chart.
    order = ["Weather", "Airline", "Air system"]
    fig, ax = plt.subplots(figsize=(9, 4.6))
    bottom = pd.Series(0.0, index=cancel.index)
    for color, reason in zip(SERIES, order):
        ax.bar(cancel.index, cancel[reason], bottom=bottom, width=0.6, color=color,
               edgecolor=SURFACE, linewidth=1, label=reason, zorder=2)
        bottom += cancel[reason]
    for m, total in bottom.items():
        ax.text(m, total, f"{total:.1f}%", ha="center", va="bottom", fontsize=8.5)
    ax.set_xticks(range(1, 13), config.MONTH_LABELS)
    ax.set_ylabel("Scheduled flights cancelled (%)")
    ax.set_ylim(0, bottom.max() * 1.15)
    ax.grid(axis="x", visible=False)
    ax.legend(loc="upper right", ncols=3)
    _titles(fig, "In February nearly 1 in 20 flights was cancelled, mostly for weather",
            "Share of scheduled flights cancelled, by month and reason, 2015 (security: 22 flights, not shown)")
    return _save(fig, path)
