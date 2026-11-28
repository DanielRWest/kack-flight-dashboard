# KACK Dashboard Dev Log

What I built, what broke, how I checked the AI, and what I learned. Newest session first.
One entry per work session. Claude Code adds entries when I run `/log`.

---

## 2026-11-28: Phase 1 complete

From no coding tools to a working, tested project on GitHub in one afternoon (about 2:30 to 4:30 PM ET), six days ahead of the Dec 4 target.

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
- [ ] Headwind and crosswind components for each runway. METAR winds are relative to true north but runway numbers are magnetic, so correct for magnetic variation.
- [ ] Check crosswind limits against gusts too, not just steady wind.

**Seasons and statistics**
- [ ] Month and season breakdown (Winter = Dec to Feb, Spring = Mar to May, Summer = Jun to Aug, Fall = Sep to Nov): reports, IFR %, avg/max wind, visibility, for each month and season.
- [ ] Compare like with like: the data now has two falls (2025 and 2026) but one of every other season, so show each year separately or use averages, not raw counts.
- [ ] Have `summarize.py` read from the database instead of the CSV, so both tools use the same (de-duplicated) data.

**Data and app**
- [ ] Handle trace rainfall: `to_number()` would crash on "T" in the rain column (`p01i`); fix before summarizing rainfall.
- [ ] SQLite database, with a station column on every weather table.
- [ ] Streamlit dashboard, clearly labeled as a planning aid, not an official briefing.
- [ ] More airports (e.g. Martha's Vineyard, MVY) later. Don't build it yet, just don't block it.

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

## Demo-day talking points
- **Problem:** As a student pilot on Nantucket I check weather before every flight; this dashboard turns raw reports into clear go/no-go flags. A planning aid, not an official briefing.
- **Speed:** No tools to a tested script on GitHub in one afternoon.
- **Working with AI:** I wrote the rules, Claude Code wrote the code, I reviewed every change. My design rules made Claude find a flaw in its own earlier code.
- **Verification:** Tests with known answers, sanity checks against local knowledge, spot checks in raw data.
- **Built to grow:** Station ID is a setting, so adding Martha's Vineyard is new data, not new code.
