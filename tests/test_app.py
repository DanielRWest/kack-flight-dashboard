"""Tests that the Streamlit page loads and shows the right things.

Uses Streamlit's built-in tester with a tiny test database, and KACK_OFFLINE=1
so the page never contacts IEM.
"""

import json
import sqlite3
from datetime import timedelta, timezone
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from kp import save_kp
from load import create_tables
from update import utc_now

APP = str(Path(__file__).parent.parent / "app.py")


def make_db(path, report_age_minutes, gust):
    """A test database with one report of the given age (no rules run yet)."""
    valid = (utc_now() - timedelta(minutes=report_age_minutes)).strftime("%Y-%m-%d %H:%M")
    conn = sqlite3.connect(path)
    create_tables(conn)
    conn.execute("INSERT INTO airports VALUES ('ACK', 'Test', -14.5, NULL, 'America/New_York', 41.2541, -70.0589)")
    conn.executemany("INSERT INTO runways VALUES ('ACK', ?, ?, 1)", [("06", 60), ("24", 240)])
    conn.execute("INSERT INTO minimums VALUES ('tester', 3000, 5, 5, 15, 20, 8, 'PLACEHOLDER')")
    conn.execute(
        "INSERT INTO metars (station, valid, tmpf, dwpf, drct, sknt, gust, vsby, skyc1, metar) "
        "VALUES ('ACK', ?, 50, 30, 225, 8, ?, 10, 'CLR', 'KACK TEST REPORT')", (valid, gust))
    conn.commit()
    conn.close()


def save_test_taf(path, hours_from_now):
    """Save a TAF covering now + hours_from_now[0] to now + hours_from_now[1]:
    IFR for its first 2 hours, then VFR."""
    start = utc_now().replace(minute=0, second=0, microsecond=0) + timedelta(hours=hours_from_now[0])
    end = utc_now().replace(minute=0, second=0, microsecond=0) + timedelta(hours=hours_from_now[1])

    def epoch(when):
        return int(when.replace(tzinfo=timezone.utc).timestamp())

    def block(begin, finish, change, visib, cover, base):
        return {"timeFrom": epoch(begin), "timeTo": epoch(finish), "timeBec": None, "fcstChange": change,
                "probability": None, "wdir": 160, "wspd": 20, "wgst": 38, "visib": visib, "vertVis": None,
                "wxString": None, "clouds": [{"cover": cover, "base": base, "type": None}]}

    middle = start + timedelta(hours=2)
    blocks = [block(start, middle, None, 1, "OVC", 800), block(middle, end, "FM", "6+", "FEW", 9000)]
    conn = sqlite3.connect(path)
    conn.execute("INSERT INTO tafs VALUES ('ACK', ?, ?, ?, 'TAF KACK TEST FORECAST', ?, ?)",
                 [start.strftime("%Y-%m-%d %H:%M"), start.strftime("%Y-%m-%d %H:%M"),
                  end.strftime("%Y-%m-%d %H:%M"), json.dumps(blocks), start.strftime("%Y-%m-%d %H:%M")])
    conn.commit()
    conn.close()


def save_test_kp(path, value):
    """Save one K-index period, with that Kp, covering now."""
    start = utc_now().replace(minute=0, second=0, microsecond=0)
    conn = sqlite3.connect(path)
    save_kp(conn, [{"time": start.strftime("%Y-%m-%d %H:%M"), "kp": value, "kind": "observed"}], start)
    conn.commit()
    conn.close()


def make_reference(folder):
    """Reference files matching make_db's tables. The page uses these (not the
    real reference/ folder), so tests never change the real minimums.csv."""
    folder.mkdir(exist_ok=True)
    (folder / "airports.csv").write_text(
        "station,name,mag_var_deg,timezone,lat,lon,notes\nACK,Test,-14.5,America/New_York,41.2541,-70.0589,\n")
    (folder / "runways.csv").write_text("station,runway,heading_mag,approximate\nACK,06,60,yes\nACK,24,240,yes\n")
    (folder / "minimums.csv").write_text(
        "name,ceiling_ft,vis_day_sm,vis_night_sm,max_wind_kt,max_gust_kt,max_crosswind_kt,notes\n"
        "tester,3000,5,5,15,20,8,PLACEHOLDER\n")
    return folder


def run_app(tmp_path, monkeypatch, report_age_minutes=10, gust=None, taf_hours=None, kp=None):
    db = tmp_path / "test.db"
    make_db(db, report_age_minutes, gust)
    if taf_hours:
        save_test_taf(db, taf_hours)
    if kp is not None:
        save_test_kp(db, kp)
    monkeypatch.setenv("KACK_REFERENCE", str(make_reference(tmp_path / "reference")))
    monkeypatch.setenv("KACK_DB", str(db))
    monkeypatch.setenv("KACK_OFFLINE", "1")
    app = AppTest.from_file(APP, default_timeout=30)
    app.run()
    assert not app.exception, app.exception
    return app


def all_text(app):
    """Every bit of text on the page, joined together."""
    parts = [e.value for e in app.markdown] + [e.value for e in app.warning]
    parts += [e.value for e in app.success] + [e.value for e in app.error] + [e.value for e in app.caption]
    parts += [e.value for e in app.code]
    return "\n".join(str(p) for p in parts)


def verdict_text(app):
    """The text in the status bar, e.g. "### ✅ GO\nwithin tester's minimums"."""
    return next(m.value for m in app.markdown if m.value.startswith("### "))


def test_header_airport_code_is_a_picker(tmp_path, monkeypatch):
    app = run_app(tmp_path, monkeypatch)
    assert app.title[0].value == "Flight Conditions"
    assert "Test" in all_text(app)  # the airport's name, from the airports table
    # The list that drops down from the "ACK" button in the heading.
    picker = app.radio(key="station")
    assert picker.value == "ACK" and picker.options == ["ACK · Test"]


def test_picking_another_airport_switches_the_page(tmp_path, monkeypatch):
    app = run_app(tmp_path, monkeypatch)
    conn = sqlite3.connect(tmp_path / "test.db")
    conn.execute("INSERT INTO airports VALUES ('MVY', 'Vineyard Test', -14.5, NULL, 'America/New_York', 41.2541, -70.0589)")
    conn.commit()
    conn.close()
    app.run()  # the list now has two airports
    app.radio(key="station").set_value("MVY").run()
    assert app.radio(key="station").value == "MVY"
    assert "Vineyard Test" in all_text(app)
    assert any("No MVY reports" in e.value for e in app.error)


def test_refresh_forces_a_new_download(tmp_path, monkeypatch):
    # Online this time, with fake downloads that remember whether they were forced.
    calls = []

    def fake_update(conn, station, now, force=False):
        calls.append(("reports", force))
        return {"status": "skipped", "added": 0, "newest": None, "error": None}

    def fake_taf(conn, station, now, force=False):
        calls.append(("taf", force))
        return {"status": "skipped", "new": False, "error": None}

    def fake_kp(conn, now, force=False):
        calls.append(("kp", force))
        return {"status": "skipped", "saved": 0, "error": None}

    monkeypatch.setattr("update.update_station", fake_update)
    monkeypatch.setattr("taf.update_taf", fake_taf)
    monkeypatch.setattr("kp.update_kp", fake_kp)
    db = tmp_path / "test.db"
    make_db(db, 10, None)
    monkeypatch.setenv("KACK_DB", str(db))
    monkeypatch.delenv("KACK_OFFLINE", raising=False)
    app = AppTest.from_file(APP, default_timeout=30)
    app.run()
    assert calls == [("reports", False), ("taf", False), ("kp", False)]  # normal page load: not forced
    calls.clear()
    app.button(key="refresh").click().run()
    assert calls == [("reports", True), ("taf", True), ("kp", True)]    # Refresh: forced
    calls.clear()
    app.run()
    assert calls == [("reports", False), ("taf", False), ("kp", False)]  # and only once


def test_refresh_button_is_in_the_status_bar(tmp_path, monkeypatch):
    app = run_app(tmp_path, monkeypatch)
    refresh = app.button(key="refresh")
    assert refresh.label == "Refresh"
    assert refresh.disabled  # tests run offline, so it can't contact IEM


def test_page_shows_banner_and_go(tmp_path, monkeypatch):
    app = run_app(tmp_path, monkeypatch)
    text = all_text(app)
    assert "Planning aid only, not an official weather briefing" in text
    assert "✅ GO" in verdict_text(app)
    assert "KACK TEST REPORT" in text
    assert "placeholder set of limits, not real ones. Change them in the Settings tab." in text
    assert "runway headings are approximate" in text


def test_latest_tab_shows_the_numbers_at_a_glance(tmp_path, monkeypatch):
    app = run_app(tmp_path, monkeypatch, gust=30)
    values = {m.label: m.value for m in app.metric}
    assert values["Wind (true)"] == "225° at 8 G30 kt"
    assert values["Visibility"] == "10+ mi"
    assert values["Ceiling"] == "None"
    assert values["Temp / dew point"] == "50° / 30°F"
    assert values["Report time"].endswith((" AM EST", " PM EST", " AM EDT", " PM EDT"))
    age = next(m for m in app.metric if m.label == "Report time").delta
    assert age.endswith((" · daylight", " · night"))  # depends on when the test runs


def test_flight_category_is_a_colored_badge(tmp_path, monkeypatch):
    app = run_app(tmp_path, monkeypatch)
    badges = [m.value for m in app.markdown if "Flight category" in m.value]
    assert badges and ">VFR</span>" in badges[0]


def test_page_shows_no_go_with_reason(tmp_path, monkeypatch):
    app = run_app(tmp_path, monkeypatch, gust=30)
    assert "⛔ NO-GO" in verdict_text(app)
    assert "Gusts 30 kt over my 20 kt limit" in all_text(app)


def test_page_shows_unknown_when_report_is_late(tmp_path, monkeypatch):
    app = run_app(tmp_path, monkeypatch, report_age_minutes=180)
    assert "🕒 UNKNOWN" in verdict_text(app)
    assert "3 hours old" in verdict_text(app)


def test_page_has_three_tabs_and_no_sidebar(tmp_path, monkeypatch):
    app = run_app(tmp_path, monkeypatch)
    assert [t.label for t in app.tabs] == ["Latest report", "History", "Settings"]
    assert len(app.sidebar) == 0


def test_settings_tab_chooses_whose_minimums(tmp_path, monkeypatch):
    app = run_app(tmp_path, monkeypatch, gust=25)
    settings = app.tabs[2]
    assert settings.selectbox[0].label == "Whose minimums"
    assert settings.selectbox[0].value == "tester"
    values = {n.label: n.value for n in settings.number_input}
    assert values == {"Lowest ceiling (ft)": 3000, "Lowest visibility, day (mi)": 5,
                      "Lowest visibility, night (mi)": 5, "Highest wind (kt)": 15,
                      "Highest gust (kt)": 20, "Highest crosswind (kt)": 8}
    assert "⛔ NO-GO" in verdict_text(app)  # 25 kt gusts are over tester's 20 kt limit


def limit_box(app, label):
    return next(n for n in app.tabs[2].number_input if n.label.startswith(label))


def test_saving_limits_updates_the_file_and_the_verdict(tmp_path, monkeypatch):
    app = run_app(tmp_path, monkeypatch, gust=25)
    assert "⛔ NO-GO" in verdict_text(app)
    limit_box(app, "Highest gust").set_value(30.0)
    app.tabs[2].text_input[0].set_value("From my CFI")
    app.tabs[2].button[0].click().run()   # Save
    assert not app.exception, app.exception
    saved = (tmp_path / "reference" / "minimums.csv").read_text()
    assert "tester,3000,5,5,15,30,8,From my CFI" in saved
    assert "✅ GO" in verdict_text(app)    # 25 kt gusts are now within the 30 kt limit
    assert any("Saved tester's limits" in s.value for s in app.success)
    assert "placeholder set of limits" not in all_text(app)  # the notes no longer say PLACEHOLDER


def test_bad_limits_are_not_saved(tmp_path, monkeypatch):
    app = run_app(tmp_path, monkeypatch)
    before = (tmp_path / "reference" / "minimums.csv").read_text()
    limit_box(app, "Lowest ceiling").set_value(30000.0)
    app.tabs[2].button[0].click().run()
    assert any("Not saved: Lowest ceiling must be between 100 and 20,000 ft" in e.value for e in app.error)
    assert (tmp_path / "reference" / "minimums.csv").read_text() == before


def test_blank_limit_warns_and_stays_blank_when_saving(tmp_path, monkeypatch):
    db = tmp_path / "test.db"
    app = run_app(tmp_path, monkeypatch)
    # A pilot whose crosswind limit was left blank in the file (and so in the database).
    conn = sqlite3.connect(db)
    conn.execute("UPDATE minimums SET max_crosswind_kt = NULL")
    conn.commit()
    conn.close()
    path = tmp_path / "reference" / "minimums.csv"
    path.write_text(path.read_text().replace("20,8,", "20,,"))
    app.run()
    assert limit_box(app, "Highest crosswind").value is None
    assert any("Not checked, because they're blank: Highest crosswind" in w.value for w in app.warning)
    limit_box(app, "Highest wind").set_value(18.0)
    app.tabs[2].button[0].click().run()
    assert "tester,3000,5,5,18,20,,PLACEHOLDER" in path.read_text()


def test_switching_pilots_changes_the_verdict(tmp_path, monkeypatch):
    app = run_app(tmp_path, monkeypatch, gust=25)
    conn = sqlite3.connect(tmp_path / "test.db")
    conn.execute("INSERT INTO minimums VALUES ('gusty', 3000, 5, 5, 15, 30, 20, NULL)")
    conn.commit()
    conn.close()
    app.run()
    app.tabs[2].selectbox[0].set_value("gusty").run()
    assert "✅ GO" in verdict_text(app)  # 25 kt gusts are within gusty's 30 kt limit
    assert "gusty's minimums" in verdict_text(app)


def test_forecast_is_a_subheading_in_the_latest_report_tab(tmp_path, monkeypatch):
    app = run_app(tmp_path, monkeypatch, taf_hours=(-1, 23))
    latest = app.tabs[0]
    assert [h.value for h in latest.subheader] == ["Forecast (TAF)"]
    assert list(latest.dataframe[0].value["Category"]) == ["IFR", "VFR"]


def test_forecast_tab_shows_the_saved_taf(tmp_path, monkeypatch):
    app = run_app(tmp_path, monkeypatch, taf_hours=(-1, 23))
    table = app.dataframe[0].value
    assert list(table["Category"]) == ["IFR", "VFR"]
    assert table["Main forecast"][1] == "wind 160 at 20 G38 kt, more than 6 mi, no ceiling"
    text = all_text(app)
    assert "TAF KACK TEST FORECAST" in text
    assert "aren't checked against the forecast yet" in text


def test_forecast_tab_without_a_taf_says_how_to_get_one(tmp_path, monkeypatch):
    app = run_app(tmp_path, monkeypatch)
    assert any("Run: python taf.py ACK" in i.value for i in app.info)


def test_forecast_tab_warns_when_the_taf_has_expired(tmp_path, monkeypatch):
    app = run_app(tmp_path, monkeypatch, taf_hours=(-30, -6))
    assert any("This forecast expired" in e.value for e in app.error)
    assert "TAF KACK TEST FORECAST" in all_text(app)  # raw text still shown


def test_history_tab_has_filters_chart_and_issue_checkboxes(tmp_path, monkeypatch):
    app = run_app(tmp_path, monkeypatch, gust=30)
    assert len(app.date_input) == 1
    assert [m.label for m in app.multiselect] == ["Flight category (issues table)"]
    assert [c.label for c in app.checkbox] == [
        "All issues", "Flight category", "Below minimums", "Wind", "Gusts", "Crosswind", "Fog risk"]
    assert all(c.value for c in app.checkbox)  # everything ticked to start
    assert len(app.get("vega_lite_chart")) == 1
    assert set(app.dataframe[-1].value["Issue"]) == {"Gusts"}


def test_table_toggle_switches_between_chart_and_table(tmp_path, monkeypatch):
    app = run_app(tmp_path, monkeypatch)
    assert len(app.get("vega_lite_chart")) == 1 and len(app.dataframe) == 1  # chart + issues table
    app.toggle[0].set_value(True).run()
    assert len(app.get("vega_lite_chart")) == 0 and len(app.dataframe) == 2  # chart table + issues table


def test_issue_checkboxes_filter_the_table(tmp_path, monkeypatch):
    app = run_app(tmp_path, monkeypatch, gust=30)
    assert len(app.dataframe[-1].value) == 1
    app.checkbox(key="show_all_issues").uncheck().run()  # untick All: every box unticks
    assert not any(c.value for c in app.checkbox)
    assert len(app.dataframe[-1].value) == 0
    app.checkbox(key="show_gust").check().run()           # just Gusts
    assert len(app.dataframe[-1].value) == 1
    assert app.checkbox(key="show_all_issues").value is False
    for key in ["show_flight_category", "show_below_minimums", "show_wind",
                "show_crosswind", "show_fog_risk"]:
        app.checkbox(key=key).check().run()
    assert app.checkbox(key="show_all_issues").value is True  # All follows the boxes


def test_space_weather_unknown_without_a_saved_k_index(tmp_path, monkeypatch):
    app = run_app(tmp_path, monkeypatch)
    assert "Space weather unknown" in all_text(app)
    assert "doesn't change the verdict" in all_text(app)


def test_space_weather_storm_is_a_warning_but_not_part_of_the_verdict(tmp_path, monkeypatch):
    app = run_app(tmp_path, monkeypatch, kp=6.0)
    assert any("Geomagnetic storm possible" in w.value for w in app.warning)
    assert verdict_text(app).startswith("### ✅ GO")  # not CAUTION or NO-GO
