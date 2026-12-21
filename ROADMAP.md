# Roadmap

Build plan for the KACK flight conditions dashboard. Target: demo-ready by Dec 24, 2026.
Off Dec 12 to 15. Check off items as they're done.

## Phase 1: Set up and start (Nov 28 to Dec 4) - DONE Nov 28
- [x] Repo on GitHub, venv, CLAUDE.md, .gitignore
- [x] Download Sep 1 to Nov 27 KACK METARs (Iowa Environmental Mesonet CSV)
- [x] summarize.py loads and summarizes the CSV, with pytest tests
- [x] At least 5 commits

## Phase 2: Database, rules, tests (Dec 5 to Dec 11)
Learn: SQL basics (SQLBolt lessons 1 to 12), sqlite3 from Python, pytest, debugging with breakpoints.
- [x] `load.py`: create SQLite tables and load the CSV into a `metars` table (with a station column)
- [x] `airports` and `runways` tables (KACK: runways 6/24 and 15/33) and a `minimums` table for pilot limits
- [x] Issue rules as pure functions in `rules.py`, at least 3 of:
  - flight category MVFR / IFR / LIFR (low ceiling or visibility)
  - gusts over the pilot's limit
  - crosswind over the pilot's limit for the best runway
    (METAR wind is TRUE degrees, runways are MAGNETIC; Nantucket variation is about 14 to 15 degrees W; test this)
  - temperature/dew point spread under 3 C (fog risk)
  - missing or late reports
- [x] Save flagged reports to an `issues` table with the reason for each
- [x] Tests for the import and every rule (aim for 8+ tests)
- [x] Be able to query issues with SQL
- [x] Everything committed and pushed by Dec 11

Done when: `pytest` passes with 8+ tests and issues can be queried with SQL.

## Break (Dec 12 to Dec 15)
Nothing.

## Phase 3: Dashboard and harness study (Dec 16 to Dec 20)
Learn: Streamlit basics, APIs and HTTP, Anthropic's harness articles, one Agent SDK demo.
- [x] `app.py` Streamlit page: today's go/no-go status, table of flagged reports with reasons, chart, filters
- [x] Label it "planning aid, not an official weather briefing"
- [ ] Optional stretch: live METAR/TAF from the aviationweather.gov Data API
- [x] Optional stretch: NOAA planetary K-index, flag Kp 5+ (GPS/HF radio disruption)

Done when: `streamlit run app.py` shows the dashboard with real flags.

## Phase 4: Polish and demo (Dec 21 to Dec 24)
- [x] README with setup steps and an architecture diagram
- [x] Clean up code, all tests green
- [x] Record a demo: https://youtu.be/UOuEDvx6qSY (dashboard tour, and why I chose this range of historical data)
- [ ] A friend can run the project from the README
- [ ] Dec 24 is buffer only

## Architecture (target)
CSV -> load.py -> SQLite (metars, airports, runways, minimums) -> rules.py -> issues table -> app.py (Streamlit)
