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
command gets every METAR for Nantucket from September 1 through November 27,
2026 and saves it as `data/ACK_metar.csv`:

```
mkdir -p data
curl -o data/ACK_metar.csv "https://mesonet.agron.iastate.edu/cgi-bin/request/asos.py?station=ACK&data=all&year1=2026&month1=9&day1=1&year2=2026&month2=11&day2=28&tz=Etc/UTC&format=onlycomma&latlon=no&elev=no&missing=M&trace=T&direct=no&report_type=3&report_type=4"
```

Notes:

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

## Run the summary

```
python summarize.py ACK
```

`ACK` is the standard form. `KACK` or `ack` also work and give the same
result. If you leave the station off (`python summarize.py`), it uses ACK.

Example output:

```
Reports:          2569
Date range:       2026-09-01 00:53 to 2026-11-27 23:53

Temperature (F):  avg 57.8, min 33, max 78  (2568 readings)
Wind speed (kt):  avg 11.3, max 36  (2551 readings)

IFR (ceiling < 1,000 ft or vis < 3 mi): 452 reports (17.6%)
```

## Run the tests

```
pytest
```

The tests use a tiny made-up CSV, so they work even before you download any
data. If everything is working, the last line says `13 passed`.

## Project layout

```
summarize.py            the summary script
tests/test_summarize.py tests for summarize.py
requirements.txt        packages to install
pytest.ini              pytest settings
data/                   downloaded CSV files (not stored in git)
CLAUDE.md               notes and rules for Claude Code
```
