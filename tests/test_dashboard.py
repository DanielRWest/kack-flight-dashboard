"""Tests for dashboard.py, using a tiny in-memory database."""

import sqlite3
from datetime import datetime

import pytest

from dashboard import (
    is_missing_data,
    latest_status,
    limits_are_placeholder,
    needs_flagging,
    pilot_names,
    runways_are_approximate,
    verdict,
)
from load import create_tables

NOW = datetime(2026, 11, 29, 15, 0)


def test_is_missing_data():
    assert is_missing_data("Can't check wind: wind speed missing") is True
    assert is_missing_data("Flight category unknown: visibility missing") is True
    assert is_missing_data("Gusts 30 kt over my 20 kt limit") is False


def test_verdict():
    assert verdict("VFR", [], late=False) == "GO"
    assert verdict("MVFR", [("flight_category", "MVFR: ceiling 2,000 ft, visibility 10 mi")], False) == "CAUTION"
    assert verdict("VFR", [("fog_risk", "High fog risk: ...")], False) == "CAUTION"
    assert verdict("IFR", [("flight_category", "IFR: ceiling 800 ft, visibility 10 mi")], False) == "NO-GO"
    assert verdict("VFR", [("gust", "Gusts 30 kt over my 20 kt limit")], False) == "NO-GO"
    assert verdict("VFR", [("crosswind", "Crosswind 9.1 kt on runway 24 over my 8 kt limit")], False) == "NO-GO"


def test_verdict_never_says_go_without_proof():
    # A check that couldn't be done is CAUTION, not GO and not NO-GO.
    assert verdict(None, [("below_minimums", "Can't check my minimums: visibility missing")], False) == "CAUTION"
    # A late report is UNKNOWN, even if it looked perfect.
    assert verdict("VFR", [], late=True) == "UNKNOWN"


@pytest.fixture
def conn():
    """A database with reference data, two reports, and their results."""
    c = sqlite3.connect(":memory:")
    create_tables(c)
    c.execute("INSERT INTO airports VALUES ('ACK', 'Test', -14.5, NULL)")
    c.execute("INSERT INTO runways VALUES ('ACK', '24', 240, 1)")
    c.execute("INSERT INTO minimums VALUES ('tester', 3000, 5, 5, 15, 20, 8, 'PLACEHOLDER example')")
    c.execute("INSERT INTO minimums VALUES ('real', 2000, 4, 5, 18, 22, 10, 'From my CFI')")
    c.execute("INSERT INTO metars (station, valid, metar) VALUES ('ACK', '2026-11-29 13:53', 'KACK old')")
    c.execute("INSERT INTO metars (station, valid, metar) VALUES ('ACK', '2026-11-29 14:53', 'KACK newest')")
    c.execute("INSERT INTO conditions VALUES ('ACK', '2026-11-29 14:53', 'VFR', NULL, '24', 19.0, 6.0, 'none')")
    c.execute("INSERT INTO conditions VALUES ('ACK', '2026-11-29 13:53', 'VFR', NULL, '24', 10.0, 3.0, 'none')")
    c.execute("INSERT INTO issues VALUES ('ACK', '2026-11-29 14:53', 'tester', 'gust', 'Gusts 25 kt over my 20 kt limit')")
    return c


def test_latest_status_describes_the_newest_report(conn):
    status = latest_status(conn, "ACK", "tester", NOW)
    assert status["valid"] == "2026-11-29 14:53"
    assert status["age"] == "7 minutes"
    assert status["late"] is False
    assert status["verdict"] == "NO-GO"  # the gust is over tester's limit
    assert status["best_runway"] == "24" and status["crosswind_kt"] == 6.0
    assert status["metar"] == "KACK newest"
    assert status["issues"] == [("gust", "Gusts 25 kt over my 20 kt limit")]


def test_latest_status_depends_on_whose_minimums(conn):
    # The same report has no issues under the "real" limits.
    assert latest_status(conn, "ACK", "real", NOW)["verdict"] == "GO"


def test_latest_status_when_late_or_empty(conn):
    later = datetime(2026, 11, 30, 15, 0)
    status = latest_status(conn, "ACK", "tester", later)
    assert status["late"] is True and status["verdict"] == "UNKNOWN"
    assert status["age"] == "24 hours"
    assert latest_status(conn, "BOS", "tester", NOW) is None


def test_pilot_names(conn):
    assert pilot_names(conn) == ["real", "tester"]


def test_needs_flagging(conn):
    assert needs_flagging(conn, "ACK", "tester") is False  # every report checked, has results
    assert needs_flagging(conn, "ACK", "real") is True     # never run for "real"
    conn.execute("INSERT INTO metars (station, valid) VALUES ('ACK', '2026-11-29 15:53')")
    assert needs_flagging(conn, "ACK", "tester") is True   # a new report with no results


def test_placeholder_and_approximate_notes(conn):
    assert limits_are_placeholder(conn, "tester") is True
    assert limits_are_placeholder(conn, "real") is False
    assert runways_are_approximate(conn, "ACK") is True
    conn.execute("UPDATE runways SET approximate = 0")
    assert runways_are_approximate(conn, "ACK") is False
