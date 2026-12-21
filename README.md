# KACK Flight Conditions Dashboard

A weather dashboard for Nantucket airport (KACK), built from a student
pilot's point of view. It turns raw airport weather reports into clear
GO / CAUTION / NO-GO flags, checked against the pilot's own limits.

> **This is a planning aid, not an official weather briefing.** Always get
> an official briefing before you fly.

## Demo

[Watch the demo on YouTube](https://youtu.be/UOuEDvx6qSY): a tour of the
whole dashboard, and why I chose the range of historical data it uses (see
[More about the data](#more-about-the-data)).

## What it does

- downloads METAR weather reports (the standard hourly airport
  observations) from the
  [Iowa Environmental Mesonet](https://mesonet.agron.iastate.edu/) (IEM),
  TAF forecasts from [aviationweather.gov](https://aviationweather.gov/),
  and the space weather K-index from
  [NOAA](https://www.swpc.noaa.gov/products/planetary-k-index)
- stores them in a SQLite database
- checks every report against a set of rules: flight category
  (VFR / MVFR / IFR / LIFR), the pilot's minimums, wind, gusts, crosswind on
  the best runway, and fog risk
- shows the latest verdict, the forecast, space weather, and the history in
  a Streamlit web page that runs on your own computer

## How it works

```
 Iowa Environmental Mesonet     aviationweather.gov      reference/*.csv
 (METAR weather reports)        (TAF forecasts)          (airports, runways,
          |                            |                  pilot minimums;
          |  load.py (first CSV)       |  taf.py          hand-edited, in git)
          |  update.py (new reports)   |                         |
          |                            |                         |  load.py
          v                            v                         v
 +-----------------------------------------------------------------------+
 |  data/weather.db  (SQLite database)                                   |
 |                                                                       |
 |  metars              tafs              airports  runways  minimums    |
 |  kp_index  <-- kp.py <-- NOAA (space weather K-index)                 |
 +-----------------------------------------------------------------------+
          |
          |  flag.py runs the rules in rules.py on every report
          v
 conditions + issues tables  (in the same database)
          |
          v
 dashboard.py   works out the verdict, colors, and history (tested)
          |
          v
 app.py         the Streamlit page in your browser (only displays)
```

- **Reports and forecasts are kept apart.** METARs (what happened) go in
  `metars`, TAFs (what's forecast) go in `tafs`, so a forecast is never
  mistaken for an observation.
- **Rules are pure functions.** Each rule in `rules.py` only looks at the
  values it's given (no files, no database), so it's easy to test. A rule
  answers "issue", "no issue", or "can't tell" when data is missing, and
  "can't tell" never counts as all clear.
- **Settings are data, not code.** Airports, runway headings, and pilot
  limits live in the CSV files in `reference/`, so adding an airport or
  changing a limit means editing a file, not the program.
- **Times are stored in UTC** (Zulu time, like the reports). The dashboard
  shows local time with UTC beside it.

## Quick start

You need Python 3 and Git. Open a terminal, then copy and paste these
commands one at a time.

The commands are for a Mac. Where Windows is different, a **Windows** note
gives the command to use instead (in PowerShell, the standard Windows
terminal). The Windows steps haven't been tested yet.

1. Download the project and go into its folder:

   ```
   git clone https://github.com/DanielRWest/kack-flight-dashboard.git
   cd kack-flight-dashboard
   ```

2. Create a virtual environment (a private Python setup just for this
   project, stored in a folder called `.venv`):

   ```
   python3 -m venv .venv
   ```

   **Windows:**

   ```
   py -m venv .venv
   ```

3. Turn it on:

   ```
   source .venv/bin/activate
   ```

   **Windows:**

   ```
   .venv\Scripts\Activate.ps1
   ```

   If Windows says running scripts is disabled, run this once, type `Y`
   when asked, and then try again:

   ```
   Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
   ```

   Your prompt should now start with `(.venv)`. Do this step again each
   time you open a new terminal to work on the project. If you ever see
   `command not found: python`, you've skipped this step.

4. Install the packages the project needs (pytest for the tests, Streamlit
   for the dashboard, and the packages they rely on):

   ```
   pip install -r requirements.txt
   ```

   If pip suggests upgrading itself, you can ignore that.

5. Check that everything installed correctly by running the tests:

   ```
   pytest
   ```

   The last line should say `217 passed`.

6. Download the weather data. The data isn't stored in Git, so you get it
   yourself. This gets every Nantucket METAR from September 1, 2025 through
   November 27, 2026 and saves it as `data/ACK_metar.csv`:

   ```
   mkdir -p data
   curl -o data/ACK_metar.csv "https://mesonet.agron.iastate.edu/cgi-bin/request/asos.py?station=ACK&data=all&year1=2025&month1=9&day1=1&year2=2026&month2=11&day2=28&tz=Etc/UTC&format=onlycomma&latlon=no&elev=no&missing=M&trace=T&direct=no&report_type=3&report_type=4"
   ```

   **Windows** (type `curl.exe`, not `curl`: in PowerShell, `curl` is a
   different command):

   ```
   mkdir data
   curl.exe -o data\ACK_metar.csv "https://mesonet.agron.iastate.edu/cgi-bin/request/asos.py?station=ACK&data=all&year1=2025&month1=9&day1=1&year2=2026&month2=11&day2=28&tz=Etc/UTC&format=onlycomma&latlon=no&elev=no&missing=M&trace=T&direct=no&report_type=3&report_type=4"
   ```

7. Load it into the database, and run the rules on every report:

   ```
   python load.py ACK
   python flag.py ACK
   ```

8. Open the dashboard:

   ```
   streamlit run app.py
   ```

   It opens in your web browser (at the Local URL it prints, normally
   `http://localhost:8501`). When it starts, it downloads any reports newer
   than your CSV and the latest forecast. To stop it, go back to the terminal
   and press **Ctrl + C**. The first time, it may ask for your email: just
   press Enter. You can ignore any tip about installing Watchdog.

   Next time, open a terminal, go to the project folder
   (`cd kack-flight-dashboard`), then do steps 3 and 8.

**Placeholder values:** the `example_student` limits in
`reference/minimums.csv` are examples. Put in your own limits (in the dashboard's **Settings** tab)
before relying on the verdict.

## Using the dashboard

When it opens, it checks IEM for new reports and aviationweather.gov for the
forecast (at most every 10 minutes), re-runs the rules if anything new
arrived, and shows the latest report. To check right away, click **Refresh**
on the right of the status bar.

To change airports, click the airport code in the heading (e.g. **ACK**) and
pick one from the list that drops down.

The top of the page shows:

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
- space weather: the NOAA K-index now and the highest in the next 24 hours.
  At Kp 5 or more (a geomagnetic storm, when GPS and HF radio can suffer) it
  turns into a warning. It's information only and never changes the verdict.

Times are shown in the airport's local time (from `reference/airports.csv`,
daylight saving included) with UTC next to them. Flight categories are
colored the same way everywhere: VFR green, MVFR blue, IFR red, LIFR violet.

Below the report, a **Forecast (TAF)** section shows the latest saved TAF
from aviationweather.gov: one row per forecast period from now on, with the
flight category (the worst of the main forecast and any TEMPO/PROB/BECMG
section) and the raw TAF. It warns if the TAF has expired. Your wind and
crosswind limits aren't checked against the forecast yet.

The **History** tab has a date filter, a chart of the share of
VFR / MVFR / IFR / LIFR reports in each month (hover a bar for details; the
**Show as table** switch shows the numbers instead), and a table of every
issue and its reason, with checkboxes beside it to choose which issues to
show.

The **Settings** tab (at the right of the tab bar) is where you choose whose
minimums to use and change them: edit the boxes and click **Save**. The
limits are checked for typos (e.g. a 30,000 ft ceiling), saved to
`reference/minimums.csv`, and the rules re-run, so the verdict updates right
away. Leaving a box blank turns that check off. To keep your new limits in
Git, run these in the terminal afterwards:

```
git add reference/minimums.csv
git commit -m "Update my minimums"
git push
```

It's a planning aid, not an official weather briefing, and says so at the
top.

## Command-line tools

Everything the dashboard does can also be run from the terminal (with the
virtual environment turned on). Each command takes a station ID: `ACK` is
the standard form, and `KACK` or `ack` also work. With no station given,
they use ACK.

### Load the data into the database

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

Like the CSV, the database isn't stored in Git (the `reference/` files are).

Example output:

```
Added 14264 reports for ACK (2 skipped as duplicates).
data/weather.db now has 14264 ACK reports.
Reference data: 1 airports, 4 runway ends, 1 sets of minimums.
```

### Flag issues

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
9,791 reports have at least one issue (22,997 issues in total):
  flight_category   5,466
  below_minimums    5,247
  fog_risk          3,325
  gust              3,256
  wind              2,980
  crosswind         2,723
Saved to the conditions and issues tables in data/weather.db.
```

### Keep the data up to date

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

### Get the forecast (TAF)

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

### Get space weather (K-index)

```
python kp.py
```

This downloads NOAA's planetary K-index and saves it in the database (the
`kp_index` table). Kp measures how disturbed Earth's magnetic field is, from
0 (quiet) to 9 (extreme), in 3-hour periods: about a week of measurements
plus a 3-day forecast. It's one number for the whole planet, so there's no
station to type.

```
Downloaded NOAA's K-index (81 periods).
Saved: 2026-12-04 00:00 to 2026-12-14 00:00 UTC.
Planning aid only, not an official briefing.
```

Like `taf.py`, it downloads at most once every 10 minutes (`--force` skips
the wait), and a failed download leaves your saved data as it was. The
dashboard downloads it too, so you only need this to check it by hand.

### Print a summary

```
python summarize.py ACK
```

This reads `data/ACK_metar.csv` and prints how many reports there are, the
date range, temperature and wind statistics, and how many reports were
**IFR**: a ceiling below 1,000 ft (the lowest broken, overcast, or obscured
cloud layer) or visibility below 3 miles.

Example output:

```
Reports:          14264
Date range:       2025-09-01 00:53 to 2026-11-27 23:53

Temperature (F):  avg 52.2, min 9, max 87  (14259 readings)
Wind speed (kt):  avg 11.0, max 48  (14141 readings)

IFR (ceiling < 1,000 ft or vis < 3 mi): 3676 reports (25.8%)
```

## Query the results with SQL

Macs come with the `sqlite3` tool. Windows doesn't, so on Windows you can
skip this section (or install the "command-line tools" from
[sqlite.org](https://sqlite.org/download.html)). Copy and paste any of
these:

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

## More about the data

Notes on the download in step 6 of the Quick start:

- **Why more than one season:** weather on Nantucket changes a lot by
  season (for example, stronger winter winds and more spring fog), so a few
  months of data can give a misleading picture. A full year or more makes
  statistics like "how often is it IFR?" more honest.
- **Changing the dates:** edit `year1`, `month1`, and `day1` (the start)
  and `year2`, `month2`, and `day2` (the end). The end date isn't
  included, so `day2=28` stops at the end of the 27th.
- **Other airports:** change `station=ACK` and the file name to match.
  Station IDs are the uppercase IEM ID, without the "K" (`BOS`, not
  `KBOS`). Files are named `data/{STATION}_metar.csv`. The airport and its
  runways also need rows in `reference/airports.csv` and
  `reference/runways.csv`.
- **Times are in UTC** (Zulu time), not local time.
- **Missing values** show up as `M`, and are stored as NULL in the database.
- **Without the terminal:** you can paste the web address (the part in
  quotes) into a browser to download the file. Then rename it to
  `ACK_metar.csv` and move it into the `data` folder.
- **After downloading new data,** run `python load.py ACK` again to add it
  to the database. Reports already there are skipped, so overlapping date
  ranges are fine.

## Run the tests

```
pytest
```

The tests use a tiny made-up CSV and fake versions of IEM, aviationweather.gov,
and NOAA, so they work without downloading any data or using the internet. If
everything is working, the last line says `217 passed`.

## Project layout

```
app.py                  the Streamlit dashboard (streamlit run app.py)
dashboard.py            works out what the dashboard shows (status, verdict, history)
rules.py                issue rules (flight category, minimums, wind, gusts, crosswind, fog risk)
flag.py                 runs the rules on every report; fills the conditions and issues tables
load.py                 loads the CSV and reference files into the SQLite database
update.py               fetches new reports from IEM, adds them, and re-runs the rules
taf.py                  downloads and saves TAF forecasts; reads the forecast for a time
kp.py                   downloads and saves NOAA's space weather K-index; Kp now and ahead
summarize.py            prints a summary of the CSV
reference/              airports, runways, and pilot minimums (hand-edited, in Git;
                        see reference/README.md)
tests/                  one test file per script (test_app.py loads the dashboard
                        page with a test database, offline)
data/                   downloaded CSV files and weather.db (not stored in Git)
requirements.txt        packages to install
pytest.ini              pytest settings
.streamlit/config.toml  dashboard colors
CLAUDE.md               notes and rules for Claude Code
ROADMAP.md              the build plan
DEVLOG.md               what was built in each work session
```
