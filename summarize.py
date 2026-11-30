"""Print a quick summary of one station's weather reports from data/{STATION}_metar.csv.

Uses only Python's standard library. Run it with:
    python3 summarize.py          (uses the default station, ACK)
    python3 summarize.py ACK      (or name any station)
"""

import csv
import sys

# Station IDs are uppercase IEM IDs without the "K" prefix (ACK, not KACK or ack).
DEFAULT_STATION = "ACK"

# Cloud cover codes that count as a "ceiling" in aviation:
# BKN = broken, OVC = overcast, VV = vertical visibility (sky obscured).
CEILING_CODES = {"BKN", "OVC", "VV"}
# IFR means ceiling below 1,000 ft OR visibility below 3 statute miles.
IFR_CEILING_FT = 1000
IFR_VISIBILITY_SM = 3


def to_number(text):
    """Turn a cell into a number, or None if it is missing ("M" or blank).

    "T" (trace: rain or ice too small to measure, under 0.01 inch) counts as 0,
    the usual way rainfall totals are added up.
    """
    text = text.strip()
    if text == "" or text == "M":
        return None
    if text == "T":
        return 0.0
    return float(text)


def ceiling_ft(row):
    """Return the lowest BKN/OVC/VV cloud layer height in feet, or None if there isn't one."""
    heights = []
    for i in range(1, 5):  # layers 1 through 4
        cover = row[f"skyc{i}"].strip()
        height = to_number(row[f"skyl{i}"])
        if cover in CEILING_CODES and height is not None:
            heights.append(height)
    return min(heights) if heights else None


def is_ifr(row):
    """True if the report is IFR: ceiling below 1,000 ft or visibility below 3 miles.

    A missing ceiling or visibility ("M") doesn't count as IFR by itself.
    """
    ceiling = ceiling_ft(row)
    visibility = to_number(row["vsby"])
    low_ceiling = ceiling is not None and ceiling < IFR_CEILING_FT
    low_visibility = visibility is not None and visibility < IFR_VISIBILITY_SM
    return low_ceiling or low_visibility


def column_values(reports, column):
    """All the non-missing numbers in one column."""
    values = []
    for row in reports:
        value = to_number(row[column])
        if value is not None:
            values.append(value)
    return values


def average(values):
    """The average of a list of numbers, or None if the list is empty."""
    return sum(values) / len(values) if values else None


def normalize_station(station):
    """Turn whatever someone typed into the standard IEM station ID.

    "ack", " ACK ", "KACK" and "kack" all become "ACK". A 4-letter code starting
    with K is a US ICAO code (K + the IEM ID), so the K is dropped. Anything else
    is only uppercased, so 3-letter IDs that start with K (like "KTN") stay intact.
    """
    station = station.strip().upper()
    if len(station) == 4 and station.startswith("K") and station.isalpha():
        station = station[1:]
    return station


def icao_id(station):
    """The 4-letter ICAO code that aviationweather.gov uses, e.g. "ACK" -> "KACK".

    Adds "K", which is right for airports in the lower 48 states (Alaska and
    Hawaii use other prefixes). Fine while every airport here is in New England.
    """
    return "K" + normalize_station(station)


def data_path(station):
    """The CSV file for a station, e.g. "ACK" or "KACK" -> "data/ACK_metar.csv"."""
    return f"data/{normalize_station(station)}_metar.csv"


def load_reports(path):
    """Read the CSV file and return its rows as a list of dictionaries."""
    with open(path, newline="") as f:
        return list(csv.DictReader(f))


def summarize(reports):
    """Do all the calculations and return the results as a dictionary."""
    temps = column_values(reports, "tmpf")
    winds = column_values(reports, "sknt")
    # Timestamps look like "2026-09-01 00:53", so sorting them as text sorts them by date.
    timestamps = [row["valid"] for row in reports]

    return {
        "count": len(reports),
        "start": min(timestamps) if timestamps else None,
        "end": max(timestamps) if timestamps else None,
        "temp_avg": average(temps),
        "temp_min": min(temps) if temps else None,
        "temp_max": max(temps) if temps else None,
        "temp_readings": len(temps),
        "wind_avg": average(winds),
        "wind_max": max(winds) if winds else None,
        "wind_readings": len(winds),
        "ifr_count": sum(1 for row in reports if is_ifr(row)),
    }


def fmt(value, places):
    """Format a number to a set number of decimal places, or "n/a" if it is missing."""
    return "n/a" if value is None else f"{value:.{places}f}"


def format_summary(s):
    """Turn the results from summarize() into the text that gets printed."""
    ifr_share = f"{s['ifr_count'] / s['count']:.1%}" if s["count"] else "n/a"
    return "\n".join([
        f"Reports:          {s['count']}",
        f"Date range:       {s['start'] or 'n/a'} to {s['end'] or 'n/a'}",
        "",
        f"Temperature (F):  avg {fmt(s['temp_avg'], 1)}, min {fmt(s['temp_min'], 0)}, "
        f"max {fmt(s['temp_max'], 0)}  ({s['temp_readings']} readings)",
        f"Wind speed (kt):  avg {fmt(s['wind_avg'], 1)}, "
        f"max {fmt(s['wind_max'], 0)}  ({s['wind_readings']} readings)",
        "",
        f"IFR (ceiling < {IFR_CEILING_FT:,} ft or vis < {IFR_VISIBILITY_SM} mi): "
        f"{s['ifr_count']} reports ({ifr_share})",
    ])


def main(station=DEFAULT_STATION):
    print(format_summary(summarize(load_reports(data_path(station)))))


if __name__ == "__main__":
    # An optional station ID typed after the script name, e.g. "python3 summarize.py ACK".
    main(sys.argv[1] if len(sys.argv) > 1 else DEFAULT_STATION)
