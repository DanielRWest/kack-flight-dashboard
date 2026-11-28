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
- Load the CSV into the database (data/weather.db): python load.py ACK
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
- Magnetic variation is stored with WEST as negative. True heading =
  magnetic heading + mag_var_deg.
- ACK runway headings and the example_student minimums are placeholders
  until replaced with real numbers; don't treat them as exact.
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
- Every database table that holds weather has a station column.
- The dashboard is a planning aid, not an official weather briefing;
  label it that way in the UI.
- Don't build multi-airport features yet; just don't block them.