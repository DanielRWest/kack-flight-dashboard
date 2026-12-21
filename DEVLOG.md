# KACK Dashboard Dev Log

What I built, what broke, how I checked the AI, and what I learned. Newest session first.
One entry per work session. Claude Code adds entries when I run `/log`.

---

## Session 9: Demo recorded, README updated

Recorded the demo video and brought the README and roadmap up to date. No program code changed.

### Built
| Step | What I did | Result |
| --- | --- | --- |
| Demo video | Toured the whole dashboard, showed it working, and explained why I chose this range of historical data | https://youtu.be/UOuEDvx6qSY |
| README | Added a Demo section; corrected the test count and example output | 215 → 217 tests; crosswind example 2,667 → 2,723 |
| ROADMAP | Checked off code cleanup and the demo | Still open: a friend runs the project from the README |

Tests: 217, all passing.

### Problems and fixes
| Problem | Cause | Fix | Lesson |
| --- | --- | --- | --- |
| README numbers were out of date | Session 8 added 2 tests and changed the runway headings, but the README wasn't updated | Re-ran the scripts and copied the new numbers | When results change, check the docs that quote them |

Nothing went wrong in the demo.

### How AI was used and checked
- **Claude did:** found the outdated numbers and wrote the README, roadmap and dev log updates.
- **I did:** planned and recorded the demo, and told Claude what it covered.
- **Checks:** ran all the tests; recalculated the example numbers in a temporary database, leaving the real one alone; checked that the video link opens.

---

## Session 8: FAA runway data and code cleanup (I wrote the fixes)

Replaced the placeholder runway headings and magnetic variation with the FAA's numbers. Then Claude read the whole project for cleanup and found a crash bug plus three tidy-ups; I wrote the fixes and tests myself, with Claude reviewing each step. From now on, commits go straight to `main` (no branches unless I ask).

### Built
| Step | What I did | Result |
| --- | --- | --- |
| FAA runway data | Runways 059 / 239 / 149 / 329 magnetic (were approximate 60 / 240 / 150 / 330), variation 14° W (was 14.5° W), from AirNav (FAA data effective 26 Nov 2026). Docs and CLAUDE.md updated | Commit 4eacf5e, merged as PR #4 (5d7e52f) |
| Re-ran the rules | Runway 6 is now 45° true instead of 45.5° | Crosswind flags 2,765 → 2,824: reports right at my 8 kt limit tipped over |
| Cleanup review | Claude read all ~2,700 lines of program code and listed 4 items; I picked the order | 1 crash bug, 3 tidy-ups |
| Crash fix | I wrote a test, watched it fail with the crash, then fixed `flag.py`: a low ceiling with missing visibility now says "visibility not reported" | Commit 53007fc |
| Tidy-ups | One category list (dashboard borrows `rules.CATEGORIES`), `{station}` instead of "ACK" in two dashboard messages, two comments fixed, a test name spelling fixed | Commit 8d9d04a |
| `download_problem()` | One shared function for "too many requests" / "having trouble" messages, replacing 3 copies in `update.py`, `taf.py`, `kp.py`; IEM now also gets the "having trouble" message | Commit b7344f1 |
| `summarize.py` IFR copy | Postponed; see the to-do list | Not done |

Tests: 215 → 217, all passing.

### Problems and fixes
| Problem | Cause | Fix | Lesson |
| --- | --- | --- | --- |
| Claude made a branch and a pull request without asking | Its general habit, not how this project works | I chose "straight to main"; Claude saved that for future sessions | Say how you want to work; check project history first |
| `TypeError` formatting `None` | Reason text used `{vis:g}` when visibility was missing | `if`/`else` to pick the words first | A missing value can't be formatted as a number |
| `SyntaxError` in my test | Mixed quotes: `["category']` and an extra `"]` | Matched the quotes | Same quote mark on both ends |
| Would-be `NameError` and `KeyError` | `elevate_report`, `flight_catagory` | Fixed spelling | A typo can make a test fail for the wrong reason |
| `ValueError: too many values to unpack` | Used `return` where I meant `=`, so the function quit early with just text | Changed to `vis_text = ...` | `return` ends the whole function |
| `SyntaxError` at `else:` | `else` indented further than its `if` | Lined them up | `if` and `else` start in the same column |
| Edits not reaching the files (twice) | Changes weren't saved in the editor; file permissions were fine | Saved again (Cmd + S) | Check for the unsaved dot on the tab |
| `AttributeError: 'URLError' object has no attribute 'code'` | I wrote `URLError` where it should be `HTTPError` | Fixed, after my test caught it on purpose | "No internet" errors have no error number |
| Test expected `"no internet"` | `str()` of a URLError is `<urlopen error no internet>` | Fixed the expected text | Check what Python really prints |
| `IndentationError: unexpected indent` | 9 spaces instead of 8 in `kp.py` | Removed a space | One space matters |
| Failed downloads would have looked "skipped" | I deleted one line too many (`result.update(...)`) in `kp.py` and `taf.py` | Put it back | When replacing a block, check the lines just after it |
| Claude committed `53007fc` while my test-name fix was still unsaved | Timing | Went into the next commit | Run `git status` before committing |

### How AI was used and checked
- **Claude did:** looked up the FAA runway data, updated the reference files and docs, reloaded the database, read the whole codebase, and found the bug (and proved it with a made-up report before telling me).
- **I did:** wrote both new tests, the crash fix, all the tidy-ups, and `download_problem()`, and switched the three files over to it. Claude gave hints with blanks to fill in and reviewed my changes after each save.
- **I decided:** straight to `main` from now on; the wording "visibility not reported"; postpone the `summarize.py` change.
- **Checks:**
  - FAA numbers agree with each other: 059 magnetic − 14 = 045 true, the FAA's own true heading.
  - Both new tests failed first for the right reason (`TypeError`, then `AttributeError`) before passing.
  - Existing tests checked that the IEM, aviationweather.gov and NOAA messages stayed word for word the same.
  - Looked at the 13 real reports with missing visibility: 12 end in `$` (the station needs maintenance). The Feb 23 2026 14:28 snowstorm report had no visibility but `R24/2000V2800FT` (about half a mile along runway 24), and the dashboard correctly said "unknown", not VFR.

---

## Session 7: README for newcomers, and space weather (K-index)

Rewrote the README so a newcomer can run the project, and had a fresh Claude agent with no project knowledge test it. Then I added NOAA's space weather K-index; I wrote its time-window functions and their tests myself. Both were merged through pull requests (#2 and #3).

### Built
| Step | What I did | Result |
| --- | --- | --- |
| README rewrite | New opening, "How it works" text diagram, 8-step Quick start (clone to dashboard), detailed sections reordered | Commit 39da9f8 |
| Fresh-agent test | A Claude agent that knew nothing about the project followed only the README, in a separate folder | Worked end to end (181 tests passed, dashboard ran); it listed 12 problems |
| README fixes | I fixed the stale example numbers and added notes for beginner snags; Claude added Windows steps (untested) | Merged as PR #2 (bf31b61) |
| `kp.py` | Downloads NOAA's K-index into a new `kp_index` table (at most every 10 minutes; a failed download leaves the data alone) | Commit b5af1c1 |
| `kp_now()`, `highest_kp_ahead()` | I wrote both, plus 10 tests | Same commit |
| Dashboard line | `space_weather()`: a quiet note, a warning at Kp 5+, "unknown" if nothing covers now. Information only (my decision): never changes the verdict | Commit 05bac9a |
| Docs | CLAUDE.md design decision, README section, ROADMAP: K-index and README checked off | Commit 29a8aee, merged as PR #3 |

Tests: 181 → 215, all passing.

### Problems and fixes
| Problem | Cause | Fix | Lesson |
| --- | --- | --- | --- |
| README said 2 duplicate reports were skipped; the fresh run skipped 0 | IEM has removed the duplicates since my download | Updated the example and dropped the duplicates paragraph | Example output goes stale; re-check it on fresh data |
| `flag.py` example 49 too high (5,296 vs 5,247) | Written before my Session 5 visibility-limit fix | Updated | Same |
| My first fixes had 14,266 instead of 14,264, and missed the `summarize.py` numbers | Mixed up the CSV count and the database count | Claude checked against a throwaway database; I fixed them | Check numbers against real output, not memory |
| What I typed wasn't blue like Claude's text; the 3 git commands showed as one sentence | No backticks, and no ``` code block | Added both | Backtick key is under Esc, not the apostrophe |
| `SyntaxError: expected ':'` | No colon after `def kp_now(...)` | Added it | Every `def` line ends with `:` |
| `kp_now` returned the whole period | `return period` instead of `period["kp"]` | Fixed | Return just the value asked for |
| `highest_kp_ahead` used `hours` without defining it | Left `hours=24` off the `def` line | Added it | Same kind of NameError as Session 6 |
| `<=` / `>=` counted periods that only touch the window | Edge rule | Changed to `<` / `>` | The start counts; the end doesn't |
| `SyntaxError: trailing comma` in the test imports | A comma at the end of the line | Removed it | Read the line pytest points to |
| Claude's mistakes: two SQL commands in one string; a test expecting the 10-minute wait to end at minute 20 instead of 19 | — | Split the SQL; fixed the test | An existing test (the table list) also caught the new table |

### How AI was used and checked
- **Claude wrote:** the README rewrite and Windows steps, NOAA download and saving, the dashboard line, page tests, and the docs. It also ran the fresh-agent README test.
- **I wrote:** `kp_now`, `highest_kp_ahead`, and all 10 of their tests. I worked out each expected answer on a timeline before running anything. I also made the README fixes.
- **I decided:** Kp is information only, and "unknown" doesn't cause CAUTION; Mac first with Windows notes; split the coding.
- **Checks:**
  - Example numbers re-checked in a throwaway database built from the agent's fresh download.
  - Five edge mistakes were made on purpose in a scratch copy, and each was caught by exactly one of my tests.
  - A page test proves a Kp 6 warning leaves the verdict at GO.
  - "Up to 2.0" looked low, so we checked the table: the 3.67 is on Dec 13, outside the 24 hours.
  - Ran the dashboard: no errors in its log.

---

## Session 6: One LIMITS dictionary (my first refactor and pull request)

Read through `summarize.py` to understand how it works, then did my first refactor myself: merged two dictionaries that had to be kept in sync into one. I did it on its own branch, proved my new test catches mistakes, and merged it through a GitHub pull request.

### Built
| Step | What I did | Result |
| --- | --- | --- |
| Code reading | Worked through `summarize.py`: `icao_id` (adds the "K" aviationweather.gov needs), `data_path`, `fmt`, `main` | Understood how the station ID flows from the command line to the CSV file |
| Branch | Updated `main` and made a separate branch, `merge-limit-dicts`, so `main` stayed safe while I worked | Started from 179 passing tests |
| `LIMITS` | Wrote one `LIMITS` dictionary: `(name, lowest, highest, unit)` for each pilot limit, replacing `LIMIT_RANGES` and `LIMIT_NAMES` | All six entries matched the old values |
| `limit_problems()` | Unpacked the tuple in the loop (`label, low, high, unit`) instead of looking up a second dictionary | Same error messages, word for word |
| `dashboard.py` | Rewrote `checks_turned_off()` to read labels from `LIMITS`, using `_` for the parts it doesn't need | Test passed |
| Clean-up | Deleted the old dictionaries, updated the comment, fixed spacing | `load.py` 9 lines shorter |
| Tests | Wrote two tests: every limit has a name, unit and low < high; and `LIMITS` matches the minimums table's columns exactly | Commit d0d9fa1 |
| Merge | Pushed the branch, merged it as pull request #1 on GitHub, pulled it into `main`, deleted the local branch | Commit c2d76ba |

Tests: 179 → 181, all passing.

### Problems and fixes
| Problem | Cause | Fix | Lesson |
| --- | --- | --- | --- |
| `ImportError: cannot import name 'LIMITS'` | I ran my check of how `LIMITS` should behave before writing it | Wrote the dictionary; the same command then printed `6 ('Highest gust', 1, 60, 'kt')` | Decide what the result should be, then build it |
| `SyntaxError` in `load.py` | The pytest command got pasted onto the end of a code line | Deleted everything after the last `)` | Read the line pytest points to |
| Fix didn't take | The file wasn't saved yet | Saved (Cmd + S) | Tests only see saved files |
| `NameError: name 'LIMITS' is not defined` in my new tests | The test file didn't import `LIMITS` or `REFERENCE_TABLES` | Added both to the `from load import (...)` list | Each file only knows the names it imports |
| **Experiment:** I misspelled `max_gust_kt` as `max_gusts_kt` on purpose | To check whether my second test would notice | It failed and named both spellings; two other tests caught it only indirectly. Fixed the spelling | A test is only useful if it can fail; break the code on purpose to prove it |

### How AI was used and checked
- **I wrote the code myself:** the `LIMITS` dictionary, the changes to `limit_problems()` and `checks_turned_off()`, deleting the old dictionaries, and both new tests. The second test (matching the reference table) was my idea.
- **Claude Code** explained the existing code, ran the commands and tests I asked for, pointed to the cause of each error, and checked my work (all six values matched, no leftover uses of the old names). It also made the commit and pushed the branch when I asked.
- **Checks:** I ran single tests with `-k` after each step, the full suite at the end, and my original `python -c` check. I also deliberately broke the code to prove my test catches it.

---

## Session 5: Fog trend tested, wind-aware fog risk

Took the fog trend rule from the to-do list, tested it on the data first, and built something better instead.

### Built
| Step | What I did | Result |
| --- | --- | --- |
| Fog trend test | Checked whether a *falling* temperature/dew point spread predicts IFR better than the current spread alone (2- and 3-hour look-back) | Barely: at a 4–6°F spread, 9–12% falling vs 10% steady. Not built |
| Wind-aware fog risk | The fog warning's "in past reports like this" chance now matches the wind direction (north/east/south/west/calm/variable), from the data, with at least 50 matching reports or it uses the overall chance | Commit 7ec5417. Moderate risk: 40% with east wind vs 15% west, 9% calm |
| Placeholder note | The note under the status card now says to change limits in the Settings tab instead of editing the file | Commit 878ba29 |

Tests: 175 → 179, all passing.

### Problems and fixes
| Problem | Cause | Fix | Lesson |
| --- | --- | --- | --- |
| The to-do note expected a shrinking spread to be "a better early warning" | It mostly suits radiation fog (still, clear nights); Nantucket's fog seems to come with the wind instead | Tested before building; built a wind-aware chance instead | Test an idea on the data before building it |
| Claude guessed south wind would be riskiest | A guess about sea fog | The data said east (40%) and calm was lowest (9%) | Check the explanation too, not just the idea |
| Total issues changed (gust and crosswind +1 each) when only the fog wording should have | Two new reports had arrived; one had 21 kt gusts | Traced every change: fog warnings the same (3,336), minimums −49 from my corrected 3 mi day limit, +1/+1 from the new report | Explain every number that moves |
| The placeholder note told me to edit the file | Limits are now changed in the Settings tab | Reworded it, kept the warning | Update instructions when the way of doing things changes |
| `example_student`'s notes were cleared in `minimums.csv`, which turns off the placeholder warning while the limits are still examples | Edited in the Settings tab | Claude flagged it; I chose to keep the change and committed it with this log | A warning that hides itself needs careful handling |

### How AI was used and checked
- **Claude Code wrote** two read-only analysis scripts, the wind-aware fog rule, and the tests. It showed me the numbers before building anything.
- **I made the choices:** wind-aware fog risk instead of the trend rule, rewording the placeholder note instead of removing it, and keeping the cleared notes.
- **Checks:**
  - The fog warning count was unchanged (3,336); only the wording changed.
  - Every other count change was traced to a cause.
  - Small groups (under 50 reports) fall back to the overall chance, so no percentage comes from a handful of reports.
  - Tests cover the wind quarters and their edges.
- **Caveat:** this is 15 months from one station. It's a pattern, not a forecast, and the warning still says "in past reports like this".

---

## Session 4: Live TAFs, dashboard redesign, limits editor, day/night

Started Phase 3's live-weather stretch item, then focused on making the dashboard easier to use. The flight planner was started but put back on the to-do list.

### Built
| Step | What I did | Result |
| --- | --- | --- |
| TAFs | `taf.py` downloads aviationweather.gov TAFs into a new `tafs` table (one row per TAF, kept for future accuracy checks) and reads the forecast for any time; TEMPO/PROB/BECMG are separate possibilities and the worst counts | Commit 879647b |
| Forecast on dashboard | Forecast table, raw TAF, expired warning; downloads automatically at most every 10 minutes, failed tries included | Commit 879647b (later moved under the latest report) |
| Trace rain | `to_number("T")` counts trace (under 0.01 in) as 0 instead of crashing; ticked two to-do items that were already done | Commit 23510fb |
| Dashboard redesign | ACK picker in the heading, Refresh button in the status bar, at-a-glance wind/visibility/ceiling/temp, plain-English weather, local time next to UTC (time zone in `airports.csv`), colored category badge and table tints, slate-blue accent, Settings tab | Commit 5d243c6 |
| Limits editor | Settings tab form saves a pilot's limits to `reference/minimums.csv`, rejects likely typos, then re-runs the rules | Commit c5e3923 |
| Day/night | Sun position worked out for each report; the night visibility limit applies from the end of evening civil twilight to the start of morning civil twilight (FAA definition) | Commit 6c884ef |

Tests: 93 → 175, all passing.

### Problems and fixes
| Problem | Cause | Fix | Lesson |
| --- | --- | --- | --- |
| First TAF download failed (HTTP 504) | aviationweather.gov timed out | Plain-English message, saved data untouched | Free services fail sometimes; plan for it |
| I wanted TAFs saved without a new table | The only place was `metars`, where forecasts would be treated as real weather (verdict, IFR stats) | One small `tafs` table | Keep forecasts and observations apart |
| Dashboard said the last report was 6 hours old | The Nantucket station stopped reporting at 10:53 UTC; a second source (aviationweather.gov) showed the same | Nothing to fix: the verdict correctly said UNKNOWN | Check a second source before blaming the code |
| Dashboard would retry a down website on every click | Only successful downloads counted toward the 10-minute wait | Failed attempts count too | A page that reloads on every click can overload a server |
| Streamlit's red accent looked like an IFR warning | Default theme color | Slate-blue accent, contrast checked | Colors carry meaning |
| MVFR text on full blue failed the readability check (4.26:1) | Bright blue is too light for small text | Tinted table cells; full color only behind the large badge | Change how a color is used, not the checked colors |
| Coloring 23,000 issue rows added about 1 second to every click | Styling every cell is slow | Colors only when 2,000 rows or fewer, with a note | Measure before adding polish |
| Colored table ignored the date format | A styled table shows its own text | Format the date as part of the styling | Check how tools combine features |
| ImportError after an update | The running dashboard kept an old copy of `dashboard.py` | Restarted it | Restart after changing helper files |
| Limits list would show a 1.5 mi limit as "2 mi" | Claude rounded every limit | Kept fractions, added a test | Rounding can misstate a safety limit |
| A test claimed to check colors but couldn't see them | The test tool only sees the data, not the styling | Removed the test | A test shouldn't claim more than it checks |
| Naval Observatory sun-times service didn't answer | Service unreachable | Used sunrise-sunset.org | Have a second source |
| Saved limits had day 5 mi / night 3 mi | Day and night swapped | Claude flagged it; I fixed it in Settings (3 day / 5 night) | Read limits back after saving |

### How AI was used and checked
- **Claude Code wrote** `taf.py`, the dashboard changes, the limits editor, the day/night rules, and all the tests. It explained each plan before changing files.
- **I made the choices:** worst case for TEMPO/PROB, one TAF table, trace = 0, the civil-twilight definition of night, the layout (forecast under the report, airport picker in the heading, Settings tab on the right), and putting the flight planner off.
- **TAF check:** Claude compared each forecast period with the raw TAF by hand; all 6 matched, including an exact-boundary MVFR (3 mi, 1,000 ft).
- **At-a-glance check:** the new numbers matched the raw METAR (`14012KT 9SM -RA OVC070 12/11` → 140° at 12 kt, 9 mi, 7,000 ft, 53/51°F, light rain).
- **Day/night check:**
  - At each published civil-twilight time on two dates, the formula puts the sun at -6.0°, to within about 10 seconds.
  - Issue counts were identical before and after (23,120) with equal day and night limits.
  - Night share runs from 32% (June) to 58% (December).
  - With 3/5 limits, 395 night reports at 3–5 mi are now flagged.
- **Safety in tests:**
  - Tests never use the internet (fake downloads).
  - Tests never touch the real reference files (`KACK_REFERENCE` points to a temporary copy); the real `minimums.csv` was confirmed unchanged.
  - A test confirms Refresh forces a download only once.
- **Visual check:** Claude can't see the page, so I sent screenshots. That caught the arrow squeezed against "ACK" and a misleading "↑" before the report age.
- **Claude's slip:** it once ran the dashboard script outside Streamlit by accident. Harmless (a normal rate-limited weather check), but it switched to the test tool afterwards.

---

## Session 3: Phase 2 finished, dashboard built

Finished every Phase 2 item, then built the Phase 3 dashboard: auto-updating data, a go/no-go status card, and a History tab.

### Built
| Step | What I did | Result |
| --- | --- | --- |
| Rules | `rules.py`: flight category (VFR/MVFR/IFR/LIFR), below minimums, wind, gusts, fog risk | Commit 049882d |
| Crosswind | True/magnetic conversion, best runway, gusts counted, variable wind treated as all crosswind | Commit 85e23e6 |
| Issues | `flag.py` saves a `conditions` row for every report and an `issues` row per problem, with a plain-English reason; SQL query examples in the README | Commit 0ec76e1; Phase 2 complete (23e1d0d) |
| Auto-update | `update.py` fetches new reports from IEM, adds them, re-runs the rules (at most every 10 minutes); late-report rule (over 75 minutes old) | Commit f72157a; 57 new reports on the first run |
| Dashboard | `app.py` (Streamlit): planning-aid banner, verdict GO / CAUTION / NO-GO / UNKNOWN, category, age, best runway, crosswind, reasons, raw METAR | Commit 85b1862 |
| History tab | Monthly flight category chart with a table toggle, issues table with issue checkboxes, labels inside the oldest bar only where they fit | Commit ba33950 |
| Dev log | Sessions numbered instead of dated; `/log` updated to match | Commit 4dfa531 |

Tests: 24 → 93, all passing.

### Problems and fixes
| Problem | Cause | Fix | Lesson |
| --- | --- | --- | --- |
| Fog risk flagged 60% of reports | Nantucket's air is humid most of the time, so a 3 C spread is common | Two levels (high 0-1 F, moderate 2-3 F), only when not already IFR, plus the historical chance of IFR within 3 hours | A rule that fires all the time drowns out the useful ones |
| Claude said fog risk "caught 3,629 of 3,630" fog reports | Circular: the station uses the same spread to decide when to report mist/fog | Claude corrected it and ran a fairer test: does a small spread come *before* IFR? (42% high, 24% moderate, 4% no warning) | Check that a test isn't just measuring the same thing twice |
| "No warning" baseline looked like 35% | It included reports that were already IFR | Left those out; real baseline 4% | Compare like with like |
| A test called its made-up storm "the real one" | The real Sep 26 storm's wind was from 050, not 270 | Fixed the comment | Test descriptions should be accurate too |
| IEM refused a forced update: HTTP 429 | IEM limits how fast you can download | Plain-English message; normally checks at most every 10 minutes | Be polite to free services |
| Date filter could include an extra day | A pandas date was written as "2026-11-30T00:00", which compares wrongly against report times as text | Plain Python date math, plus a test that the end date is respected | Text comparisons of dates need the exact same format |
| Standard LIFR magenta too close to IFR red | Failed the normal-vision color check in both modes | LIFR is violet instead (passes every check) | Check colors with math, not by eye |
| Color checker needs Node.js, which isn't installed | Tool was written in JavaScript | Claude rewrote the same math in Python and confirmed it matches the documented results | Verify a rewritten tool against known answers |

### How AI was used and checked
- Claude Code wrote rules.py, flag.py, update.py, dashboard.py, app.py and all the tests, explaining each design first. I chose the options (fog levels, auto-update, tab layout, checkboxes, label behavior) and reviewed the dashboard in my browser.
- **Rule checks on real data:** IFR + LIFR = 3,676, matching summarize.py's 3,677 once its double-counted Apr 3 duplicate is removed. Issue counts matched the rule checks exactly, plus the "can't check" rows for missing data.
- **Crosswind:** a test fails if the true/magnetic conversion is ever skipped; skipping it would have changed the answer on about 100 reports.
- **Missing reports:** found 153 missing hourly reports, including a 4-day gap (2026-11-06 to 2026-11-10). Added to the to-do list.
- **Update safety:** tests use a fake IEM, so they never need the internet; a failed download leaves the data untouched.
- **Dashboard:** offline page tests check the banner, every verdict, the tabs, the toggle and the checkboxes. The verdict never says GO for old or missing data.
- **My ideas added to the to-do list:** a flight planner (destination conditions at my ETA), and more seasons of data (done in Session 2).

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
- [x] Pilot-minimums check: my own ceiling, visibility, wind, gust, and crosswind limits, stored as data (not code), so each report is flagged as within or outside them.
- [x] Change pilot limits from the dashboard: edit a student's ceiling, visibility (day/night), wind, gust, and crosswind limits in the Settings tab instead of editing `reference/minimums.csv` by hand. `reference/minimums.csv` stays the master copy, so the Settings tab should save to that file and reload it (not change the database table directly), then re-run the rules. Check that values make sense (e.g. no negative numbers) before saving.
- [x] Flight category for each report: VFR / MVFR / IFR / LIFR.
- [x] Day vs. night: the visibility check uses the night limit at night (FAA definition: end of evening civil twilight to start of morning civil twilight), worked out from the sun's position at ACK. Unknown location: the stricter limit.
- [x] Local time: the dashboard shows the airport's local time (time zone in `reference/airports.csv`) next to UTC. The History date filter is still in UTC.

**Wind and runways**
- [x] Airports, runways, and minimums tables, loaded from hand-edited files in `reference/`.
- [x] Put the exact runway headings in `reference/runways.csv`: FAA magnetic headings 059 / 239 / 149 / 329 (were approximate 60 / 240 / 150 / 330).
- [x] Magnetic variation: FAA data says 14° W, so -14 in `reference/airports.csv` (was -14.5).
- [x] Headwind and crosswind components for each runway. METAR winds are relative to true north but runway numbers are magnetic, so correct for magnetic variation.
- [x] Check crosswind limits against gusts too, not just steady wind.

**Seasons and statistics**
- [ ] Month and season breakdown (monthly flight category shares are now on the dashboard; seasons and wind/visibility still to do) (Winter = Dec to Feb, Spring = Mar to May, Summer = Jun to Aug, Fall = Sep to Nov): reports, IFR %, avg/max wind, visibility, for each month and season.
- [ ] Compare like with like: the data now has two falls (2025 and 2026) but one of every other season, so show each year separately or use averages, not raw counts.
- [ ] Have `summarize.py` read from the database instead of the CSV, so both tools use the same (de-duplicated) data.
  - Smaller first step: have `summarize.py` borrow `rules.lowest_ceiling` and `rules.flight_category` instead of its own copy (same answers; existing tests cover it).
- [x] Fog trend rule: tested on the data and **not built**: at the same current spread, a falling spread barely changed the chance of IFR within 3 hours (4-6 F spread: 9-12% falling vs 10% steady). Wind direction mattered much more (2-3 F spread: 39% with east wind vs 15% west, 9% calm), so the fog risk chance now matches the wind direction instead.
- [ ] Missing-hours check: account for gaps in the breakdown. 153 of 10,872 hourly reports are missing (1.4%), including a 4-day gap (2026-11-06 14:53 to 2026-11-10 16:54 UTC) and a 14-hour gap (2026-02-17 22:53 to 2026-02-18 12:53 UTC). Use percentages rather than raw counts, and flag months with big gaps.

**Data and app**
- [x] Auto-update from IEM: `update.py` fetches new reports, adds them, and re-runs the rules (at most every 10 minutes).
- [x] Late-report rule: `report_is_late()` (over 75 minutes old) and `describe_age()` in rules.py; `update.py` warns when the latest report is late.
- [x] Show the late-report warning prominently on the dashboard, instead of showing old conditions as current (the UNKNOWN verdict).
- [x] Handle trace rainfall: `to_number()` now counts "T" (trace) as 0 instead of crashing.
- [x] SQLite database, with a station column on every weather table.
- [x] Streamlit dashboard, clearly labeled as a planning aid, not an official briefing.
- [ ] More airports (e.g. Martha's Vineyard, MVY) later. Don't build it yet, just don't block it.
- [x] TAF download: `taf.py` saves aviationweather.gov TAFs in a `tafs` table and reads the forecast for any time (worst case of TEMPO/PROB/BECMG).
- [x] Show the TAF on the dashboard (Forecast (TAF) section under the latest report; flight category only, limits not checked yet).
- [ ] Forecast accuracy: compare saved TAFs with the METARs that came in afterwards, so I can see how often each kind of forecast (e.g. "IFR in fog", "VFR") actually happened at ACK. Needs a few weeks of saved TAFs first, or older TAFs from an archive.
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
| Pure function | A function that only uses the values you give it (no files or database), so it's easy to test |
| Dew point / spread | The temperature at which air becomes saturated; a small temperature-dew point spread means fog is likely |
| LIFR | Low IFR: ceiling below 500 ft or visibility below 1 mi |
| Headwind / crosswind | The parts of the wind blowing along and across the runway |
| TAF | Terminal Aerodrome Forecast: the airport weather forecast (METARs are observations) |
| HTTP 429 | A website's way of saying "too many requests, slow down" |
| Streamlit | A Python tool that turns a script into a web page you open in your browser |
| TEMPO / PROB / BECMG | TAF "maybe" sections: temporary conditions, a % chance, or a gradual change |
| Trace (T) | Rain or ice too small to measure (under 0.01 in) |
| Civil twilight | Sun up to 6° below the horizon; the FAA counts night from the end of evening civil twilight |
| Time zone (IANA name) | A name like America/New_York that includes daylight saving rules |
| Contrast ratio | How readable text is on a color; 4.5:1 for small text, 3:1 for large |
| Atomic write | Save to a temporary file, then swap it in, so a crash can't leave a half-written file |
| Session state | Streamlit's memory between clicks (e.g. which airport and pilot are chosen) |
| Radiation fog | Fog that forms on still, clear nights as the ground cools the air |
| Advection fog | Fog that forms when moist air blows over colder water or land |
| Sample size | How many reports a percentage is based on; small groups give unreliable percentages |
| Refactor | Changing how code is organized without changing what it does |
| Single source of truth | Keep each fact in one place so copies can't disagree |
| Tuple / unpacking | A fixed group of values like `("Highest gust", 1, 60, "kt")`; unpacking gives each part a name in one step |
| `_` | Python's "I don't need this value" placeholder |
| Import / NameError | A file only knows names it imports; using any other name gives NameError |
| SyntaxError | Python can't even read the file, so nothing runs |
| `pytest -k` | Run only the tests whose names contain a word |
| Pull request | A request on GitHub to merge a branch into `main`, where it can be reviewed first |
| Testing the test | Breaking code on purpose to prove a test will catch the mistake |
| Backticks / code block | `` `code` `` shows as code in Markdown; three backticks on their own lines make a gray code box |
| K-index (Kp) | 0 to 9 measure of how disturbed Earth's magnetic field is; Kp 5+ is a storm that can degrade GPS and HF radio |
| Overlapping a time window | A period overlaps if it starts before the window ends and ends after the window starts |
| Edge case | The exact value where a rule switches (e.g. 15:00 ending a 12:00–15:00 period); where bugs hide |
| Default argument | `hours=24` in a `def`: the value used when the caller doesn't give one |
| Fresh-eyes test | Having someone with no background follow your instructions, to find the gaps you can't see |
| `return` vs `=` | `return` hands back a value and ends the function; `=` just stores a value and carries on |
| Indentation | The spaces at the start of a line tell Python which lines belong together; `if` and `else` must line up |
| HTTPError vs URLError | HTTPError: the site answered with an error number (429, 504); URLError: couldn't reach it at all (no number) |
| `$` in a METAR | The automated station needs maintenance; some values may be missing |
| RVR | Runway visual range: how far you can see along a runway, in feet (e.g. `R24/2000V2800FT`) |
| Fail for the right reason | A new test should fail with the bug's error, not a typo's, before you fix anything |

## Demo-day talking points
- **Problem:** As a student pilot on Nantucket I check weather before every flight; this dashboard turns raw reports into clear go/no-go flags. A planning aid, not an official briefing.
- **Speed:** No tools to a tested script on GitHub in one afternoon.
- **Working with AI:** Claude Code wrote much of the early code from my design rules, and I reviewed the changes. Later I wrote more myself, including the K-index time functions, a crash fix and their tests, with Claude giving hints and reviewing.
- **Verification:** 217 automated tests, sanity checks against local knowledge, and spot checks in raw data.
- **Choice of data:** Nantucket weather changes a lot by season, so I used over a year of reports. A few months could give a misleading picture.
- **Built to grow:** Station ID is a setting, so adding Martha's Vineyard is new data, not new code.
