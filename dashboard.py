"""What the dashboard (app.py) shows, worked out with plain functions.

Nothing here uses Streamlit, so it can all be tested with pytest.
"""

from datetime import datetime, timedelta

import pandas as pd

from rules import describe_age, report_is_late
from taf import change_times, describe_weather, forecast_at, worst_category

# Issues that mean "outside the limits": any of these makes the verdict NO-GO.
NO_GO_RULES = {"below_minimums", "wind", "gust", "crosswind"}

# Flight categories that are NO-GO for a VFR (e.g. student) pilot.
NO_GO_CATEGORIES = {"IFR", "LIFR"}


def is_missing_data(reason):
    """True for issues that mean a check couldn't be done (e.g. "Can't check wind: ...")."""
    return reason.startswith("Can't") or "unknown" in reason


def verdict(category, issues, late):
    """The headline: "UNKNOWN", "NO-GO", "CAUTION", or "GO".

    category: the report's flight category (or None)
    issues:   list of (rule, reason) pairs for the report
    late:     True if the report is too old to trust

    UNKNOWN  the report is late, so conditions may have changed
    NO-GO    IFR/LIFR, or a pilot limit is exceeded
    CAUTION  only softer issues: MVFR, fog risk, or a check couldn't be done
    GO       no issues at all
    """
    if late:
        return "UNKNOWN"
    exceeded = {rule for rule, reason in issues if not is_missing_data(reason)}
    if category in NO_GO_CATEGORIES or exceeded & NO_GO_RULES:
        return "NO-GO"
    if issues:
        return "CAUTION"
    return "GO"


def latest_status(conn, station, pilot, now):
    """Everything the status card needs about the station's newest report, or None.

    Returns a dict with: valid, age, late, verdict, category, best_runway,
    headwind_kt, crosswind_kt, metar, issues (list of (rule, reason)).
    """
    row = conn.execute(
        "SELECT m.valid, m.metar, c.category, c.best_runway, c.headwind_kt, c.crosswind_kt "
        "FROM metars m LEFT JOIN conditions c USING (station, valid) "
        "WHERE m.station = ? ORDER BY m.valid DESC LIMIT 1", (station,)).fetchone()
    if row is None:
        return None
    valid, metar, category, best_runway, headwind, crosswind = row
    issues = conn.execute(
        "SELECT rule, reason FROM issues WHERE station = ? AND valid = ? AND pilot = ? ORDER BY rowid",
        (station, valid, pilot)).fetchall()
    newest = datetime.fromisoformat(valid)
    late = report_is_late(newest, now)
    return {
        "valid": valid,
        "age": describe_age(now - newest),
        "late": late,
        "verdict": verdict(category, issues, late),
        "category": category,
        "best_runway": best_runway,
        "headwind_kt": headwind,
        "crosswind_kt": crosswind,
        "metar": metar,
        "issues": issues,
    }


def pilot_names(conn):
    """The names of all the sets of minimums, alphabetically."""
    return [r[0] for r in conn.execute("SELECT name FROM minimums ORDER BY name")]


def needs_flagging(conn, station, pilot):
    """True if the rules should be (re-)run: some reports have no results yet,
    or there are no results for this pilot's minimums."""
    reports = conn.execute("SELECT COUNT(*) FROM metars WHERE station = ?", (station,)).fetchone()[0]
    checked = conn.execute("SELECT COUNT(*) FROM conditions WHERE station = ?", (station,)).fetchone()[0]
    has_issues = conn.execute("SELECT 1 FROM issues WHERE station = ? AND pilot = ? LIMIT 1",
                              (station, pilot)).fetchone()
    return checked < reports or has_issues is None


def limits_are_placeholder(conn, pilot):
    """True if this set of minimums is marked as a placeholder in its notes."""
    row = conn.execute("SELECT notes FROM minimums WHERE name = ?", (pilot,)).fetchone()
    return row is not None and row[0] is not None and "placeholder" in row[0].lower()


def runways_are_approximate(conn, station):
    """True if any of the station's runway headings is marked approximate."""
    row = conn.execute("SELECT 1 FROM runways WHERE station = ? AND approximate = 1 LIMIT 1",
                       (station,)).fetchone()
    return row is not None


# --- Forecast section: the latest TAF ---


def taf_status(taf, now):
    """How old the TAF is and whether it has expired (no longer covers now)."""
    issued = datetime.fromisoformat(taf["issued"])
    return {
        "issued": taf["issued"],
        "age": describe_age(now - issued),
        "valid_to": taf["valid_to"],
        "expired": now >= datetime.fromisoformat(taf["valid_to"]),
    }


def forecast_periods(taf, now):
    """The TAF as table rows: one per stretch of time where nothing changes,
    leaving out stretches that have already ended.

    Category is the worst of the main forecast and any TEMPO/PROB/BECMG
    possibility ("Unknown" if it can't be told). "Might also be" lists those
    possibilities.
    """
    times = change_times(taf["blocks"])
    rows = []
    for start, end in zip(times, times[1:]):
        if end <= now:
            continue
        possibilities = forecast_at(taf["blocks"], start)
        if not possibilities:
            continue
        main, *extras = possibilities
        rows.append({
            "From (UTC)": f"{start:%a %d %H:%M}",
            "To (UTC)": f"{end:%a %d %H:%M}",
            "Category": worst_category(possibilities) or "Unknown",
            "Main forecast": describe_weather(main),
            "Might also be": "; ".join(f"{e['label']}: {e['category'] or 'unknown'}, {describe_weather(e)}"
                                       for e in extras),
        })
    return rows


# --- History section: issues table and flight category chart ---


# Friendly names for the issue rules, in the order shown.
RULE_LABELS = {
    "flight_category": "Flight category",
    "below_minimums": "Below minimums",
    "wind": "Wind",
    "gust": "Gusts",
    "crosswind": "Crosswind",
    "fog_risk": "Fog risk",
}

# Flight categories from best to worst; "Unknown" stands for a missing category.
CATEGORY_ORDER = ["VFR", "MVFR", "IFR", "LIFR"]

# Chart colors: the familiar aviation scheme, with LIFR as violet so it can't be
# confused with IFR red. Checked for color-blind separation, normal-vision
# separation, and contrast in both modes.
CATEGORY_COLORS = {
    "light": {"VFR": "#008a17", "MVFR": "#257de0", "IFR": "#ec4647", "LIFR": "#6a4ce2"},
    "dark": {"VFR": "#0aac23", "MVFR": "#338ced", "IFR": "#eb6263", "LIFR": "#9887ef"},
}


def report_date_range(conn, station):
    """(first date, last date) of the station's reports, or None if there are none."""
    first, last = conn.execute("SELECT MIN(valid), MAX(valid) FROM metars WHERE station = ?",
                               (station,)).fetchone()
    if first is None:
        return None
    return datetime.fromisoformat(first).date(), datetime.fromisoformat(last).date()


def _date_bounds(start, end):
    """SQL text bounds for reports from the start date through the end date (inclusive)."""
    return start.isoformat(), (end + timedelta(days=1)).isoformat()


def issues_frame(conn, station, pilot, start, end, rules=None, categories=None):
    """The issues table for the dashboard, newest first.

    start, end:  dates (inclusive)
    rules:       rule names to include (e.g. ["gust", "crosswind"]); None means all
    categories:  flight categories to include, "Unknown" for a missing one; None means all
    """
    low, high = _date_bounds(start, end)
    df = pd.read_sql_query(
        "SELECT i.valid, c.category, i.rule, i.reason FROM issues i "
        "LEFT JOIN conditions c USING (station, valid) "
        "WHERE i.station = ? AND i.pilot = ? AND i.valid >= ? AND i.valid < ? "
        "ORDER BY i.valid DESC, i.rowid",
        conn, params=(station, pilot, low, high))
    df["category"] = df["category"].fillna("Unknown")
    if rules is not None:
        df = df[df["rule"].isin(rules)]
    if categories is not None:
        df = df[df["category"].isin(categories)]
    df["rule"] = df["rule"].map(RULE_LABELS).fillna(df["rule"])
    df = df.rename(columns={"valid": "Time (UTC)", "category": "Category",
                            "rule": "Issue", "reason": "Reason"})
    return df.reset_index(drop=True)


def category_share_by_month(conn, station, start, end):
    """The share of each flight category in each month, for the chart.

    Shares (0 to 1) rather than counts, so months with missing reports still
    compare fairly. Reports with an unknown category are left out.
    Columns: month ("2025-09"), category, reports, share, order (0 = VFR).
    """
    low, high = _date_bounds(start, end)
    df = pd.read_sql_query(
        "SELECT substr(valid, 1, 7) AS month, category, COUNT(*) AS reports FROM conditions "
        "WHERE station = ? AND valid >= ? AND valid < ? AND category IS NOT NULL "
        "GROUP BY month, category ORDER BY month",
        conn, params=(station, low, high))
    df["share"] = df["reports"] / df.groupby("month")["reports"].transform("sum")
    df["order"] = df["category"].map(CATEGORY_ORDER.index)
    return df.sort_values(["month", "order"]).reset_index(drop=True)


# --- Chart labels inside the first (oldest) bar ---

# A label needs this many pixels of bar height: about 12 px of text plus a margin.
LABEL_MIN_PX = 22


def _relative_luminance(hex_color):
    """WCAG relative luminance of a "#rrggbb" color."""
    def channel(c):
        c = c / 255
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (int(hex_color.lstrip("#")[i:i + 2], 16) for i in (0, 2, 4))
    return 0.2126 * channel(r) + 0.7152 * channel(g) + 0.0722 * channel(b)


def contrast_ratio(color_a, color_b):
    """WCAG contrast ratio between two "#rrggbb" colors (1 to 21)."""
    high, low = sorted([_relative_luminance(color_a), _relative_luminance(color_b)], reverse=True)
    return (high + 0.05) / (low + 0.05)


def label_text_color(fill):
    """White or near-black, whichever is easier to read on the given fill color."""
    light, dark = "#ffffff", "#191919"
    return light if contrast_ratio(light, fill) >= contrast_ratio(dark, fill) else dark


def first_bar_labels(share, plot_height_px, min_px=LABEL_MIN_PX):
    """Labels for the oldest month's bar: one per section tall enough to fit it.

    share: the result of category_share_by_month()
    Returns rows for the first month with an extra "middle" column (the vertical
    center of each section, as a share from 0 to 1). Sections shorter than
    min_px pixels at plot_height_px are left out.
    """
    if share.empty:
        return share.assign(middle=[])
    first = share[share["month"] == share["month"].min()].copy()
    first["middle"] = first["share"].cumsum() - first["share"] / 2
    return first[first["share"] * plot_height_px >= min_px].reset_index(drop=True)
