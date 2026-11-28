"""Load a station's METAR CSV into the SQLite database (data/weather.db).

Uses only Python's standard library. Run it with:
    python load.py          (uses the default station, ACK)
    python load.py ACK      (or name any station; KACK or ack also work)

Running it again is safe: reports already in the database are skipped,
so nothing gets duplicated.
"""

import csv
import sqlite3
import sys

from summarize import DEFAULT_STATION, data_path, normalize_station, to_number

DB_PATH = "data/weather.db"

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


def to_text(text):
    """Clean up a text cell, or None if it is missing ("M" or blank)."""
    text = text.strip()
    return None if text in ("", "M") else text


def create_tables(conn):
    """Create the database tables if they don't exist yet."""
    conn.execute(CREATE_METARS)


def row_to_record(row):
    """Turn one CSV row into the values for one database row, in COLUMNS order."""
    record = []
    for column in COLUMNS:
        if column == "station":
            record.append(normalize_station(row["station"]))
        elif column in NUMBER_COLUMNS:
            record.append(to_number(row[column]))
        else:
            record.append(to_text(row[column]))
    return record


def load_csv(conn, path):
    """Load every report in a CSV file. Returns (added, skipped).

    "skipped" counts reports whose station + time is already in the database,
    either from an earlier run or a duplicate line in the same file. The first
    one wins.
    """
    placeholders = ", ".join("?" for _ in COLUMNS)
    sql = f"INSERT OR IGNORE INTO metars ({', '.join(COLUMNS)}) VALUES ({placeholders})"
    added = skipped = 0
    with open(path, newline="") as f:
        for row in csv.DictReader(f):
            cursor = conn.execute(sql, row_to_record(row))
            if cursor.rowcount == 1:
                added += 1
            else:
                skipped += 1
    conn.commit()
    return added, skipped


def main(station=DEFAULT_STATION, db_path=DB_PATH):
    station = normalize_station(station)
    conn = sqlite3.connect(db_path)
    try:
        create_tables(conn)
        added, skipped = load_csv(conn, data_path(station))
        total = conn.execute(
            "SELECT COUNT(*) FROM metars WHERE station = ?", (station,)
        ).fetchone()[0]
    finally:
        conn.close()
    print(f"Added {added} reports for {station} ({skipped} skipped as duplicates).")
    print(f"{db_path} now has {total} {station} reports.")


if __name__ == "__main__":
    # An optional station ID typed after the script name, e.g. "python load.py ACK".
    main(sys.argv[1] if len(sys.argv) > 1 else DEFAULT_STATION)
