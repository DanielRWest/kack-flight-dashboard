# KACK Flight Conditions Dashboard

Dashboard for Nantucket airport (KACK) weather. It imports METAR reports from
Iowa Environmental Mesonet as CSV, stores them in SQLite, flags conditions
(e.g. IFR ceilings, strong crosswinds), and shows them in Streamlit.

See ROADMAP.md for the phase plan. Check off items as they're done.
See DEVLOG.md for the session log; run /log at the end of each session.

## About me
I'm learning to code. Explain what you change and why, in plain language.
Make small changes I can review, not big rewrites.

## Commands
- Activate venv: source .venv/bin/activate
- Run tests: pytest
- Open the dashboard: streamlit run app.py (Ctrl + C to stop)
- Load the CSV into the database (data/weather.db): python load.py ACK
- Fetch new reports from IEM, add them, re-run the rules: python update.py ACK
  (--force skips the 10-minute wait; IEM may answer "too many requests")
- Download and save the TAF forecast, then print it: python taf.py ACK
  (--force skips the 10-minute wait)
- Download and save NOAA's K-index (space weather): python kp.py
  (no station: Kp is planet-wide; --force skips the 10-minute wait)
- Run the rules and save conditions + issues: python flag.py ACK
  (add a minimums name if there's more than one set, e.g. example_student)
- Print a weather summary: python summarize.py ACK
  (ACK is the correct form; KACK or ack also work and are converted to ACK.
  With no station given, it uses ACK.)

## Rules
- Python 3, standard library first; ask before adding a dependency.
- Every new function gets a pytest test.
- Never commit data files or the database.

## Design decisions
- KACK is the only airport for now, but more will be added later.
- Never hard-code "ACK" in logic. Pass the station ID as a parameter
  (e.g. load_metars(station="ACK")).
- Airports and their runway headings live in a database table
  (airports, runways), not in code. The master copy is the hand-edited
  CSV files in reference/ (saved in git); load.py replaces those tables
  from the files on every run. Edit the files, never the tables directly.
- Rules in rules.py are pure functions (no files or database) that
  return True (issue), False (no issue), or None (can't tell because
  data is missing). When data is missing, lean toward safety: never
  report "fine" or VFR without the values to prove it.
- Exception: fog_risk returns a level ("high" = 0-1 F spread,
  "moderate" = 2-3 F, "none"), and only warns when the report isn't
  already IFR/LIFR. Its historical chance comes from fog_outlook_rates()
  run on the loaded data, never from hard-coded percentages. Word it as
  "in past reports like this", not as a forecast. The chance matches the
  report's wind sector (rules.wind_sector: north/east/south/west/calm/
  variable) when at least FOG_MIN_WIND_REPORTS (50) past reports match,
  otherwise it uses all reports at that level. A falling-spread trend
  rule was tested and didn't help at ACK, so it wasn't built.
- flag.py fills two tables: conditions (one row per report, VFR
  included) and issues (one row per problem, with a plain-English
  reason). Missing weather data is an issue ("Can't check ..."); a limit
  left blank in minimums skips that check. Re-running replaces the
  results for that station and pilot. Table definitions live in
  load.py's create_tables().
- The database (data/weather.db) is the main copy of the weather data;
  update.py keeps it current from IEM. Don't ask IEM more than once
  every 10 minutes, and never send anything identifying in requests.
  If a download fails, leave the data untouched and say why.
- Tests never use the internet: pass a fake fetch function instead.
  The app tests set KACK_OFFLINE=1 and KACK_DB to a test database.
- Dashboard verdicts (dashboard.verdict): UNKNOWN if the latest report
  is late; NO-GO for IFR/LIFR or any exceeded limit (below_minimums,
  wind, gust, crosswind); CAUTION for MVFR, fog risk, or a check that
  couldn't be done; GO only with no issues. Never show GO for old or
  missing data. Keep dashboard logic in dashboard.py (tested); app.py
  only displays it.
- Flight category colors (dashboard.CATEGORY_COLORS): VFR green, MVFR
  blue, IFR red, LIFR violet (not magenta: too close to IFR red). Light
  and dark versions were checked for color-blind separation, normal
  vision, and contrast; re-check before changing them. The chart shows
  shares per month, not counts, and ignores the category filter.
  Category names are drawn inside the oldest bar, only in sections tall
  enough to fit (dashboard.first_bar_labels), in white or near-black,
  whichever contrasts more (dashboard.label_text_color).
- TAFs (taf.py) come from aviationweather.gov and are saved in the tafs
  table, one row per TAF (raw text + decoded blocks as JSON), never in
  metars: forecasts must never be treated as observations. forecast_at()
  returns every possibility for a time (main forecast plus each TEMPO,
  PROB, or in-progress BECMG); checks use the worst one. Missing sky
  means category None, never VFR. TAFs are kept so forecast accuracy can
  be compared with METARs later.
- Space weather (kp.py): NOAA's planetary K-index, 3-hour periods
  (observed, estimated, predicted), saved in kp_index. It's planet-wide,
  so kp_index is the one weather table with no station column. A newer
  download replaces a saved period (predictions become measurements).
  kp_now() and highest_kp_ahead() return None when no saved period covers
  the time. dashboard.space_weather() warns at Kp 5+ (kp.STORM_KP, NOAA
  G1: GPS/HF radio may be disrupted). It is information only: it never
  changes the verdict, and "unknown" doesn't cause CAUTION. Show Kp with
  one decimal (4.67 is 4.7, not "5").
- Local time: each airport's time zone (e.g. America/New_York) is in
  reference/airports.csv, not in code. The dashboard shows local time with
  UTC beside it (dashboard.format_time); a blank or unknown zone means UTC
  only. Data and the database stay in UTC.
- Category colors in the UI: full-strength colors only behind large text
  (the status badge); table cells use a 35% tint (dashboard.CELL_TINT) so
  small text stays readable. Tables over app.COLOR_ROW_LIMIT rows aren't
  colored (styling is slow and runs on every click).
- The accent color (.streamlit/config.toml) is slate blue, not Streamlit's
  default red, so controls never look like an IFR warning.
- The Settings tab edits pilot limits through load.save_minimums(), which
  writes reference/minimums.csv (only that pilot's row, via a temporary
  file swapped in) and then reloads it with load_reference(). It never
  writes the minimums table directly. load.limit_problems() rejects values
  outside sensible ranges (likely typos). App tests set KACK_REFERENCE to a
  temporary copy so they never change the real reference files.
- Day/night: night is the FAA definition (14 CFR 1.1), sun center more
  than 6 degrees below the horizon (civil twilight), from
  rules.sun_elevation() and the airport's lat/lon in airports.csv. The
  visibility check uses vis_night_sm at night (vis_day_sm if that's
  blank) and the stricter of the two when day/night can't be told
  (rules.visibility_minimum). conditions.light stores day/night/NULL.
  sun_elevation is tested against published civil twilight times.
- Magnetic variation is stored with WEST as negative. True heading =
  magnetic heading + mag_var_deg.
- Crosswind: METAR wind directions are TRUE, so always convert runway
  headings with magnetic_to_true() before comparing. The crosswind rule
  uses the gust speed when there is one, picks the runway end with the
  least crosswind (then most headwind), and treats variable wind (no
  direction) as all crosswind.
- ACK runway headings (059/239/149/329 magnetic) and variation (14 W)
  are the FAA's published values (effective 26 Nov 2026). The
  example_student minimums are still placeholders; don't treat them as real.
- Pilot minimums (ceiling, visibility, max crosswind) are stored as
  data, not hard-coded, so each pilot can set their own.
- IFR is the official definition and stays fixed in code: ceiling
  below 1,000 ft OR visibility below 3 statute miles. It is not a
  pilot minimum. "Not IFR" doesn't mean OK to fly; that's what the
  pilot-minimums check is for.
- Station IDs are uppercase IEM IDs without the "K" prefix (ACK, not
  KACK or ack). Use this form everywhere: code, file names, and the
  database.
- Users may type a station in lowercase or as its ICAO code (kack,
  KACK). Always pass user input through normalize_station() in
  summarize.py, which converts it to the IEM ID (ACK). Don't write
  this conversion anywhere else.
- Data files are named data/{station}_metar.csv (e.g. data/ACK_metar.csv).
- Every database table that holds weather has a station column (except
  kp_index: Kp is planet-wide).
- The dashboard is a planning aid, not an official weather briefing;
  label it that way in the UI.
- Don't build multi-airport features yet; just don't block them.