"""What the dashboard (app.py) shows, worked out with plain functions.

Nothing here uses Streamlit, so it can all be tested with pytest.
"""

from datetime import datetime

from rules import describe_age, report_is_late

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
