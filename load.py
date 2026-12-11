"""Load data into the SQLite database (data/weather.db).

- The airports, runways, and minimums tables are replaced with what's in the
  hand-edited files in reference/ (those files are the master copy).
- A station's METAR CSV is added to the metars table.

Uses only Python's standard library. Run it with:
    python load.py          (uses the default station, ACK)
    python load.py ACK      (or name any station; KACK or ack also work)

Running it again is safe: reports already in the database are skipped,
so nothing gets duplicated.
"""

import csv
import os
import sqlite3
import sys
from pathlib import Path

from summarize import DEFAULT_STATION, data_path, normalize_station, to_number

DB_PATH = "data/weather.db"
REFERENCE_DIR = "reference"

# One row per report. Each station + time can only appear once (PRIMARY KEY).
# Times are UTC text like "2026-09-01 00:53", which sorts correctly by date.
CREATE_METARS = """
CREATE TABLE IF NOT EXISTS metars (
    station  TEXT NOT NULL,   -- IEM station ID, e.g. ACK
    valid    TEXT NOT NULL,   -- report time, UTC
    tmpf     REAL,            -- temperature, F
    dwpf     REAL,            -- dew point, F
    drct     REAL,            -- wind direction, degrees TRUE
    sknt     REAL,            -- wind speed, knots
    gust     REAL,            -- wind gust, knots
    vsby     REAL,            -- visibility, statute miles
    skyc1    TEXT, skyc2 TEXT, skyc3 TEXT, skyc4 TEXT,   -- cloud cover (FEW, BKN, ...)
    skyl1    REAL, skyl2 REAL, skyl3 REAL, skyl4 REAL,   -- cloud heights, feet
    wxcodes  TEXT,            -- weather, e.g. "-RA BR"
    metar    TEXT,            -- the full raw report
    PRIMARY KEY (station, valid)
)
"""

# The columns we keep, in table order. Everything else in the CSV is ignored.
NUMBER_COLUMNS = {"tmpf", "dwpf", "drct", "sknt", "gust", "vsby",
                  "skyl1", "skyl2", "skyl3", "skyl4"}
COLUMNS = ["station", "valid", "tmpf", "dwpf", "drct", "sknt", "gust", "vsby",
           "skyc1", "skyc2", "skyc3", "skyc4", "skyl1", "skyl2", "skyl3", "skyl4",
           "wxcodes", "metar"]

CREATE_AIRPORTS = """
CREATE TABLE IF NOT EXISTS airports (
    station      TEXT PRIMARY KEY,  -- IEM station ID, e.g. ACK
    name         TEXT NOT NULL,
    mag_var_deg  REAL NOT NULL,     -- magnetic variation; WEST is negative (ACK is about -14.5)
    notes        TEXT,
    timezone     TEXT,              -- local time zone, e.g. America/New_York (daylight saving included)
    lat          REAL,              -- latitude, degrees (north positive), for day/night
    lon          REAL               -- longitude, degrees (WEST is negative: ACK is about -70.06)
)
"""

# One row per runway END (each landing direction), e.g. 06 and 24.
CREATE_RUNWAYS = """
CREATE TABLE IF NOT EXISTS runways (
    station      TEXT NOT NULL,     -- which airport
    runway       TEXT NOT NULL,     -- runway end as painted, e.g. "06"
    heading_mag  REAL NOT NULL,     -- magnetic heading, degrees
    approximate  INTEGER NOT NULL,  -- 1 = estimated from the runway number, 0 = exact
    PRIMARY KEY (station, runway)
)
"""

CREATE_MINIMUMS = """
CREATE TABLE IF NOT EXISTS minimums (
    name              TEXT PRIMARY KEY,  -- whose limits, e.g. "example_student"
    ceiling_ft        REAL,
    vis_day_sm        REAL,
    vis_night_sm      REAL,
    max_wind_kt       REAL,
    max_gust_kt       REAL,
    max_crosswind_kt  REAL,
    notes             TEXT
)
"""

# Results of running the rules (filled in by flag.py, not load.py).
# conditions: one row per report, VFR included, so "all clear" can be shown too.
CREATE_CONDITIONS = """
CREATE TABLE IF NOT EXISTS conditions (
    station       TEXT NOT NULL,
    valid         TEXT NOT NULL,   -- report time, UTC
    category      TEXT,            -- VFR, MVFR, IFR, LIFR, or NULL if unknown
    ceiling_ft    REAL,            -- NULL means no ceiling
    best_runway   TEXT,            -- runway end with the least crosswind
    headwind_kt   REAL,            -- on the best runway (negative = tailwind)
    crosswind_kt  REAL,            -- on the best runway, gusts included
    fog_risk      TEXT,            -- high, moderate, none, or NULL
    light         TEXT,            -- day, night (FAA civil twilight), or NULL if unknown
    PRIMARY KEY (station, valid)
)
"""

# issues: one row per problem found, with a plain-English reason.
CREATE_ISSUES = """
CREATE TABLE IF NOT EXISTS issues (
    station  TEXT NOT NULL,
    valid    TEXT NOT NULL,   -- report time, UTC
    pilot    TEXT NOT NULL,   -- whose minimums were used (minimums.name)
    rule     TEXT NOT NULL,   -- e.g. flight_category, crosswind, fog_risk
    reason   TEXT NOT NULL,   -- e.g. "Gusts 54 kt over my 20 kt limit"
    PRIMARY KEY (station, valid, pilot, rule)
)
"""

# When update.py last asked IEM for new reports, so it doesn't ask too often.
CREATE_UPDATE_LOG = """
CREATE TABLE IF NOT EXISTS update_log (
    station     TEXT PRIMARY KEY,
    checked_at  TEXT NOT NULL,   -- UTC, e.g. "2026-11-29 15:04"
    result      TEXT NOT NULL    -- what happened, e.g. "added 12 reports"
)
"""

# TAF forecasts from aviationweather.gov (filled in by taf.py). One row per TAF;
# an amended TAF has a new issue time, so it gets its own row. Kept so forecasts
# can later be compared with what actually happened (the metars table).
CREATE_TAFS = """
CREATE TABLE IF NOT EXISTS tafs (
    station     TEXT NOT NULL,   -- IEM station ID, e.g. ACK
    issued      TEXT NOT NULL,   -- when the forecast was issued, UTC
    valid_from  TEXT NOT NULL,   -- forecast period start, UTC
    valid_to    TEXT NOT NULL,   -- forecast period end, UTC
    raw_taf     TEXT NOT NULL,   -- the full TAF text
    blocks      TEXT NOT NULL,   -- aviationweather.gov's decoded time blocks, as JSON text
    checked_at  TEXT NOT NULL,   -- last time taf.py downloaded it, UTC
    PRIMARY KEY (station, issued)
)
"""

# NOAA's planetary K-index (space weather; Kp 5+ can disrupt GPS and HF radio).
# One number for the whole planet, so unlike the weather tables it has no
# station column.
CREATE_KP_INDEX = """
CREATE TABLE IF NOT EXISTS kp_index (
    time        TEXT PRIMARY KEY, -- start of the 3-hour period, UTC
    kp          REAL NOT NULL,    -- 0 (quiet) to 9 (extreme storm)
    kind        TEXT NOT NULL,    -- observed, estimated, or predicted (NOAA's word)
    checked_at  TEXT NOT NULL     -- last time kp.py downloaded it, UTC
)
"""

# For each reference table: its columns (in order), which are numbers, and
# which are yes/no flags. Anything else is text.
REFERENCE_TABLES = {
    "airports": {
        "columns": ["station", "name", "mag_var_deg", "notes", "timezone", "lat", "lon"],
        "numbers": {"mag_var_deg", "lat", "lon"},
        "flags": set(),
    },
    "runways": {
        "columns": ["station", "runway", "heading_mag", "approximate"],
        "numbers": {"heading_mag"},
        "flags": {"approximate"},
    },
    "minimums": {
        "columns": ["name", "ceiling_ft", "vis_day_sm", "vis_night_sm",
                    "max_wind_kt", "max_gust_kt", "max_crosswind_kt", "notes"],
        "numbers": {"ceiling_ft", "vis_day_sm", "vis_night_sm",
                    "max_wind_kt", "max_gust_kt", "max_crosswind_kt"},
        "flags": set(),
    },
}


def to_text(text):
    """Clean up a text cell, or None if it is missing ("M" or blank)."""
    text = text.strip()
    return None if text in ("", "M") else text


def to_flag(text):
    """Turn "yes"/"no" into 1/0 (how SQLite stores true/false), or None if blank."""
    text = text.strip().lower()
    if text in ("yes", "y", "true", "1"):
        return 1
    if text in ("no", "n", "false", "0"):
        return 0
    return None


def create_tables(conn):
    """Create the database tables if they don't exist yet."""
    for sql in (CREATE_METARS, CREATE_AIRPORTS, CREATE_RUNWAYS, CREATE_MINIMUMS,
                CREATE_CONDITIONS, CREATE_ISSUES, CREATE_UPDATE_LOG, CREATE_TAFS,
                CREATE_KP_INDEX):
        conn.execute(sql)
    # Columns added after the first version: add them to older databases too.
    add_column_if_missing(conn, "airports", "timezone", "TEXT")
    add_column_if_missing(conn, "airports", "lat", "REAL")
    add_column_if_missing(conn, "airports", "lon", "REAL")
    add_column_if_missing(conn, "conditions", "light", "TEXT")


def add_column_if_missing(conn, table, column, column_type):
    """Add a column to an existing table, unless it's already there."""
    existing = [row[1] for row in conn.execute(f"PRAGMA table_info({table})")]
    if column not in existing:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {column_type}")


def row_to_record(row, columns=COLUMNS, numbers=NUMBER_COLUMNS, flags=frozenset()):
    """Turn one CSV row into the values for one database row, in column order."""
    record = []
    for column in columns:
        if column == "station":
            record.append(normalize_station(row["station"]))
        elif column in numbers:
            record.append(to_number(row[column]))
        elif column in flags:
            record.append(to_flag(row[column]))
        else:
            record.append(to_text(row[column]))
    return record


def load_reference(conn, folder=REFERENCE_DIR):
    """Replace the airports, runways, and minimums tables with the reference files.

    The files are the master copy: edit a file, re-run load.py, and the table
    matches it. Returns how many rows each table now has.
    """
    counts = {}
    for table, spec in REFERENCE_TABLES.items():
        columns = spec["columns"]
        placeholders = ", ".join("?" for _ in columns)
        sql = f"INSERT INTO {table} ({', '.join(columns)}) VALUES ({placeholders})"
        with open(f"{folder}/{table}.csv", newline="") as f:
            records = [row_to_record(row, columns, spec["numbers"], spec["flags"])
                       for row in csv.DictReader(f)]
        conn.execute(f"DELETE FROM {table}")
        conn.executemany(sql, records)
        counts[table] = len(records)
    conn.commit()
    return counts


# Sensible ranges for each pilot limit: (name, lowest, highest, unit). Anything outside
# is almost certainly a typo (e.g. 30000 for a 3000 ft ceiling), so it isn't saved.
LIMITS = {
    "ceiling_ft": ("Lowest ceiling", 100, 20000, "ft"),
    "vis_day_sm": ("Lowest visibility (day)", 0.25, 10, "mi"),
    "vis_night_sm": ("Lowest visibility (night)", 0.25, 10, "mi"),
    "max_wind_kt": ("Highest wind", 1, 60, "kt"),
    "max_gust_kt": ("Highest gust", 1, 60, "kt"),
    "max_crosswind_kt": ("Highest crosswind", 1, 60, "kt"),
}


def limit_problems(values):
    """What's wrong with a set of pilot limits, as plain-English sentences.

    values is a dict of minimums columns; a blank limit (None) is allowed and
    means that check is skipped. Returns [] if everything makes sense.
    """
    problems = []
    for column, (label, low, high, unit) in LIMITS.items():
        value = values.get(column)
        if value is not None and not low <= value <= high:
            problems.append(f"{label} must be between {low:g} and {high:,g} {unit} "
                            f"(it was {value:,g})")
    return problems


def save_minimums(name, values, folder=REFERENCE_DIR):
    """Change one pilot's limits in minimums.csv, the master copy.

    values: dict of minimums columns to change (numbers, None for blank, or
    text for notes). Only that pilot's row changes; other rows and columns
    stay as they are. The file is written to a temporary copy first and then
    swapped in, so it's never left half-written.
    Raises ValueError (and changes nothing) if a value doesn't make sense or
    the pilot isn't in the file. Run load_reference afterwards to update the
    database.
    """
    problems = limit_problems(values)
    if problems:
        raise ValueError("; ".join(problems))
    path = Path(folder) / "minimums.csv"
    with open(path, newline="") as f:
        reader = csv.DictReader(f)
        columns, rows = reader.fieldnames, list(reader)
    row = next((r for r in rows if r["name"].strip() == name), None)
    if row is None:
        raise ValueError(f"No minimums named '{name}' in {path}")
    for column, value in values.items():
        if column not in columns:
            raise ValueError(f"{path} has no column named '{column}'")
        if value is None:
            row[column] = ""
        elif isinstance(value, (int, float)):
            row[column] = f"{value:g}"  # 3000.0 is written as 3000
        else:
            row[column] = str(value).strip()
    temporary = path.with_name(path.name + ".tmp")
    with open(temporary, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=columns, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    os.replace(temporary, path)


def load_rows(conn, rows):
    """Add reports to the metars table. Returns (added, skipped).

    rows are dicts of CSV columns, e.g. from csv.DictReader. "skipped" counts
    reports whose station + time is already in the database, either from an
    earlier run or a duplicate line in the same batch. The first one wins.
    """
    placeholders = ", ".join("?" for _ in COLUMNS)
    sql = f"INSERT OR IGNORE INTO metars ({', '.join(COLUMNS)}) VALUES ({placeholders})"
    added = skipped = 0
    for row in rows:
        cursor = conn.execute(sql, row_to_record(row))
        if cursor.rowcount == 1:
            added += 1
        else:
            skipped += 1
    conn.commit()
    return added, skipped


def load_csv(conn, path):
    """Load every report in a CSV file. Returns (added, skipped); see load_rows."""
    with open(path, newline="") as f:
        return load_rows(conn, csv.DictReader(f))


def main(station=DEFAULT_STATION, db_path=DB_PATH, reference_dir=REFERENCE_DIR):
    station = normalize_station(station)
    conn = sqlite3.connect(db_path)
    try:
        create_tables(conn)
        counts = load_reference(conn, reference_dir)
        added, skipped = load_csv(conn, data_path(station))
        total = conn.execute(
            "SELECT COUNT(*) FROM metars WHERE station = ?", (station,)
        ).fetchone()[0]
    finally:
        conn.close()
    print(f"Added {added} reports for {station} ({skipped} skipped as duplicates).")
    print(f"{db_path} now has {total} {station} reports.")
    print(f"Reference data: {counts['airports']} airports, {counts['runways']} runway ends, "
          f"{counts['minimums']} sets of minimums.")


if __name__ == "__main__":
    # An optional station ID typed after the script name, e.g. "python load.py ACK".
    main(sys.argv[1] if len(sys.argv) > 1 else DEFAULT_STATION)
