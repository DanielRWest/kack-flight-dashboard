"""Download NOAA's planetary K-index (Kp) and save it.

Kp measures how disturbed Earth's magnetic field is, from 0 (quiet) to 9
(extreme storm), in 3-hour periods. At Kp 5 and above (a NOAA "G1" geomagnetic
storm or stronger), GPS accuracy and HF radio can suffer. It's one number for
the whole planet, not per airport.

NOAA's file has about a week of past values (observed or estimated) and a
3-day forecast (predicted). This is a planning aid, not an official briefing.
On the dashboard it's information only: it never changes the GO/CAUTION/NO-GO
verdict.

Uses only Python's standard library. Run it with:
    python kp.py           (download if not done in the last 10 minutes)
    python kp.py --force   (download now)

If the download fails, the database is left as it was.
"""

import json
import sqlite3
import sys
import urllib.error
from datetime import datetime, timedelta

from load import DB_PATH, create_tables
from update import MIN_MINUTES_BETWEEN_CHECKS, download, should_check, utc_now

KP_URL = "https://services.swpc.noaa.gov/products/noaa-planetary-k-index-forecast.json"

# Kp 5 is the start of a geomagnetic storm (NOAA scale G1).
STORM_KP = 5

# Each Kp value covers a 3-hour period, starting at its time
PERIOD = timedelta(hours=3)

# NOAA's words for where each value came from.
KINDS = {"observed", "estimated", "predicted"}

# Times are stored as UTC text like "2026-12-11 12:00", the same as the other tables.
TIME_FORMAT = "%Y-%m-%d %H:%M"

# When NOAA was last asked, including failed tries, so a site that's down isn't
# asked again on every dashboard click. Kept in memory only.
_last_attempt = None


def parse_kp_response(text):
    """NOAA's answer as a list of dicts (time, kp, kind), oldest first.

    Periods with no Kp value are left out. Raises ValueError if the answer
    isn't usable (not JSON, empty, or a Kp outside 0 to 9).
    """
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        raise ValueError(f"NOAA didn't send data: {text.strip()[:200]}") from None
    if not isinstance(data, list) or not data:
        raise ValueError("NOAA sent no K-index values")
    periods = []
    try:
        for row in data:
            if row["kp"] is None:
                continue
            kp = float(row["kp"])
            if not 0 <= kp <= 9:
                raise ValueError(f"NOAA sent a Kp of {kp}, outside 0 to 9")
            kind = row["observed"] if row["observed"] in KINDS else "predicted"
            time = datetime.strptime(row["time_tag"][:16], "%Y-%m-%dT%H:%M")
            periods.append({"time": time.strftime(TIME_FORMAT), "kp": kp, "kind": kind})
    except (KeyError, TypeError) as problem:
        raise ValueError(f"NOAA's K-index is missing a part it needs ({problem})") from None
    if not periods:
        raise ValueError("NOAA sent no K-index values")
    return sorted(periods, key=lambda p: p["time"])


def save_kp(conn, periods, checked_at):
    """Save the periods. A period already saved is replaced, because NOAA turns
    predictions into measurements as time passes."""
    conn.executemany(
        "INSERT INTO kp_index (time, kp, kind, checked_at) VALUES (?, ?, ?, ?) "
        "ON CONFLICT (time) DO UPDATE SET kp = excluded.kp, kind = excluded.kind, "
        "checked_at = excluded.checked_at",
        [(p["time"], p["kp"], p["kind"], checked_at.strftime(TIME_FORMAT)) for p in periods])


def last_kp_check(conn):
    """When kp.py last downloaded the K-index, or None."""
    newest = conn.execute("SELECT MAX(checked_at) FROM kp_index").fetchone()[0]
    return None if newest is None else datetime.fromisoformat(newest)


def update_kp(conn, now=None, fetch=download, force=False):
    """Download NOAA's K-index and save it.

    fetch is the function that downloads a URL (tests pass a fake one).
    Returns a dict:
        status  "updated", "skipped" (checked too recently), or "failed"
        saved   how many periods were saved
        error   what went wrong, if status is "failed"
    """
    global _last_attempt
    now = now or utc_now()
    create_tables(conn)
    result = {"status": "skipped", "saved": 0, "error": None}
    tries = [t for t in (last_kp_check(conn), _last_attempt) if t is not None]
    if not should_check(max(tries, default=None), now, force):
        return result
    _last_attempt = now
    try:
        periods = parse_kp_response(fetch(KP_URL))
        save_kp(conn, periods, now)
        conn.commit()
        result.update(status="updated", saved=len(periods))
    except (urllib.error.URLError, TimeoutError, ValueError, UnicodeDecodeError) as problem:
        conn.rollback()
        message = str(problem)
        if isinstance(problem, urllib.error.HTTPError) and problem.code == 429:
            message = "NOAA says too many requests right now; try again in a few minutes"
        elif isinstance(problem, urllib.error.HTTPError) and problem.code >= 500:
            message = f"NOAA is having trouble (error {problem.code}); try again in a few minutes"
        result.update(status="failed", error=message)
    return result


def saved_kp(conn):
    """Every saved period as a list of dicts (time as a datetime, kp, kind), oldest first."""
    create_tables(conn)
    rows = conn.execute("SELECT time, kp, kind FROM kp_index ORDER BY time").fetchall()
    return [{"time": datetime.fromisoformat(time), "kp": kp, "kind": kind} for time, kp, kind in rows]


def kp_now(periods, now):
    """The Kp for the 3-hour period that includes now, or None if none."""
    for period in periods:
        start = period["time"]
        end = start + PERIOD
        if start <= now < end:
            return period["kp"]
    return None


def highest_kp_ahead(periods, now, hours=24):
    """The highest Kp of any period overlapping the next 'hours' hours
    (the current period included), or None if no saved period does."""
    window_end = now + timedelta(hours=hours)
    ahead = []
    for period in periods:
        if period["time"] < window_end and period["time"] + PERIOD > now:
            ahead.append(period["kp"])
    return max(ahead, default=None)


def main(force=False, db_path=DB_PATH, fetch=download):
    now = utc_now()
    conn = sqlite3.connect(db_path)
    try:
        result = update_kp(conn, now, fetch, force)
        if result["status"] == "updated":
            print(f"Downloaded NOAA's K-index ({result['saved']} periods).")
        elif result["status"] == "skipped":
            print(f"Downloaded less than {MIN_MINUTES_BETWEEN_CHECKS} minutes ago; "
                  "using the saved K-index (use --force to download now).")
        else:
            print(f"Couldn't download the K-index: {result['error']}")
            print("Your saved data is unchanged.")

        periods = saved_kp(conn)
        if not periods:
            print("No K-index saved yet.")
            return
        print(f"Saved: {periods[0]['time']:%Y-%m-%d %H:%M} to {periods[-1]['time']:%Y-%m-%d %H:%M} UTC.")
        print("Planning aid only, not an official briefing.")
    finally:
        conn.close()


if __name__ == "__main__":
    main(force="--force" in sys.argv[1:])
