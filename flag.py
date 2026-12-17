"""Run the rules on every report in the database and save the results.

Reads the metars, airports, runways, and minimums tables (run load.py first),
then fills two tables:
    conditions  one row per report: flight category, best runway, crosswind, ...
    issues      one row per problem found, with a plain-English reason

Uses only Python's standard library. Run it with:
    python flag.py                        (station ACK; the only set of minimums)
    python flag.py ACK                    (name the station; KACK or ack also work)
    python flag.py ACK example_student    (name whose minimums to use)

Running it again is safe: it replaces the old results for that station and pilot.
"""

import sqlite3
import sys
from collections import Counter
from datetime import datetime

from load import DB_PATH, create_tables
from rules import (
    below_minimums,
    best_runway,
    crosswind_over_limit,
    flight_category,
    fog_outlook_message,
    fog_outlook_rates,
    fog_risk,
    gust_over_limit,
    is_night,
    lowest_ceiling,
    magnetic_to_true,
    visibility_minimum,
    wind_over_limit,
    wind_sector,
)
from summarize import DEFAULT_STATION, normalize_station


def report_category(report):
    """(ceiling_ft, flight category) for one report (a dict of metars columns)."""
    layers = [(report[f"skyc{i}"], report[f"skyl{i}"]) for i in range(1, 5)]
    ceiling = lowest_ceiling(layers)
    return ceiling, flight_category(ceiling, report["vsby"])


def describe_ceiling(ceiling_ft):
    """e.g. "ceiling 600 ft", or "no ceiling"."""
    return "no ceiling" if ceiling_ft is None else f"ceiling {ceiling_ft:,.0f} ft"


def evaluate_report(report, limits, runways_true, fog_rates, location=(None, None)):
    """Run every rule on one report. Doesn't touch the database.

    report:       dict of metars columns (station, valid, tmpf, sknt, ...)
    limits:       dict of minimums columns (ceiling_ft, vis_day_sm, max_wind_kt, ...);
                  a limit left blank (None) means that check is skipped
    runways_true: list of (runway, true heading) pairs
    fog_rates:    result of rules.fog_outlook_rates() for this station
    location:     the airport's (lat, lon), to tell day from night; (None, None)
                  if unknown, in which case the stricter visibility limit is used

    Returns (conditions, issues):
        conditions  dict of values for the conditions table
        issues      list of (rule, reason) pairs; empty means no issues
    """
    ceiling, category = report_category(report)
    vis = report["vsby"]
    wind, gust, direction = report["sknt"], report["gust"], report["drct"]
    issues = []

    # Flight category (not a pilot limit; MVFR and worse are worth knowing).
    if category in ("MVFR", "IFR", "LIFR"):
        if vis is None:
            vis_text = "visibility not reported"
        else:
            vis_text = f"visibility {vis:g} mi"
        issues.append(("flight_category", f"{category}: {describe_ceiling(ceiling)}, {vis_text}"))
    elif category is None:
        issues.append(("flight_category", "Flight category unknown: visibility missing"))

    # Ceiling and visibility minimums (daytime visibility for now).
    # Day or night (FAA civil twilight) decides which visibility limit applies.
    night = is_night(*location, datetime.fromisoformat(report["valid"]))
    min_ceiling = limits["ceiling_ft"]
    min_vis = visibility_minimum(limits["vis_day_sm"], limits["vis_night_sm"], night)
    which = {True: "night ", False: "day ", None: ""}[night]
    if min_ceiling is not None and min_vis is not None:
        below = below_minimums(ceiling, vis, min_ceiling, min_vis)
        if below is None:
            issues.append(("below_minimums", "Can't check my minimums: visibility missing"))
        elif below:
            parts = []
            if ceiling is not None and ceiling < min_ceiling:
                parts.append(f"ceiling {ceiling:,.0f} ft (my minimum {min_ceiling:,.0f} ft)")
            if vis is not None and vis < min_vis:
                stricter = "" if night is not None else ", the stricter of day and night"
                parts.append(f"visibility {vis:g} mi (my {which}minimum {min_vis:g} mi{stricter})")
            issues.append(("below_minimums", "Below my minimums: " + " and ".join(parts)))

    # Steady wind.
    max_wind = limits["max_wind_kt"]
    if max_wind is not None:
        over = wind_over_limit(wind, max_wind)
        if over is None:
            issues.append(("wind", "Can't check wind: wind speed missing"))
        elif over:
            issues.append(("wind", f"Wind {wind:.0f} kt over my {max_wind:.0f} kt limit"))

    # Gusts (no gust reported means no gusts).
    max_gust = limits["max_gust_kt"]
    if max_gust is not None and gust_over_limit(gust, max_gust):
        issues.append(("gust", f"Gusts {gust:.0f} kt over my {max_gust:.0f} kt limit"))

    # Crosswind on the best runway, gusts included.
    speed = None if wind is None else max(wind, gust or 0)
    best = None
    if direction is not None and speed and runways_true:
        best = best_runway(direction, speed, runways_true)
    max_cross = limits["max_crosswind_kt"]
    if max_cross is not None:
        over = crosswind_over_limit(direction, wind, gust, runways_true, max_cross)
        if over is None:
            missing = "no runways for this airport" if not runways_true else "wind speed missing"
            issues.append(("crosswind", f"Can't check crosswind: {missing}"))
        elif over and best is None:
            issues.append(("crosswind", f"Variable wind {speed:.0f} kt: direction unknown, so treated "
                                        f"as all crosswind (my limit {max_cross:.0f} kt)"))
        elif over:
            name, _, cross = best
            with_gusts = " (with gusts)" if gust and gust > wind else ""
            issues.append(("crosswind", f"Crosswind {cross:.1f} kt on runway {name}{with_gusts} "
                                        f"over my {max_cross:.0f} kt limit"))

    # Fog risk, with the historical chance from this station's past reports.
    level = fog_risk(report["tmpf"], report["dwpf"], category)
    message = fog_outlook_message(level, fog_rates, wind_sector(direction, wind))
    if message:
        issues.append(("fog_risk", message))

    conditions = {
        "station": report["station"],
        "valid": report["valid"],
        "category": category,
        "ceiling_ft": ceiling,
        "best_runway": best[0] if best else None,
        "headwind_kt": best[1] if best else None,
        "crosswind_kt": best[2] if best else None,
        "fog_risk": level,
        "light": {True: "night", False: "day", None: None}[night],
    }
    return conditions, issues


def load_limits(conn, pilot=None):
    """(name, limits dict) from the minimums table.

    If no name is given and there's only one set of minimums, that one is used.
    """
    cur = conn.cursor()
    cur.row_factory = sqlite3.Row
    rows = [dict(r) for r in cur.execute("SELECT * FROM minimums ORDER BY name")]
    names = [r["name"] for r in rows]
    if not rows:
        raise ValueError("No minimums found. Add a row to reference/minimums.csv and run load.py.")
    if pilot is None:
        if len(rows) == 1:
            return rows[0]["name"], rows[0]
        raise ValueError(f"Choose whose minimums to use: {', '.join(names)}")
    for row in rows:
        if row["name"] == pilot:
            return pilot, row
    raise ValueError(f"No minimums named '{pilot}'. Choose from: {', '.join(names)}")


def load_location(conn, station):
    """The airport's (lat, lon), or (None, None) if it isn't known."""
    row = conn.execute("SELECT lat, lon FROM airports WHERE station = ?", (station,)).fetchone()
    return (None, None) if row is None else row


def load_runways_true(conn, station):
    """The station's runway ends as (runway, true heading) pairs."""
    airport = conn.execute("SELECT mag_var_deg FROM airports WHERE station = ?", (station,)).fetchone()
    if airport is None:
        raise ValueError(f"No airport {station} found. Add it to reference/airports.csv and run load.py.")
    runways = conn.execute(
        "SELECT runway, heading_mag FROM runways WHERE station = ? ORDER BY runway", (station,))
    return [(name, magnetic_to_true(heading, airport[0])) for name, heading in runways]


def flag_reports(conn, station, pilot=None):
    """Run the rules on all of a station's reports and save conditions and issues.

    Returns (pilot, reports_checked, reports_with_issues, issue counts by rule).
    """
    create_tables(conn)
    pilot, limits = load_limits(conn, pilot)
    runways_true = load_runways_true(conn, station)
    location = load_location(conn, station)

    cur = conn.cursor()
    cur.row_factory = sqlite3.Row
    reports = [dict(r) for r in cur.execute(
        "SELECT * FROM metars WHERE station = ? ORDER BY valid", (station,))]

    # Fog history needs every report's category first.
    history = [(datetime.fromisoformat(r["valid"]), r["tmpf"], r["dwpf"], report_category(r)[1],
                wind_sector(r["drct"], r["sknt"]))
               for r in reports]
    fog_rates = fog_outlook_rates(history)

    conn.execute("DELETE FROM conditions WHERE station = ?", (station,))
    conn.execute("DELETE FROM issues WHERE station = ? AND pilot = ?", (station, pilot))
    by_rule = Counter()
    reports_with_issues = 0
    for report in reports:
        conditions, issues = evaluate_report(report, limits, runways_true, fog_rates, location)
        conn.execute(
            "INSERT INTO conditions (station, valid, category, ceiling_ft, best_runway, "
            "headwind_kt, crosswind_kt, fog_risk, light) VALUES (:station, :valid, :category, "
            ":ceiling_ft, :best_runway, :headwind_kt, :crosswind_kt, :fog_risk, :light)", conditions)
        for rule, reason in issues:
            conn.execute("INSERT INTO issues (station, valid, pilot, rule, reason) VALUES (?, ?, ?, ?, ?)",
                         (station, report["valid"], pilot, rule, reason))
            by_rule[rule] += 1
        reports_with_issues += bool(issues)
    conn.commit()
    return pilot, len(reports), reports_with_issues, by_rule


def main(station=DEFAULT_STATION, pilot=None, db_path=DB_PATH):
    station = normalize_station(station)
    conn = sqlite3.connect(db_path)
    try:
        pilot, checked, with_issues, by_rule = flag_reports(conn, station, pilot)
    except ValueError as problem:
        print(problem)
        return
    finally:
        conn.close()
    if checked == 0:
        print(f"No {station} reports in the database. Run: python load.py {station}")
        return
    print(f"Checked {checked:,} {station} reports against {pilot}'s minimums.")
    print(f"{with_issues:,} reports have at least one issue ({sum(by_rule.values()):,} issues in total):")
    for rule, count in by_rule.most_common():
        print(f"  {rule:<16} {count:>6,}")
    print(f"Saved to the conditions and issues tables in {db_path}.")


if __name__ == "__main__":
    # Optional station and pilot after the script name, e.g. "python flag.py ACK example_student".
    args = sys.argv[1:]
    main(args[0] if args else DEFAULT_STATION, args[1] if len(args) > 1 else None)
