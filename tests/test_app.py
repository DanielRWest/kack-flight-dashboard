"""Tests that the Streamlit page loads and shows the right things.

Uses Streamlit's built-in tester with a tiny test database, and KACK_OFFLINE=1
so the page never contacts IEM.
"""

import sqlite3
from datetime import timedelta
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from load import create_tables
from update import utc_now

APP = str(Path(__file__).parent.parent / "app.py")


def make_db(path, report_age_minutes, gust):
    """A test database with one report of the given age (no rules run yet)."""
    valid = (utc_now() - timedelta(minutes=report_age_minutes)).strftime("%Y-%m-%d %H:%M")
    conn = sqlite3.connect(path)
    create_tables(conn)
    conn.execute("INSERT INTO airports VALUES ('ACK', 'Test', -14.5, NULL)")
    conn.executemany("INSERT INTO runways VALUES ('ACK', ?, ?, 1)", [("06", 60), ("24", 240)])
    conn.execute("INSERT INTO minimums VALUES ('tester', 3000, 5, 5, 15, 20, 8, 'PLACEHOLDER')")
    conn.execute(
        "INSERT INTO metars (station, valid, tmpf, dwpf, drct, sknt, gust, vsby, skyc1, metar) "
        "VALUES ('ACK', ?, 50, 30, 225, 8, ?, 10, 'CLR', 'KACK TEST REPORT')", (valid, gust))
    conn.commit()
    conn.close()


def run_app(tmp_path, monkeypatch, report_age_minutes=10, gust=None):
    db = tmp_path / "test.db"
    make_db(db, report_age_minutes, gust)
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


def test_page_shows_banner_and_go(tmp_path, monkeypatch):
    app = run_app(tmp_path, monkeypatch)
    text = all_text(app)
    assert "Planning aid only, not an official weather briefing" in text
    assert app.success and "GO" in app.success[0].value
    assert "KACK TEST REPORT" in text
    assert "placeholder set of limits" in text
    assert "runway headings are approximate" in text


def test_page_shows_no_go_with_reason(tmp_path, monkeypatch):
    app = run_app(tmp_path, monkeypatch, gust=30)
    assert app.error and "NO-GO" in app.error[0].value
    assert "Gusts 30 kt over my 20 kt limit" in all_text(app)


def test_page_shows_unknown_when_report_is_late(tmp_path, monkeypatch):
    app = run_app(tmp_path, monkeypatch, report_age_minutes=180)
    assert app.error and "UNKNOWN" in app.error[0].value
    assert "3 hours old" in app.error[0].value


def test_page_has_two_tabs(tmp_path, monkeypatch):
    app = run_app(tmp_path, monkeypatch)
    assert [t.label for t in app.tabs] == ["Latest report", "History"]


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
