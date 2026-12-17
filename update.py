"""Fetch new METAR reports from IEM, add them to the database, and re-run the rules.

Uses only Python's standard library. Run it with:
    python update.py                  (station ACK)
    python update.py ACK              (KACK or ack also work)
    python update.py ACK --force      (check IEM even if it checked in the last 10 minutes)

It asks IEM for everything from the day of the newest report in the database up
to now. Reports already in the database are skipped, so the overlap is harmless.
If the download fails, the database is left as it was.
"""

import csv
import io
import sqlite3
import sys
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone

from flag import flag_reports
from load import DB_PATH, create_tables, load_rows
from rules import describe_age, report_is_late
from summarize import DEFAULT_STATION, normalize_station

IEM_URL = "https://mesonet.agron.iastate.edu/cgi-bin/request/asos.py"

# Don't ask IEM more often than this (the station only reports about once an hour).
MIN_MINUTES_BETWEEN_CHECKS = 10

# With an empty database, fetch this much history.
FIRST_FETCH_DAYS = 365


def utc_now():
    """The current time in UTC, without a time zone attached (like the data)."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def iem_url(station, start, end):
    """The IEM download address for a station's reports from start to end (dates).

    The end date isn't included, so pass the day after the last day you want.
    Same settings as the README's download command.
    """
    return (f"{IEM_URL}?station={station}&data=all"
            f"&year1={start.year}&month1={start.month}&day1={start.day}"
            f"&year2={end.year}&month2={end.month}&day2={end.day}"
            "&tz=Etc/UTC&format=onlycomma&latlon=no&elev=no&missing=M&trace=T"
            "&direct=no&report_type=3&report_type=4")


def download(url, timeout=30):
    """Download a web address and return its text. Raises an error if it fails."""
    with urllib.request.urlopen(url, timeout=timeout) as response:
        return response.read().decode("utf-8")


def download_problem(problem, site):
    """A plain-English message for a failed download from site."""
    if isinstance(problem, urllib.error.HTTPError) and problem.code == 429:
        return f"{site} says too many requests right now; try again in a few minutes"
    if isinstance(problem, urllib.error.HTTPError) and problem.code >= 500:
        return f"{site} is having trouble (error {problem.code}); try again in a few minutes"
    return str(problem)


def newest_report_time(conn, station):
    """The time of the station's newest report in the database, or None."""
    newest = conn.execute("SELECT MAX(valid) FROM metars WHERE station = ?", (station,)).fetchone()[0]
    return None if newest is None else datetime.fromisoformat(newest)


def last_check_time(conn, station):
    """When update.py last asked IEM about this station, or None."""
    row = conn.execute("SELECT checked_at FROM update_log WHERE station = ?", (station,)).fetchone()
    return None if row is None else datetime.fromisoformat(row[0])


def should_check(last_check, now, force=False, min_minutes=MIN_MINUTES_BETWEEN_CHECKS):
    """True if it's time to ask IEM again (never checked, long enough ago, or forced)."""
    return force or last_check is None or now - last_check >= timedelta(minutes=min_minutes)


def update_station(conn, station, now=None, fetch=download, force=False):
    """Fetch and add any new reports for a station.

    fetch is the function that downloads a URL (tests pass a fake one).
    Returns a dict:
        status  "updated", "skipped" (checked too recently), or "failed"
        added   how many new reports were added
        newest  time of the newest report in the database afterwards (or None)
        error   what went wrong, if status is "failed"
    """
    now = now or utc_now()
    create_tables(conn)
    result = {"status": "skipped", "added": 0, "newest": newest_report_time(conn, station), "error": None}
    if not should_check(last_check_time(conn, station), now, force):
        return result

    newest = result["newest"]
    start = newest.date() if newest else (now - timedelta(days=FIRST_FETCH_DAYS)).date()
    end = now.date() + timedelta(days=1)
    try:
        text = fetch(iem_url(station, start, end))
        if not text.startswith("station,"):
            # IEM sends a plain-text message instead of data when something's wrong.
            raise ValueError(f"IEM didn't send data: {text.strip()[:200]}")
        added, _ = load_rows(conn, csv.DictReader(io.StringIO(text)))
        result.update(status="updated", added=added, newest=newest_report_time(conn, station))
        log = f"added {added} reports"
    except (urllib.error.URLError, TimeoutError, ValueError, UnicodeDecodeError) as problem:
        conn.rollback()
        message = download_problem(problem, "IEM")
        result.update(status="failed", error=message)
        log = f"failed: {message}"
    conn.execute("INSERT OR REPLACE INTO update_log (station, checked_at, result) VALUES (?, ?, ?)",
                 (station, now.strftime("%Y-%m-%d %H:%M"), log[:500]))
    conn.commit()
    return result


def main(station=DEFAULT_STATION, pilot=None, force=False, db_path=DB_PATH, fetch=download):
    station = normalize_station(station)
    now = utc_now()
    conn = sqlite3.connect(db_path)
    try:
        result = update_station(conn, station, now, fetch, force)
        if result["status"] == "updated":
            print(f"Checked IEM: added {result['added']} new {station} reports.")
        elif result["status"] == "skipped":
            print(f"Checked IEM less than {MIN_MINUTES_BETWEEN_CHECKS} minutes ago; "
                  f"not checking again yet (use --force to check now).")
        else:
            print(f"Couldn't update from IEM: {result['error']}")
            print("Your existing data is unchanged.")

        newest = result["newest"]
        if newest is None:
            print(f"No {station} reports in the database yet.")
            return
        age = describe_age(now - newest)
        print(f"Latest {station} report: {newest:%Y-%m-%d %H:%M} UTC ({age} ago).")
        if report_is_late(newest, now):
            print("WARNING: that report is late, so it may not show current conditions.")

        if result["added"]:
            try:
                pilot, checked, _, _ = flag_reports(conn, station, pilot)
                print(f"Re-ran the rules on {checked:,} reports using {pilot}'s minimums.")
            except ValueError as problem:
                print(f"Didn't re-run the rules: {problem}")
    finally:
        conn.close()


if __name__ == "__main__":
    # e.g. "python update.py ACK --force" or "python update.py ACK example_student"
    args = [a for a in sys.argv[1:] if a != "--force"]
    main(args[0] if args else DEFAULT_STATION,
         args[1] if len(args) > 1 else None,
         force="--force" in sys.argv[1:])
