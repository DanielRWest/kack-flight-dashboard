"""Tests for flag.py. Most use made-up reports and need no database; the last
few build a tiny database in memory or in a temporary folder."""

import sqlite3

import pytest

from flag import evaluate_report, flag_reports, load_limits, load_runways_true, main, report_category
from load import create_tables

LIMITS = {"name": "tester", "ceiling_ft": 3000.0, "vis_day_sm": 5.0, "vis_night_sm": 5.0,
          "max_wind_kt": 15.0, "max_gust_kt": 20.0, "max_crosswind_kt": 8.0, "notes": None}
RUNWAYS_TRUE = [("06", 45.5), ("15", 135.5), ("24", 225.5), ("33", 315.5)]
FOG_RATES = {"high": (100, 42), "moderate": (100, 24), "none": (100, 4)}
ACK_LOCATION = (41.2541, -70.0589)


def make_report(**changes):
    """A calm, clear, dry report; pass keyword arguments to change any value."""
    report = {"station": "ACK", "valid": "2026-01-01 12:53", "tmpf": 50.0, "dwpf": 30.0,
              "drct": 225.0, "sknt": 5.0, "gust": None, "vsby": 10.0,
              "skyc1": "CLR", "skyc2": None, "skyc3": None, "skyc4": None,
              "skyl1": None, "skyl2": None, "skyl3": None, "skyl4": None,
              "wxcodes": None, "metar": "KACK 011253Z 22505KT 10SM CLR"}
    report.update(changes)
    return report


def rules_in(issues):
    return [rule for rule, _ in issues]


def test_report_category():
    assert report_category(make_report()) == (None, "VFR")
    assert report_category(make_report(skyc1="OVC", skyl1=800.0)) == (800.0, "IFR")


def test_clean_vfr_report_has_no_issues():
    conditions, issues = evaluate_report(make_report(), LIMITS, RUNWAYS_TRUE, FOG_RATES)
    assert issues == []
    assert conditions["category"] == "VFR"
    assert conditions["best_runway"] == "24"  # wind from 225 true: straight down 24
    assert conditions["crosswind_kt"] == pytest.approx(0.04, abs=0.01)
    assert conditions["fog_risk"] == "none"


# A student's limits with a stricter night visibility (like 14 CFR 61.89: 3 mi day, 5 mi night).
DAY_NIGHT_LIMITS = {**LIMITS, "vis_day_sm": 3.0, "vis_night_sm": 5.0}


def visibility_issue(valid, location=ACK_LOCATION, limits=DAY_NIGHT_LIMITS):
    """(day/night, the below_minimums reason or None) for a 4 mi report at that time."""
    conditions, issues = evaluate_report(make_report(valid=valid, vsby=4.0), limits,
                                         RUNWAYS_TRUE, FOG_RATES, location)
    return conditions["light"], dict(issues).get("below_minimums")


def test_night_uses_the_night_visibility_limit():
    # 4 mi is fine by day (3 mi limit) but below the 5 mi night limit.
    assert visibility_issue("2026-01-01 17:53") == ("day", None)    # 12:53 PM local
    assert visibility_issue("2026-01-02 03:53") == (                 # 10:53 PM local
        "night", "Below my minimums: visibility 4 mi (my night minimum 5 mi)")


def test_night_starts_at_the_end_of_civil_twilight():
    # Nov 30, 2026 at ACK: sunset 21:12 UTC, civil twilight ends 21:42:53 UTC.
    assert visibility_issue("2026-11-30 21:20")[0] == "day"   # after sunset, still twilight
    assert visibility_issue("2026-11-30 21:45")[0] == "night"


def test_unknown_location_uses_the_stricter_visibility_limit():
    light, reason = visibility_issue("2026-01-01 17:53", location=(None, None))
    assert light is None
    assert reason == ("Below my minimums: visibility 4 mi "
                      "(my minimum 5 mi, the stricter of day and night)")


def test_blank_night_limit_falls_back_to_the_day_limit():
    limits = {**DAY_NIGHT_LIMITS, "vis_day_sm": 5.0, "vis_night_sm": None}
    assert visibility_issue("2026-01-02 03:53", limits=limits) == (
        "night", "Below my minimums: visibility 4 mi (my night minimum 5 mi)")


def test_storm_report_flags_everything():
    # Like the real Sep 26 storm (36 kt gusting 54, 3 mi, overcast 600 ft), but with the
    # wind from 270 instead of 050, so it's across the runways and the crosswind rule fires too.
    storm = make_report(drct=270.0, sknt=36.0, gust=54.0, vsby=3.0, skyc1="OVC", skyl1=600.0)
    conditions, issues = evaluate_report(storm, LIMITS, RUNWAYS_TRUE, FOG_RATES, ACK_LOCATION)
    reasons = dict(issues)
    assert rules_in(issues) == ["flight_category", "below_minimums", "wind", "gust", "crosswind"]
    assert reasons["flight_category"] == "IFR: ceiling 600 ft, visibility 3 mi"
    assert reasons["below_minimums"] == ("Below my minimums: ceiling 600 ft (my minimum 3,000 ft) "
                                         "and visibility 3 mi (my day minimum 5 mi)")
    assert reasons["wind"] == "Wind 36 kt over my 15 kt limit"
    assert reasons["gust"] == "Gusts 54 kt over my 20 kt limit"
    assert reasons["crosswind"] == "Crosswind 37.8 kt on runway 24 (with gusts) over my 8 kt limit"
    assert conditions["category"] == "IFR"
    assert conditions["best_runway"] == "24"


def test_fog_warning_uses_historical_rates():
    _, issues = evaluate_report(make_report(tmpf=50.0, dwpf=50.0), LIMITS, RUNWAYS_TRUE, FOG_RATES)
    assert rules_in(issues) == ["fog_risk"]
    assert "about 42% of the time" in dict(issues)["fog_risk"]


def test_fog_warning_matches_the_reports_wind():
    rates = {**FOG_RATES, ("high", "east"): (200, 120), ("high", "west"): (200, 20)}
    _, east = evaluate_report(make_report(tmpf=50.0, dwpf=50.0, drct=90.0), LIMITS, RUNWAYS_TRUE, rates)
    _, west = evaluate_report(make_report(tmpf=50.0, dwpf=50.0, drct=270.0), LIMITS, RUNWAYS_TRUE, rates)
    assert dict(east)["fog_risk"].startswith("High fog risk with an east wind:")
    assert "about 60% of the time (200 reports)" in dict(east)["fog_risk"]
    assert "about 10% of the time (200 reports)" in dict(west)["fog_risk"]


def test_missing_visibility_is_reported_not_ignored():
    conditions, issues = evaluate_report(make_report(vsby=None), LIMITS, RUNWAYS_TRUE, FOG_RATES)
    reasons = dict(issues)
    assert conditions["category"] is None
    assert reasons["flight_category"] == "Flight category unknown: visibility missing"
    assert reasons["below_minimums"] == "Can't check my minimums: visibility missing"


def test_missing_wind_is_reported_not_ignored():
    conditions, issues = evaluate_report(make_report(sknt=None, drct=None), LIMITS, RUNWAYS_TRUE, FOG_RATES)
    reasons = dict(issues)
    assert reasons["wind"] == "Can't check wind: wind speed missing"
    assert reasons["crosswind"] == "Can't check crosswind: wind speed missing"
    assert conditions["best_runway"] is None


def test_variable_wind_treated_as_all_crosswind():
    _, issues = evaluate_report(make_report(drct=None, sknt=10.0), LIMITS, RUNWAYS_TRUE, FOG_RATES)
    assert dict(issues)["crosswind"] == ("Variable wind 10 kt: direction unknown, so treated "
                                         "as all crosswind (my limit 8 kt)")


def test_blank_limits_skip_those_checks():
    no_wind_limits = dict(LIMITS, max_wind_kt=None, max_gust_kt=None, max_crosswind_kt=None)
    windy = make_report(drct=270.0, sknt=30.0, gust=45.0)
    _, issues = evaluate_report(windy, no_wind_limits, RUNWAYS_TRUE, FOG_RATES)
    assert issues == []


def add_reference(conn, minimums=(("tester", 3000, 5, 5, 15, 20, 8),)):
    """Fill the airports, runways, and minimums tables with test values."""
    create_tables(conn)
    conn.execute("INSERT INTO airports VALUES ('ACK', 'Test', -14.5, NULL, 'America/New_York', 41.2541, -70.0589)")
    conn.executemany("INSERT INTO runways VALUES ('ACK', ?, ?, 1)",
                     [("06", 60), ("15", 150), ("24", 240), ("33", 330)])
    conn.executemany("INSERT INTO minimums VALUES (?, ?, ?, ?, ?, ?, ?, NULL)", minimums)


def add_metars(conn, reports):
    for r in reports:
        conn.execute("INSERT INTO metars (station, valid, tmpf, dwpf, drct, sknt, gust, vsby, skyc1, skyl1) "
                     "VALUES (:station, :valid, :tmpf, :dwpf, :drct, :sknt, :gust, :vsby, :skyc1, :skyl1)", r)
    conn.commit()


def test_load_limits_picks_the_only_set_or_the_named_one():
    conn = sqlite3.connect(":memory:")
    add_reference(conn)
    name, limits = load_limits(conn)
    assert name == "tester" and limits["max_crosswind_kt"] == 8
    conn.execute("INSERT INTO minimums VALUES ('other', 1000, 3, 5, NULL, NULL, NULL, NULL)")
    with pytest.raises(ValueError, match="Choose whose minimums"):
        load_limits(conn)  # two sets and no name given
    assert load_limits(conn, "other")[1]["ceiling_ft"] == 1000
    with pytest.raises(ValueError, match="No minimums named 'nobody'"):
        load_limits(conn, "nobody")


def test_load_runways_true_converts_headings():
    conn = sqlite3.connect(":memory:")
    add_reference(conn)
    runways = dict(load_runways_true(conn, "ACK"))
    assert runways["24"] == pytest.approx(225.5)
    assert runways["06"] == pytest.approx(45.5)
    with pytest.raises(ValueError, match="No airport BOS"):
        load_runways_true(conn, "BOS")


def test_flag_reports_saves_results_and_can_rerun():
    conn = sqlite3.connect(":memory:")
    add_reference(conn)
    add_metars(conn, [
        make_report(valid="2026-01-01 00:53"),                                   # clean
        make_report(valid="2026-01-01 01:53", sknt=20.0, gust=30.0),             # wind + gust
        make_report(valid="2026-01-01 02:53", vsby=0.5, skyc1="OVC", skyl1=200.0),  # LIFR
    ])
    pilot, checked, with_issues, by_rule = flag_reports(conn, "ACK")
    assert (pilot, checked, with_issues) == ("tester", 3, 2)
    assert conn.execute("SELECT COUNT(*) FROM conditions").fetchone()[0] == 3  # every report

    # Running again replaces the results instead of adding duplicates.
    flag_reports(conn, "ACK")
    assert conn.execute("SELECT COUNT(*) FROM issues").fetchone()[0] == sum(by_rule.values())

    # The results can be queried with SQL.
    lifr = conn.execute("SELECT valid FROM conditions WHERE category = 'LIFR'").fetchall()
    assert lifr == [("2026-01-01 02:53",)]
    gusty = conn.execute("SELECT reason FROM issues WHERE rule = 'gust'").fetchone()[0]
    assert gusty == "Gusts 30 kt over my 20 kt limit"


def test_main_prints_a_summary(tmp_path, capsys):
    db = tmp_path / "test.db"
    conn = sqlite3.connect(db)
    add_reference(conn)
    add_metars(conn, [make_report(valid="2026-01-01 00:53", sknt=20.0)])
    conn.close()

    main(station="kack", db_path=str(db))  # lowercase ICAO works too

    printed = capsys.readouterr().out
    assert "Checked 1 ACK reports against tester's minimums." in printed
    assert "1 reports have at least one issue (1 issues in total):" in printed


def test_main_explains_problems_instead_of_crashing(tmp_path, capsys):
    db = tmp_path / "test.db"
    conn = sqlite3.connect(db)
    add_reference(conn)
    conn.commit()
    conn.close()
    main(station="ACK", db_path=str(db))
    assert "No ACK reports in the database. Run: python load.py ACK" in capsys.readouterr().out
    main(station="ACK", pilot="nobody", db_path=str(db))
    assert "No minimums named 'nobody'" in capsys.readouterr().out


def test_low_ceiling_with_missing_visibility():
    # IFR ceiling but no visibility: shouldn't crash.
    report = make_report(skyc1="OVC", skyl1=800.0, vsby=None)
    conditions, issues = evaluate_report(report, LIMITS, RUNWAYS_TRUE, FOG_RATES)
    assert conditions["category"] == "IFR"
    assert dict(issues)["flight_category"] == "IFR: ceiling 800 ft, visibility not reported"
