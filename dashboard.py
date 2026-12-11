"""What the dashboard (app.py) shows, worked out with plain functions.

Nothing here uses Streamlit, so it can all be tested with pytest.
"""

from datetime import datetime, timedelta, timezone
from fractions import Fraction
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import pandas as pd

from kp import STORM_KP, highest_kp_ahead, kp_now
from load import LIMITS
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
    headwind_kt, crosswind_kt, metar, issues (list of (rule, reason)), and the
    report's values: wind_dir, wind_kt, gust_kt, visibility_sm, ceiling_ft,
    temp_f, dewpoint_f, weather_codes, and light ("day", "night", or None).
    """
    row = conn.execute(
        "SELECT m.valid, m.metar, c.category, c.best_runway, c.headwind_kt, c.crosswind_kt, "
        "m.drct, m.sknt, m.gust, m.vsby, c.ceiling_ft, m.tmpf, m.dwpf, m.wxcodes, c.light "
        "FROM metars m LEFT JOIN conditions c USING (station, valid) "
        "WHERE m.station = ? ORDER BY m.valid DESC LIMIT 1", (station,)).fetchone()
    if row is None:
        return None
    valid, metar, category, best_runway, headwind, crosswind = row[:6]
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
        **dict(zip(["wind_dir", "wind_kt", "gust_kt", "visibility_sm", "ceiling_ft",
                    "temp_f", "dewpoint_f", "weather_codes", "light"], row[6:])),
    }


# --- Plain-English versions of a report's values, for the at-a-glance row ---


def describe_wind(direction, speed, gust):
    """e.g. "140° at 12 kt", "200° at 15 G25 kt", "Calm", "Variable at 5 kt", "Missing"."""
    if speed is None:
        return "Missing"
    if speed == 0:
        return "Calm"
    gusts = f" G{gust:.0f}" if gust else ""
    where = "Variable" if direction is None else f"{direction:03.0f}°"
    return f"{where} at {speed:.0f}{gusts} kt"


def describe_visibility(visibility_sm):
    """e.g. "9 mi", "1/2 mi", or "Missing". 10 is the most a report gives (10 or more)."""
    if visibility_sm is None:
        return "Missing"
    if visibility_sm >= 10:
        return "10+ mi"
    if visibility_sm < 1:
        return f"{Fraction(visibility_sm).limit_denominator(16)} mi"
    return f"{visibility_sm:g} mi"


def describe_ceiling(ceiling_ft):
    """e.g. "7,000 ft", or "None" when there's no broken or overcast layer."""
    return "None" if ceiling_ft is None else f"{ceiling_ft:,.0f} ft"


def describe_temperature(temp_f, dewpoint_f):
    """e.g. "53° / 51°F", with "?" for a missing value."""
    def show(value):
        return "?" if value is None else f"{value:.0f}°"
    return f"{show(temp_f)} / {show(dewpoint_f)}F"


# METAR weather codes in plain words.
WEATHER_INTENSITY = {"-": "light", "+": "heavy"}
WEATHER_DESCRIPTORS = {
    "MI": "shallow", "BC": "patches of", "PR": "partial", "DR": "drifting", "BL": "blowing",
    "SH": "showers of", "TS": "thunderstorm with", "FZ": "freezing",
}
# A descriptor written on its own, e.g. "TS" (thunderstorm, no rain mentioned).
DESCRIPTOR_ALONE = {"SH": "showers", "TS": "thunderstorm"}
WEATHER_PHENOMENA = {
    "DZ": "drizzle", "RA": "rain", "SN": "snow", "SG": "snow grains", "IC": "ice crystals",
    "PL": "ice pellets", "GR": "hail", "GS": "small hail", "UP": "unknown precipitation",
    "BR": "mist", "FG": "fog", "FU": "smoke", "VA": "volcanic ash", "DU": "dust",
    "SA": "sand", "HZ": "haze", "PY": "spray", "PO": "dust whirls", "SQ": "squalls",
    "FC": "funnel cloud", "SS": "sandstorm", "DS": "duststorm",
}


def describe_weather_code(code):
    """One METAR weather code in words, e.g. "-RA" -> "light rain",
    "+TSRA" -> "heavy thunderstorm with rain", "VCSH" -> "showers nearby".
    A code it doesn't know is returned as it is."""
    rest, words, nearby = code, [], False
    if rest[:1] in WEATHER_INTENSITY:
        words.append(WEATHER_INTENSITY[rest[0]])
        rest = rest[1:]
    if rest.startswith("VC"):
        nearby, rest = True, rest[2:]
    parts = [rest[i:i + 2] for i in range(0, len(rest), 2)]
    if not parts or any(p not in WEATHER_DESCRIPTORS and p not in WEATHER_PHENOMENA for p in parts):
        return code
    descriptors = [p for p in parts if p in WEATHER_DESCRIPTORS]
    phenomena = [WEATHER_PHENOMENA[p] for p in parts if p in WEATHER_PHENOMENA]
    if phenomena:
        words += [WEATHER_DESCRIPTORS[d] for d in descriptors] + [" and ".join(phenomena)]
    else:
        words += [DESCRIPTOR_ALONE.get(d, WEATHER_DESCRIPTORS[d]) for d in descriptors]
    return " ".join(words) + (" nearby" if nearby else "")


def describe_weather_codes(codes):
    """A report's weather codes in words, e.g. "-RA BR" -> "Light rain, mist".
    None if there's no weather."""
    if not codes or not codes.strip():
        return None
    text = ", ".join(describe_weather_code(code) for code in codes.split())
    return text[0].upper() + text[1:]


def airport_choices(conn):
    """The airports in the database as (station, name) pairs, by station ID."""
    return conn.execute("SELECT station, name FROM airports ORDER BY station").fetchall()


# --- Local time ---


def airport_zone(conn, station):
    """The airport's local time zone (from the airports table), or None if it's
    blank or not a real zone name, in which case times are shown in UTC only."""
    row = conn.execute("SELECT timezone FROM airports WHERE station = ?", (station,)).fetchone()
    if row is None or not row[0]:
        return None
    try:
        return ZoneInfo(row[0].strip())
    except (ZoneInfoNotFoundError, ValueError):
        return None


def to_local(utc_time, zone):
    """A UTC time (without a time zone, like the data) in the local zone."""
    return utc_time.replace(tzinfo=timezone.utc).astimezone(zone)


def clock(local_time):
    """e.g. "5:53 AM EST"."""
    hour = local_time.strftime("%I").lstrip("0")
    return f"{hour}:{local_time:%M %p %Z}"


def format_time(utc_time, zone):
    """e.g. "Mon Nov 30, 5:53 AM EST (10:53Z)", or "Mon Nov 30, 10:53 UTC" without a zone."""
    if zone is None:
        return f"{utc_time:%a %b} {utc_time.day}, {utc_time:%H:%M} UTC"
    local = to_local(utc_time, zone)
    return f"{local:%a %b} {local.day}, {clock(local)} ({utc_time:%H:%M}Z)"


def short_time(utc_time, zone):
    """Just the time of day, e.g. "5:53 AM EST", or "10:53 UTC" without a zone."""
    return f"{utc_time:%H:%M} UTC" if zone is None else clock(to_local(utc_time, zone))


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


def checks_turned_off(limits):
    """Names of the limits left blank, so those checks are skipped, e.g. ["Highest gust"].
    The ceiling and visibility check needs both a ceiling and a day visibility."""
    return [label for column, (label, _, _, _) in LIMITS.items() if limits.get(column) is None]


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


def space_weather(periods, now, hours=24):
    """The space weather line: Kp now and the highest in the next `hours` hours.

    periods is what kp.saved_kp() returns. Returns a dict:
        level    "storm" (Kp 5+ now or ahead), "ok", or "unknown" (nothing saved
                 covers now or the hours ahead)
        message  the sentence to show
    Information only: it never changes the GO/CAUTION/NO-GO verdict.
    """
    current = kp_now(periods, now)
    ahead = highest_kp_ahead(periods, now, hours)
    if current is None and ahead is None:
        return {"level": "unknown",
                "message": "Space weather unknown: no NOAA K-index saved for now."}
    now_text = "unknown now" if current is None else f"Kp {current:.1f} now"
    summary = f"{now_text}, up to {ahead:.1f} in the next {hours} h"
    if ahead >= STORM_KP:
        return {"level": "storm",
                "message": f"Geomagnetic storm possible ({summary}): GPS may be less accurate "
                           "and HF radio may fade."}
    return {"level": "ok", "message": f"Space weather: {summary}. No GPS or radio concern."}


def forecast_periods(taf, now, zone=None):
    """The TAF as table rows: one per stretch of time where nothing changes,
    leaving out stretches that have already ended. Times are local (with UTC)
    if a zone is given, otherwise UTC.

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
            "From": format_time(start, zone),
            "To": format_time(end, zone),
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


def issues_frame(conn, station, pilot, start, end, rules=None, categories=None, zone=None):
    """The issues table for the dashboard, newest first.

    With a zone, a "Local time" column comes first (real date-times, so sorting
    by it works), next to "Time (UTC)".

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
    if zone is not None:
        local = pd.to_datetime(df["Time (UTC)"]).dt.tz_localize("UTC").dt.tz_convert(zone.key)
        df.insert(0, "Local time", local)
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


# Streamlit's page background and text colors, for tinting table cells.
PAGE_COLORS = {
    "light": {"background": "#ffffff", "text": "#31333f"},
    "dark": {"background": "#0e1117", "text": "#fafafa"},
}

# How much of the category color goes into a table cell's background. Strong
# enough to see, light enough that normal text stays easy to read (worst case
# 7.4:1). Full-strength colors are only used behind large text (the badge).
CELL_TINT = 0.35


def mix(color, other, amount):
    """Blend two hex colors: amount 1 is all color, 0 is all other."""
    a = [int(color[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(other[i:i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(x * amount + y * (1 - amount)):02x}" for x, y in zip(a, b))


def category_cell_style(category, theme):
    """CSS for a table cell holding a flight category: a tint of its color.
    Unknown categories get no color."""
    colors = CATEGORY_COLORS[theme]
    if category not in colors:
        return ""
    page = PAGE_COLORS[theme]
    return f"background-color: {mix(colors[category], page['background'], CELL_TINT)}; color: {page['text']}"


def category_badge_html(category, theme):
    """A large colored badge for the status card, e.g. a green "VFR".
    Large bold text, so every category color is readable on it (3:1 or better).
    Unknown categories get a plain outlined badge."""
    colors = CATEGORY_COLORS[theme]
    style = ("display: inline-block; padding: 0.1em 0.6em; border-radius: 0.4em; "
             "font-size: 1.75rem; font-weight: 700; line-height: 1.4;")
    if category not in colors:
        return f'<span style="{style} border: 2px solid currentColor;">Unknown</span>'
    fill = colors[category]
    return f'<span style="{style} background-color: {fill}; color: {label_text_color(fill)};">{category}</span>'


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
