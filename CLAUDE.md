# KACK Flight Conditions Dashboard

Dashboard for Nantucket airport (KACK) weather. It imports METAR reports from
Iowa Environmental Mesonet as CSV, stores them in SQLite, flags conditions
(e.g. IFR ceilings, strong crosswinds), and shows them in Streamlit.

## About me
I'm learning to code. Explain what you change and why, in plain language.
Make small changes I can review, not big rewrites.

## Commands
- Activate venv: source .venv/bin/activate
- Run tests: pytest

## Rules
- Python 3, standard library first; ask before adding a dependency.
- Every new function gets a pytest test.
- Never commit data files or the database.

## Design decisions
- KACK is the only airport for now, but more will be added later.
- Never hard-code "ACK" in logic. Pass the station ID as a parameter
  (e.g. load_metars(station="ACK")).
- Airports and their runway headings live in a database table
  (airports, runways), not in code.
- Pilot minimums (ceiling, visibility, max crosswind) are stored as
  data, not hard-coded, so each pilot can set their own.
- Data files are named data/{station}_metar.csv.
- Every database table that holds weather has a station column.
- The dashboard is a planning aid, not an official weather briefing;
  label it that way in the UI.
- Don't build multi-airport features yet; just don't block them.