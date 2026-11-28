"""Print a quick summary of the Nantucket (KACK) weather reports in data/kack_metar.csv.

Uses only Python's standard library. Run it with:  python3 summarize.py
"""

import csv

DATA_FILE = "data/kack_metar.csv"

# Cloud cover codes that count as a "ceiling" in aviation:
# BKN = broken, OVC = overcast, VV = vertical visibility (sky obscured).
CEILING_CODES = {"BKN", "OVC", "VV"}
IFR_CEILING_FT = 1000


def to_number(text):
    """Turn a cell into a number, or None if it is missing ("M" or blank)."""
    text = text.strip()
    if text == "" or text == "M":
        return None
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


def main():
    report_count = 0
    timestamps = []
    temps = []
    winds = []
    ifr_count = 0

    with open(DATA_FILE, newline="") as f:
        for row in csv.DictReader(f):
            report_count += 1
            timestamps.append(row["valid"])

            temp = to_number(row["tmpf"])
            if temp is not None:
                temps.append(temp)

            wind = to_number(row["sknt"])
            if wind is not None:
                winds.append(wind)

            ceiling = ceiling_ft(row)
            if ceiling is not None and ceiling < IFR_CEILING_FT:
                ifr_count += 1

    # Timestamps look like "2026-09-01 00:53", so sorting them as text sorts them by date.
    print(f"Reports:          {report_count}")
    print(f"Date range:       {min(timestamps)} to {max(timestamps)}")
    print()
    print(f"Temperature (F):  avg {sum(temps) / len(temps):.1f}, "
          f"min {min(temps):.0f}, max {max(temps):.0f}  ({len(temps)} readings)")
    print(f"Wind speed (kt):  avg {sum(winds) / len(winds):.1f}, "
          f"max {max(winds):.0f}  ({len(winds)} readings)")
    print()
    print(f"IFR ceiling (< {IFR_CEILING_FT:,} ft): {ifr_count} reports "
          f"({ifr_count / report_count:.1%})")


if __name__ == "__main__":
    main()
