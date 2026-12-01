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

3. Install the packages the project needs (pytest for the tests, Streamlit
   for the dashboard, and the packages they rely on):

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

## Flag issues

```
python flag.py ACK
```

This runs the rules in `rules.py` on every report in the database (run
`load.py` first) and saves the results in two more tables:

- `conditions`: one row per report, VFR included: flight category,
  ceiling, best runway, headwind, crosswind, and fog risk.
- `issues`: one row per problem found, with a plain-English reason, e.g.
  `Gusts 54 kt over my 20 kt limit`. Missing data is listed too (e.g.
  `Can't check my minimums: visibility missing`), so silence never looks
  like "all clear".

It checks against the limits in `reference/minimums.csv`. If there's more
than one set, name whose to use: `python flag.py ACK example_student`.
Running it again replaces the old results, so after changing your limits or
runway headings, run `load.py` and then `flag.py` again.

Example output (with the placeholder `example_student` limits):

```
Checked 14,264 ACK reports against example_student's minimums.
9,757 reports have at least one issue (22,990 issues in total):
  flight_category   5,466
  below_minimums    5,296
  fog_risk          3,325
  gust              3,256
  wind              2,980
  crosswind         2,667
Saved to the conditions and issues tables in data/weather.db.
```

## Query the results with SQL

Macs come with the `sqlite3` tool. Copy and paste any of these:

Issues by rule:

```
sqlite3 -header -column data/weather.db "SELECT rule, COUNT(*) AS issues FROM issues GROUP BY rule ORDER BY issues DESC;"
```

Everything wrong with one report (times are UTC):

```
sqlite3 -header -column data/weather.db "SELECT rule, reason FROM issues WHERE valid = '2026-09-26 06:53';"
```

Flight category by month:

```
sqlite3 -header -column data/weather.db "SELECT substr(valid, 1, 7) AS month, SUM(category = 'VFR') AS vfr, SUM(category = 'MVFR') AS mvfr, SUM(category = 'IFR') AS ifr, SUM(category = 'LIFR') AS lifr FROM conditions GROUP BY month;"
```

Reports with no issues at all:

```
sqlite3 -header -column data/weather.db "SELECT COUNT(*) AS all_clear FROM conditions c WHERE NOT EXISTS (SELECT 1 FROM issues i WHERE i.station = c.station AND i.valid = c.valid);"
```

## Open the dashboard

```
streamlit run app.py
```

This opens the dashboard in your web browser (at `http://localhost:8501`).
It runs only on your computer. To stop it, go back to the terminal and press
**Ctrl + C**.

When it opens, it checks IEM for new reports and aviationweather.gov for the
forecast (at most every 10 minutes), re-runs the rules if anything new
arrived, and shows the latest report. To check right away, click **Refresh**
on the right of the status bar.

To change airports, click the airport code in the heading (e.g. **ACK**) and
pick one from the list that drops down.

- a verdict, using the minimums chosen in the **Settings** tab:
  - **GO**: no issues
  - **CAUTION**: no limits exceeded, but something to read (MVFR, fog risk,
    or data missing so a check couldn't be done)
  - **NO-GO**: IFR/LIFR, or a limit exceeded
  - **UNKNOWN**: the latest report is more than 75 minutes old
- the flight category (as a colored badge), report time and age (and
  whether it was daylight or night), best runway, and crosswind
- at a glance: wind and gusts, visibility, ceiling, temperature / dew point,
  and the weather in plain words (e.g. "Light rain")
- the reasons, and the raw METAR

Times are shown in the airport's local time (from `reference/airports.csv`,
daylight saving included) with UTC next to them. Flight categories are colored the same way
everywhere: VFR green, MVFR blue, IFR red, LIFR violet.

Below the report, a **Forecast (TAF)** section shows the latest saved TAF
from aviationweather.gov: one row per forecast period from now on, with the
flight category (the worst of the main forecast and any TEMPO/PROB/BECMG
section) and the raw TAF. It warns if the TAF has expired. Your wind and
crosswind limits aren't checked against the forecast yet.

The **Settings** tab (at the right of the tab bar) is where you choose whose
minimums to use and change them: edit the boxes and click **Save**. The
limits are checked for typos (e.g. a 30,000 ft ceiling), saved to
`reference/minimums.csv`, and the rules re-run, so the verdict updates right
away. Commit the file afterwards to keep the change in Git.

The **History** tab has a date filter, a chart of the share of
VFR / MVFR / IFR / LIFR reports in each month (hover a bar for details; the
**Show as table** switch shows the numbers instead), and a table of every
issue and its reason, with checkboxes beside it to choose which issues to show.

It's a planning aid, not an official weather briefing, and says so at the top.

## Keep the data up to date

```
python update.py ACK
```

This asks IEM for any reports newer than the ones in the database, adds
them, and re-runs the rules, so you don't need to re-download the CSV by
hand. It prints how old the latest report is, and warns if it's more than
75 minutes old (the station normally reports every hour):

```
Checked IEM: added 57 new ACK reports.
Latest ACK report: 2026-11-30 01:53 UTC (36 minutes ago).
Re-ran the rules on 14,321 reports using example_student's minimums.
```

Notes:

- It checks IEM at most once every 10 minutes. `python update.py ACK --force`
  checks right away, but IEM limits how quickly you can download; if it says
  "too many requests", wait a few minutes.
- If the download fails (no internet, IEM down), your data is left as it
  was and the message says what went wrong.
- After this, the database is the main copy of the data. `data/ACK_metar.csv`
  is just the original download (and `summarize.py` still reads it).

## Get the forecast (TAF)

```
python taf.py ACK
```

This downloads Nantucket's current TAF (airport forecast) from
aviationweather.gov, saves it in the database (the `tafs` table), and prints
the forecast flight category from each change time:

```
From Mon 14:00 UTC: IFR
    Main forecast: IFR, wind 160 at 20 G38 kt, 1 mi RA BR, ceiling 800 ft
```

TEMPO and PROB sections ("maybe" weather) are listed under the main forecast,
and the first line uses the worst of them. Like `update.py`, it downloads at
most once every 10 minutes (`--force` skips the wait), and a failed download
leaves your saved data as it was. Each TAF is kept, so forecasts can later be
compared with what actually happened.

## Run the tests

```
pytest
```

The tests use a tiny made-up CSV, so they work even before you download any
data. If everything is working, the last line says `179 passed`.

## Project layout

```
summarize.py            the summary script
load.py                 loads the CSV and reference files into the SQLite database
reference/              airports, runways, and pilot minimums (hand-edited, in git)
rules.py                issue rules (flight category, minimums, wind, gusts, crosswind, fog risk)
flag.py                 runs the rules on every report; fills the conditions and issues tables
update.py               fetches new reports from IEM, adds them, and re-runs the rules
taf.py                  downloads and saves TAF forecasts; reads the forecast for a time
app.py                  the Streamlit dashboard (streamlit run app.py)
dashboard.py            works out what the dashboard shows (status, verdict, history)
tests/test_summarize.py tests for summarize.py
tests/test_load.py      tests for load.py
tests/test_rules.py     tests for rules.py
tests/test_flag.py      tests for flag.py
tests/test_update.py    tests for update.py (uses a fake IEM, no internet needed)
tests/test_taf.py       tests for taf.py (uses a fake aviationweather.gov, no internet needed)
tests/test_dashboard.py tests for dashboard.py
tests/test_app.py       loads the dashboard page with a test database (offline)
requirements.txt        packages to install
pytest.ini              pytest settings
data/                   downloaded CSV files and weather.db (not stored in git)
CLAUDE.md               notes and rules for Claude Code
```
