# KACK Dashboard Dev Log

What I built, what broke, how I checked the AI, and what I learned. Newest session first.
One entry per work session. Claude Code adds entries when I run `/log`.

---

## Session 2: Phase 2 started (database and reference tables)

Started right after Phase 1, ahead of the Phase 2 schedule. Two of the Phase 2 roadmap items are done.

### Built
| Step | What I did | Result |
| --- | --- | --- |
| IFR fix | IFR now counts ceiling below 1,000 ft OR visibility below 3 mi (was ceiling only) | 393 → 452 IFR reports in the fall data. Commit 1fca220 |
| Dev log and roadmap | Added DEVLOG.md, the `/log` command, and ROADMAP.md; CLAUDE.md points to both | Commits 276c45c, c543e3d |
| load.py | Loads the CSV into SQLite (`data/weather.db`, `metars` table). One row per station + time, `M` stored as NULL, safe to re-run | Commit 3a92333 |
| Wider data | Re-downloaded Sep 1, 2025 to Nov 27, 2026 (15 months) so every season is included | 14,266 reports in the CSV, 14,264 in the database |
| Reference tables | `airports`, `runways`, `minimums` loaded from hand-edited CSVs in `reference/` (saved in Git) | Commit 39a1989. Headings and minimums are placeholders |

Tests: 13 → 24, all passing.

### Problems and fixes
| Problem | Cause | Fix | Lesson |
| --- | --- | --- | --- |
| README looked empty on GitHub | Browser was showing an old copy of the page | Refreshed; Claude confirmed it was 118 lines locally, in the commit, and on GitHub | Check the actual source before assuming it's broken |
| Two reports with the same time (e.g. Sep 14 11:50) | IEM includes an extra, incomplete copy of some reports | Database allows one row per station + time; keeps the first (complete) one and reports how many it skipped | Real data has duplicates; decide which to keep and say so out loud |
| Fall-only data gave a misleading picture | Weather changes a lot by season | Downloaded 15 months instead of 3 | More data changed the answer: IFR went from 17.6% to 25.8%, max wind from 36 to 48 kt |
| Runway headings and my limits unknown | Not in the data, and too important to guess | Claude asked me; I chose approximate headings and a placeholder, both clearly labeled, with the real numbers on the to-do list | Placeholders are OK if they're labeled and tracked |

### How AI was used and checked
- Claude Code wrote load.py, the reference tables, all the new tests, and the README/CLAUDE.md updates. It explained each design before writing code, and asked me about runway headings and minimums instead of guessing.
- **README check:** Claude followed the README step by step in a fresh copy of the project. The downloaded data matched mine byte for byte.
- **Database check:** SQL queries on `weather.db` matched numbers I already knew: date range, the Sep 26 36 kt gusting 54 kt max wind row, avg temp 57.8 F, 237 reports under 3 mi visibility.
- **No duplicates:** ran load.py twice; the second run added 0 reports.
- **Wider download check:** same columns, every month present, and all 2,569 original reports included unchanged. The old file was backed up before it was replaced.
- **My idea, checked with data:** I suggested more seasons would be more accurate. A by-season SQL query backed it up: winter is the windiest (max 48 kt), spring the foggiest (24% of reports under 3 mi), and fall the least restrictive.
- **Tests:** 24 pass, including one that loads the real `reference/` files to catch typos.

---

## Session 1: Phase 1 complete

From no coding tools to a working, tested project on GitHub in one afternoon, ahead of the Phase 1 target.

### Built
| Step | What I did | Result |
| --- | --- | --- |
| Tools | Installed Python 3.15, VS Code, Claude Code, Homebrew, GitHub CLI (Git was already there) | All working from Terminal |
| Git practice | Throwaway repo; practiced commit, branch, merge, push | github.com/DanielRWest/git-practice |
| Project repo | venv, .gitignore, README, CLAUDE.md | github.com/DanielRWest/kack-flight-dashboard |
| Data | Sep 1 to Nov 27 METARs for Nantucket from Iowa Environmental Mesonet | 2,569 reports (CSV, kept out of Git) |
| Summary script | Claude Code wrote summarize.py, then refactored it into functions with pytest tests | Prints temps, winds, IFR count |
| Design rules | Added Design decisions to CLAUDE.md for adding airports later | Commit f91a7a0 |
| Station setting | Removed the hard-coded airport; script takes a station ID | Works for ACK, other airports later |
| README | Setup and run instructions | Pushed; in sync with GitHub |

Script output: 2,569 reports, temperature 33 to 78 F (avg 57.8), wind avg 11.3 kt (max 36 kt), IFR in 452 reports (17.6%; 393 by ceiling alone before the visibility fix).

### Problems and fixes
| Problem | Cause | Fix | Lesson |
| --- | --- | --- | --- |
| `claude: command not found` after install | ~/.local/bin wasn't on the PATH | Added it to ~/.zshrc | PATH is the list of folders Terminal searches for commands |
| "no such file or directory" on the PATH fix | Left off `echo` | Re-ran the full line | Copy commands exactly |
| `brew: command not found` | Homebrew not installed; GitHub CLI site assumed it | Installed Homebrew, then `brew install gh` | Guides assume tools you may not have |
| `remote origin already exists` / Repository not found | First try used the literal word USERNAME | `git remote set-url origin <real URL>` | `git remote -v` shows where you push |
| Python was 3.9.6 | Old copy Apple ships with macOS | Installed 3.15 from python.org | Check versions first |

### How AI was used and checked
- Claude (project chat) walked me through setup and explained each command.
- Claude Code wrote summarize.py, the refactor, the tests, and the README, and made commits and pushes.
- I steered it with CLAUDE.md (context, rules, design decisions) and specific requests.
- **Rules caught a bug:** after I added design rules, Claude Code flagged that summarize.py hard-coded the airport and asked before fixing it. I approved the fix, with a test.
- **Sanity checks:** ~2,100 hourly reports expected over 88 days; 2,569 fits with special reports. 33 to 78 F fits Nantucket in fall. 15% IFR by ceiling (17.6% once visibility was added) fits a foggy island.
- **Tests:** pytest checks the math against a small fake CSV with known answers.
- **Spot check (max wind):** Found the 36 kt row in the raw CSV: **Sep 26, 06:53 UTC** (about 2:53 AM local). Wind from 050° at 36 kt gusting 54 kt, peak gust 56 kt, light rain and mist, 3 mi visibility, overcast at 600 ft. One report matched, which confirms the script's max of 36 kt.
- **Definition check (IFR):** Comparing the dev log to the code showed the script counts IFR by ceiling only, but real IFR is ceiling below 1,000 ft *or* visibility below 3 mi. Re-checking the data: 393 reports (15.3%) by ceiling only vs. 452 (17.6%) with visibility included, mostly fog with no low ceiling reported. Also learned "not IFR" doesn't mean OK for a student solo: 31% of reports were MVFR or worse. Fixed: the script now counts ceiling *or* visibility, with a new test (2 mi = IFR, exactly 3 mi = not IFR, missing = not IFR). 13 tests pass. The pilot-minimums check is on the to-do list below.

---

## To do (later expansion)
Each new piece gets a pytest test, per the rules in CLAUDE.md.

**"Can I fly?" check**
- [ ] Get my CFI's solo endorsement limits and put them in `reference/minimums.csv` in place of the `example_student` placeholder (3,000 ft, 5 mi, 15 kt wind, 20 kt gust, 8 kt crosswind).
- [ ] Pilot-minimums check: my own ceiling, visibility, wind, gust, and crosswind limits, stored as data (not code), so each report is flagged as within or outside them.
- [ ] Flight category for each report: VFR / MVFR / IFR / LIFR.
- [ ] Day vs. night: student visibility minimum is 3 mi by day but 5 mi at night, so the check needs sunrise/sunset times for ACK.
- [ ] Local time: the data is in UTC; show Eastern time (with daylight saving) in the dashboard.

**Wind and runways**
- [x] Airports, runways, and minimums tables, loaded from hand-edited files in `reference/`.
- [ ] Put the exact runway headings in `reference/runways.csv`: replace the approximate 60 / 240 / 150 / 330 with the magnetic headings from the FAA airport diagram for ACK, and change `approximate` to `no`.
- [ ] Check ACK's magnetic variation (currently -14.5, i.e. 14.5° W) on the current sectional chart and update `reference/airports.csv`.
- [x] Headwind and crosswind components for each runway. METAR winds are relative to true north but runway numbers are magnetic, so correct for magnetic variation.
- [x] Check crosswind limits against gusts too, not just steady wind.

**Seasons and statistics**
- [ ] Month and season breakdown (monthly flight category shares are now on the dashboard; seasons and wind/visibility still to do) (Winter = Dec to Feb, Spring = Mar to May, Summer = Jun to Aug, Fall = Sep to Nov): reports, IFR %, avg/max wind, visibility, for each month and season.
- [ ] Compare like with like: the data now has two falls (2025 and 2026) but one of every other season, so show each year separately or use averages, not raw counts.
- [ ] Have `summarize.py` read from the database instead of the CSV, so both tools use the same (de-duplicated) data.
- [ ] Fog trend rule: warn when the temperature/dew point spread is *shrinking* over several reports (e.g. 6 F to 2 F in two hours). Likely a better early warning than a single report's spread.
- [ ] Missing-hours check: account for gaps in the breakdown. 153 of 10,872 hourly reports are missing (1.4%), including a 4-day gap (2026-11-06 14:53 to 2026-11-10 16:54 UTC) and a 14-hour gap (2026-02-17 22:53 to 2026-02-18 12:53 UTC). Use percentages rather than raw counts, and flag months with big gaps.

**Data and app**
- [x] Auto-update from IEM: `update.py` fetches new reports, adds them, and re-runs the rules (at most every 10 minutes).
- [x] Late-report rule: `report_is_late()` (over 75 minutes old) and `describe_age()` in rules.py; `update.py` warns when the latest report is late.
- [x] Show the late-report warning prominently on the dashboard, instead of showing old conditions as current (the UNKNOWN verdict).
- [ ] Handle trace rainfall: `to_number()` would crash on "T" in the rain column (`p01i`); fix before summarizing rainfall.
- [x] SQLite database, with a station column on every weather table.
- [x] Streamlit dashboard, clearly labeled as a planning aid, not an official briefing.
- [ ] More airports (e.g. Martha's Vineyard, MVY) later. Don't build it yet, just don't block it.
- [ ] Flight planner: enter a destination airport and an ETA, and see the expected conditions there at that time, checked against my minimums (and the same for the departure airport at departure time). Needs: more airports (destination data, runways), TAF forecasts from aviationweather.gov (conditions at a future time come from forecasts, not reports), and a way to pick the TAF period that covers the ETA. Still a planning aid, not a briefing.

---

## Concepts learned
| Term | Plain meaning |
| --- | --- |
| PATH | List of folders Terminal searches for programs |
| Commit | One saved snapshot of the project, with a message |
| Branch / merge | Separate line of work; merging brings it back into main |
| Remote / push | The online copy (GitHub); push uploads commits to it |
| venv | Private copy of Python for one project |
| .gitignore | Files Git should never save |
| CLAUDE.md | Instructions Claude Code reads every session |
| CSV | Spreadsheet as plain text, commas between columns |
| pip / requirements.txt | Python's installer, and the list of libraries needed |
| pytest | Runs small checks proving code gives the right answers |
| METAR / IFR | Hourly airport weather report; IFR = ceiling below 1,000 ft or visibility below 3 mi |
| MVFR | Marginal VFR: ceiling 1,000 to 3,000 ft or visibility 3 to 5 mi; legal VFR but often below a student's limits |
| Personal minimums | A pilot's own weather limits, stricter than the legal ones (for students, set by the CFI's endorsement) |
| SQLite / database | A single file that stores data in tables you can search; built into Python |
| Table / primary key | Rows and columns, like a spreadsheet; the primary key is what makes each row unique (here, station + time) |
| NULL | SQL's word for "missing"; the database version of `M` |
| SQL query / JOIN | A question asked of the database (`SELECT ... WHERE ...`); a JOIN combines two tables, like runways with airports |
| UTC (Zulu) | The time zone METARs use; Eastern time is 5 hours behind in winter |
| Magnetic variation | The difference between true north and magnetic north (about 14.5° W at ACK). METAR winds are true and runways are magnetic |
| Slash command | A saved prompt in `.claude/commands/`, run by typing `/name` (like `/log`) |

## Demo-day talking points
- **Problem:** As a student pilot on Nantucket I check weather before every flight; this dashboard turns raw reports into clear go/no-go flags. A planning aid, not an official briefing.
- **Speed:** No tools to a tested script on GitHub in one afternoon.
- **Working with AI:** I wrote the rules, Claude Code wrote the code, I reviewed every change. My design rules made Claude find a flaw in its own earlier code.
- **Verification:** Tests with known answers, sanity checks against local knowledge, spot checks in raw data.
- **Built to grow:** Station ID is a setting, so adding Martha's Vineyard is new data, not new code.
