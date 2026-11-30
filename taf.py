"""Download TAF forecasts from aviationweather.gov, save them, and read them.

A TAF (Terminal Aerodrome Forecast) is an airport's forecast for the next 24 to
30 hours, split into time blocks. METARs (the metars table) say what happened;
TAFs say what's expected. This is a planning aid, not an official briefing.

Uses only Python's standard library. Run it with:
    python taf.py                 (station ACK)
    python taf.py ACK             (KACK or ack also work)
    python taf.py ACK --force     (download even if it did in the last 10 minutes)

If the download fails, the database is left as it was.

How a TAF's time blocks are read (forecast_at):
- The main forecast: the first block, then each "FM" (from) block, which
  replaces everything before it.
- TEMPO (temporary) and PROB30/PROB40 (chance of) blocks are "maybe" weather on
  top of the main forecast. Each one becomes its own possibility, so a check can
  look at every possibility and use the worst (leaning toward safety).
- BECMG (becoming): a gradual change. While it's changing, both the old and the
  new weather are possible. Once it's done, the new weather is the main forecast.
- Anything a TEMPO/PROB/BECMG block doesn't mention stays as in the main forecast.
"""

import json
import sqlite3
import sys
import urllib.error
from datetime import datetime, timezone
from fractions import Fraction

from load import DB_PATH, create_tables
from rules import CATEGORIES, flight_category, lowest_ceiling
from summarize import DEFAULT_STATION, icao_id, normalize_station
from update import MIN_MINUTES_BETWEEN_CHECKS, download, should_check, utc_now

TAF_URL = "https://aviationweather.gov/api/data/taf"

# Times are stored as UTC text like "2026-11-30 11:34", the same as the metars table.
TIME_FORMAT = "%Y-%m-%d %H:%M"

# Block types that are "maybe" weather on top of the main forecast.
TEMPORARY_CHANGES = {"TEMPO", "PROB"}

# When each station's TAF was last asked for, including failed tries, so a site
# that's down isn't asked again on every dashboard click. Kept in memory only
# (it's empty again when the program restarts); successful downloads are also
# remembered in the tafs table (checked_at).
_last_attempts = {}


def taf_url(station):
    """The aviationweather.gov address for a station's current TAF, as JSON."""
    return f"{TAF_URL}?ids={icao_id(station)}&format=json"


def epoch_to_utc(seconds):
    """aviationweather.gov's times (seconds since 1970) as a UTC datetime, like the data."""
    return datetime.fromtimestamp(seconds, timezone.utc).replace(tzinfo=None)


def iso_to_text(text):
    """A time like "2026-11-30T11:34:00.000Z" as "2026-11-30 11:34"."""
    return datetime.strptime(text[:16], "%Y-%m-%dT%H:%M").strftime(TIME_FORMAT)


def parse_taf_response(text, station):
    """The newest TAF in aviationweather.gov's answer, ready to save.

    Returns a dict with station, issued, valid_from, valid_to, raw_taf, and
    blocks (the decoded time blocks). Raises ValueError if there's no usable TAF.
    """
    if not text.strip():
        raise ValueError(f"aviationweather.gov has no TAF for {station} right now")
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        raise ValueError(f"aviationweather.gov didn't send data: {text.strip()[:200]}") from None
    if not isinstance(data, list) or not data:
        raise ValueError(f"aviationweather.gov has no TAF for {station} right now")
    try:
        taf = max(data, key=lambda t: t["issueTime"])
        if not taf["fcsts"]:
            raise ValueError(f"The {station} TAF has no forecast blocks")
        return {
            "station": station,
            "issued": iso_to_text(taf["issueTime"]),
            "valid_from": epoch_to_utc(taf["validTimeFrom"]).strftime(TIME_FORMAT),
            "valid_to": epoch_to_utc(taf["validTimeTo"]).strftime(TIME_FORMAT),
            "raw_taf": taf["rawTAF"],
            "blocks": taf["fcsts"],
        }
    except (KeyError, TypeError) as problem:
        raise ValueError(f"The {station} TAF is missing a part it needs ({problem})") from None


def save_taf(conn, taf, checked_at):
    """Add a TAF to the tafs table, or just note when it was checked if it's
    already there. Returns True if it was new."""
    new = conn.execute("SELECT 1 FROM tafs WHERE station = ? AND issued = ?",
                       (taf["station"], taf["issued"])).fetchone() is None
    conn.execute(
        "INSERT INTO tafs (station, issued, valid_from, valid_to, raw_taf, blocks, checked_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?) "
        "ON CONFLICT (station, issued) DO UPDATE SET checked_at = excluded.checked_at",
        (taf["station"], taf["issued"], taf["valid_from"], taf["valid_to"],
         taf["raw_taf"], json.dumps(taf["blocks"]), checked_at.strftime(TIME_FORMAT)))
    return new


def last_taf_check(conn, station):
    """When taf.py last downloaded a TAF for this station, or None."""
    newest = conn.execute("SELECT MAX(checked_at) FROM tafs WHERE station = ?", (station,)).fetchone()[0]
    return None if newest is None else datetime.fromisoformat(newest)


def update_taf(conn, station, now=None, fetch=download, force=False):
    """Download the station's current TAF and save it.

    fetch is the function that downloads a URL (tests pass a fake one).
    Returns a dict:
        status  "updated", "skipped" (checked too recently), or "failed"
        new     True if this TAF wasn't saved before
        error   what went wrong, if status is "failed"
    """
    now = now or utc_now()
    create_tables(conn)
    result = {"status": "skipped", "new": False, "error": None}
    tries = [t for t in (last_taf_check(conn, station), _last_attempts.get(station)) if t is not None]
    if not should_check(max(tries, default=None), now, force):
        return result
    _last_attempts[station] = now
    try:
        taf = parse_taf_response(fetch(taf_url(station)), station)
        result.update(status="updated", new=save_taf(conn, taf, now))
        conn.commit()
    except (urllib.error.URLError, TimeoutError, ValueError, UnicodeDecodeError) as problem:
        conn.rollback()
        message = str(problem)
        if isinstance(problem, urllib.error.HTTPError) and problem.code == 429:
            message = "aviationweather.gov says too many requests right now; try again in a few minutes"
        elif isinstance(problem, urllib.error.HTTPError) and problem.code >= 500:
            message = f"aviationweather.gov is having trouble (error {problem.code}); try again in a few minutes"
        result.update(status="failed", error=message)
    return result


def latest_taf(conn, station):
    """The station's newest saved TAF as a dict (blocks decoded), or None."""
    row = conn.execute(
        "SELECT station, issued, valid_from, valid_to, raw_taf, blocks FROM tafs "
        "WHERE station = ? ORDER BY issued DESC LIMIT 1", (station,)).fetchone()
    if row is None:
        return None
    keys = ["station", "issued", "valid_from", "valid_to", "raw_taf", "blocks"]
    taf = dict(zip(keys, row))
    taf["blocks"] = json.loads(taf["blocks"])
    return taf


def to_visibility(value):
    """Visibility in statute miles from a decoded block, or None if not given.

    "6+" (more than 6 miles) counts as 6, which is already VFR.
    Also handles fractions like "1/2" or "1 1/2".
    """
    if value is None or str(value).strip() == "":
        return None
    text = str(value).strip().rstrip("+")
    try:
        return float(sum(Fraction(part) for part in text.split()))
    except (ValueError, ZeroDivisionError):
        return None


def block_weather(block):
    """The weather one block mentions, with None for anything it doesn't.

    wind_dir is degrees TRUE (like METARs), or None if variable or not given.
    sky_given says whether the block mentions clouds at all, because a ceiling
    of None means "no ceiling" only when the sky was actually forecast.
    """
    wind_dir = block.get("wdir")
    layers = [(cloud.get("cover"), cloud.get("base")) for cloud in block.get("clouds") or []]
    if block.get("vertVis") is not None:
        # Sky obscured. Its height counts as a ceiling, like VV in a METAR.
        layers.append(("VV", block["vertVis"]))
    return {
        "wind_given": block.get("wspd") is not None,
        "wind_dir": None if wind_dir in (None, "", "VRB") else float(wind_dir),
        "wind_variable": wind_dir == "VRB",
        "wind_kt": block.get("wspd"),
        "gust_kt": block.get("wgst"),
        "visibility_sm": to_visibility(block.get("visib")),
        "visibility_over": str(block.get("visib")).strip().endswith("+"),  # e.g. "6+"
        "weather": block.get("wxString") or None,
        "sky_given": bool(layers),
        "ceiling_ft": lowest_ceiling(layers) if layers else None,
    }


def with_changes(weather, change):
    """The weather after a change block: whatever it mentions replaces the old
    values, and everything else stays the same.

    The wind is replaced as a whole (direction, speed and gust together), and
    so is the sky, because that's how a TAF writes them.
    """
    result = dict(weather)
    if change["wind_given"]:
        for key in ("wind_given", "wind_dir", "wind_variable", "wind_kt", "gust_kt"):
            result[key] = change[key]
    if change["sky_given"]:
        result["sky_given"], result["ceiling_ft"] = True, change["ceiling_ft"]
    if change["visibility_sm"] is not None:
        result["visibility_sm"], result["visibility_over"] = change["visibility_sm"], change["visibility_over"]
    if change["weather"] is not None:
        result["weather"] = change["weather"]
    return result


def with_category(weather, label):
    """Add a label and the flight category. If the sky wasn't forecast, the
    category is None: no ceiling can't be assumed."""
    category = flight_category(weather["ceiling_ft"], weather["visibility_sm"]) if weather["sky_given"] else None
    return {**weather, "label": label, "category": category}


def change_label(block):
    """A short name for a change block, e.g. "TEMPO", "PROB30", "PROB30 TEMPO"."""
    kind, chance = block.get("fcstChange"), block.get("probability")
    if kind == "PROB":
        return f"PROB{chance}" if chance else "PROB"
    return f"PROB{chance} {kind}" if chance else kind


def forecast_at(blocks, when):
    """Every weather possibility the TAF gives for one time (a UTC datetime).

    Returns a list: the main forecast first, then one entry per TEMPO, PROB or
    in-progress BECMG block covering that time. Each entry has a label, the
    wind, visibility, ceiling, weather, and flight category.
    Returns [] if the TAF doesn't cover that time.
    """
    main_blocks = [b for b in blocks if b.get("fcstChange") in (None, "FM")]
    main = next((b for b in main_blocks
                 if epoch_to_utc(b["timeFrom"]) <= when < epoch_to_utc(b["timeTo"])), None)
    if main is None:
        return []

    weather = block_weather(main)
    extras = []
    # BECMG blocks belong to the main block they start in.
    becoming = sorted((b for b in blocks if b.get("fcstChange") == "BECMG"
                       and b["timeFrom"] >= main["timeFrom"]
                       and epoch_to_utc(b["timeFrom"]) <= when),
                      key=lambda b: b["timeFrom"])
    for block in becoming:
        done = epoch_to_utc(block.get("timeBec") or block["timeTo"])
        changed = with_changes(weather, block_weather(block))
        if when >= done:
            weather = changed
        else:
            extras.append(with_category(changed, "BECMG (changing)"))

    for block in blocks:
        if (block.get("fcstChange") in TEMPORARY_CHANGES
                and epoch_to_utc(block["timeFrom"]) <= when < epoch_to_utc(block["timeTo"])):
            extras.append(with_category(with_changes(weather, block_weather(block)), change_label(block)))

    return [with_category(weather, "Main forecast")] + extras


def worst_category(possibilities):
    """The worst flight category among the possibilities, or None if it can't be told.

    If one possibility's category is unknown, a bad category is still reported
    (like flight_category does), but VFR isn't: it can't be confirmed.
    """
    known = [p["category"] for p in possibilities if p["category"] is not None]
    if not known:
        return None
    worst = max(known, key=CATEGORIES.index)
    if len(known) < len(possibilities) and worst == "VFR":
        return None
    return worst


def change_times(blocks):
    """Every time the forecast changes (block starts and ends, BECMG done), in order."""
    times = set()
    for block in blocks:
        times.add(epoch_to_utc(block["timeFrom"]))
        times.add(epoch_to_utc(block["timeTo"]))
        if block.get("timeBec"):
            times.add(epoch_to_utc(block["timeBec"]))
    return sorted(times)


def describe_weather(weather):
    """A one-line summary, e.g. "wind 160 at 20 G38 kt, 1 mi RA BR, ceiling 800 ft".
    Visibility given as "6+" is shown as "more than 6 mi"."""
    parts = []
    if weather["wind_kt"] is not None:
        where = "variable" if weather["wind_variable"] or weather["wind_dir"] is None else f"{weather['wind_dir']:03.0f}"
        gust = f" G{weather['gust_kt']}" if weather["gust_kt"] else ""
        parts.append(f"wind {where} at {weather['wind_kt']}{gust} kt")
    if weather["visibility_sm"] is not None:
        more = "more than " if weather["visibility_over"] else ""
        parts.append(f"{more}{weather['visibility_sm']:g} mi" + (f" {weather['weather']}" if weather["weather"] else ""))
    if weather["sky_given"]:
        ceiling = weather["ceiling_ft"]
        parts.append("no ceiling" if ceiling is None else f"ceiling {ceiling:,.0f} ft")
    return ", ".join(parts)


def main(station=DEFAULT_STATION, force=False, db_path=DB_PATH, fetch=download):
    station = normalize_station(station)
    now = utc_now()
    conn = sqlite3.connect(db_path)
    try:
        result = update_taf(conn, station, now, fetch, force)
        if result["status"] == "updated":
            print(f"Downloaded the {station} TAF ({'new' if result['new'] else 'no change since last time'}).")
        elif result["status"] == "skipped":
            print(f"Downloaded less than {MIN_MINUTES_BETWEEN_CHECKS} minutes ago; "
                  "using the saved TAF (use --force to download now).")
        else:
            print(f"Couldn't download the TAF: {result['error']}")
            print("Your saved data is unchanged.")

        taf = latest_taf(conn, station)
        if taf is None:
            print(f"No {station} TAF saved yet.")
            return
        print(f"\n{taf['raw_taf']}\n")
        print(f"Issued {taf['issued']} UTC, valid {taf['valid_from']} to {taf['valid_to']} UTC.")
        if now >= datetime.fromisoformat(taf["valid_to"]):
            print("WARNING: this TAF has expired, so it doesn't cover now or later.")
        print("Planning aid only, not an official weather briefing.\n")
        for when in change_times(taf["blocks"]):
            possibilities = forecast_at(taf["blocks"], when)
            if not possibilities:
                continue
            print(f"From {when:%a %H:%M} UTC: {worst_category(possibilities) or 'unknown'}")
            for weather in possibilities:
                print(f"    {weather['label']}: {weather['category'] or 'unknown'}, {describe_weather(weather)}")
    finally:
        conn.close()


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if a != "--force"]
    main(args[0] if args else DEFAULT_STATION, force="--force" in sys.argv[1:])
