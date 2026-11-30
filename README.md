# KACK Flight Conditions Dashboard

A small project for looking at weather at Nantucket airport (KACK) from a
pilot's point of view.

It uses METAR weather reports (the standard hourly airport weather
observations) downloaded from the
[Iowa Environmental Mesonet](https://mesonet.agron.iastate.edu/) (IEM).

Right now the project has one script, `summarize.py`. It reads the reports
and prints:

- how many reports there are and the date range they cover
- the average, lowest, and highest temperature
- the average and highest wind speed
- how many reports were **IFR**: a ceiling below 1,000 ft (the lowest
  broken, overcast, or obscured cloud layer) or visibility below 3 miles

Planned next steps: storing reports in a SQLite database, flagging
conditions like strong crosswinds, and showing everything in a Streamlit
dashboard.

> **This is a planning aid, not an official weather briefing.** Always get
> an official briefing before you fly.

## Setup

You need Python 3 installed. Open a terminal in the project folder, then
copy and paste these commands one at a time.

1. Create a virtual environment (a private Python setup just for this
   project, stored in a folder called `.venv`):

   ```
   python3 -m venv .venv
   ```

2. Turn it on:

   ```
   source .venv/bin/activate
   ```

   Your prompt should now start with `(.venv)`. Do this step again each
   time you open a new terminal to work on the project.

3. Install the packages the project needs (currently just pytest, for the
   tests):

   ```
   pip install -r requirements.txt
   ```

## Get the data

The data file isn't stored in git, so you download it yourself. This
command gets every METAR for Nantucket from September 1, 2025 through
November 27, 2026 (about 15 months, so every season is included) and saves
it as `data/ACK_metar.csv`:

```
mkdir -p data
curl -o data/ACK_metar.csv "https://mesonet.agron.iastate.edu/cgi-bin/request/asos.py?station=ACK&data=all&year1=2025&month1=9&day1=1&year2=2026&month2=11&day2=28&tz=Etc/UTC&format=onlycomma&latlon=no&elev=no&missing=M&trace=T&direct=no&report_type=3&report_type=4"
```

Notes:

- **Why more than one season:** weather on Nantucket changes a lot by
  season (for example, stronger winter winds and more spring fog), so a few
  months of data can give a misleading picture. A full year or more makes
  statistics like "how often is it IFR?" more honest.

- **Changing the dates:** edit `year1`, `month1`, and `day1` (the start)
  and `year2`, `month2`, and `day2` (the end). The end date isn't
  included, so `day2=28` stops at the end of the 27th.
- **Other airports:** change `station=ACK` and the file name to match.
  Station IDs are the uppercase IEM ID, without the "K" (`BOS`, not
  `KBOS`). Files are named `data/{STATION}_metar.csv`.
- **Times are in UTC** (Zulu time), not local time.
- **Missing values** show up as `M`, and the script skips them.
- **Without the terminal:** you can paste the web address (the part in
  quotes) into a browser to download the file. Then rename it to
  `ACK_metar.csv` and move it into the `data` folder.
- **After downloading new data,** run `python load.py ACK` again to add it
  to the database. Reports already there are skipped, so overlapping date
  ranges are fine.

## Run the summary

```
python summarize.py ACK
```

`ACK` is the standard form. `KACK` or `ack` also work and give the same
result. If you leave the station off (`python summarize.py`), it uses ACK.

Example output:

```
Reports:          14266
Date range:       2025-09-01 00:53 to 2026-11-27 23:53

Temperature (F):  avg 52.2, min 9, max 87  (14259 readings)
Wind speed (kt):  avg 11.0, max 48  (14143 readings)

IFR (ceiling < 1,000 ft or vis < 3 mi): 3677 reports (25.8%)
```

## Load the data into the database

```
python load.py ACK
```

This builds a SQLite database, `data/weather.db`, with four tables:

- `metars`: one row per weather report, copied from `data/ACK_metar.csv`.
  Missing values are stored as NULL. Running `load.py` again is safe:
  reports already in the database are skipped, so nothing is duplicated.
- `airports`, `runways`, `minimums`: copied from the hand-edited files in
  `reference/` (see `reference/README.md`). These tables are replaced each
  time, so to change a runway heading or your limits, edit the file and
  re-run `load.py`.

Like the CSV, the database isn't stored in git (the `reference/` files are).

Example output:

```
Added 14264 reports for ACK (2 skipped as duplicates).
data/weather.db now has 14264 ACK reports.
Reference data: 1 airports, 4 runway ends, 1 sets of minimums.
```

(That's the first run on an empty database.) The 2 skipped reports are known
duplicates in the IEM data: a second, incomplete copy of a report at the same
time, such as 2026-09-14 11:50. The first, complete one is kept. That's why
the database has 2 fewer reports than `summarize.py` counts from the CSV.

## Run the tests

```
pytest
```

The tests use a tiny made-up CSV, so they work even before you download any
data. If everything is working, the last line says `44 passed`.

## Project layout

```
summarize.py            the summary script
load.py                 loads the CSV and reference files into the SQLite database
reference/              airports, runways, and pilot minimums (hand-edited, in git)
rules.py                issue rules (flight category, minimums, wind, gusts, crosswind, fog risk)
tests/test_summarize.py tests for summarize.py
tests/test_load.py      tests for load.py
tests/test_rules.py     tests for rules.py
requirements.txt        packages to install
pytest.ini              pytest settings
data/                   downloaded CSV files and weather.db (not stored in git)
CLAUDE.md               notes and rules for Claude Code
```
