"""Tests for kp.py. A fake NOAA stands in for the real download, so these tests
never use the internet."""

import json
import sqlite3
import urllib.error
from datetime import datetime, timedelta

import pytest

import kp
from load import create_tables
from kp import KP_URL, highest_kp_ahead, kp_now, main, parse_kp_response, save_kp, saved_kp, update_kp

NOW = datetime(2026, 12, 11, 13, 0)


def period(time_tag, value, kind="observed"):
    """One period, shaped like NOAA's JSON."""
    return {"time_tag": time_tag, "kp": value, "observed": kind, "noaa_scale": None}


# Shortened from NOAA's real answer on Dec 11, 2026.
REAL_ANSWER = json.dumps([
    period("2026-12-11T06:00:00", 2.33),
    period("2026-12-11T09:00:00", 2.00, "estimated"),
    period("2026-12-11T12:00:00", 3.67, "predicted"),
    period("2026-12-11T15:00:00", 5.33, "predicted"),
])


class FakeNOAA:
    """Stands in for the download: returns set text, and remembers each URL asked for."""

    def __init__(self, text=REAL_ANSWER, error=None):
        self.text, self.error, self.urls = text, error, []

    def __call__(self, url):
        self.urls.append(url)
        if self.error:
            raise self.error
        return self.text


@pytest.fixture(autouse=True)
def forget_download_attempts():
    """Each test starts as if kp.py had never tried a download."""
    kp._last_attempt = None


@pytest.fixture
def conn():
    connection = sqlite3.connect(":memory:")
    create_tables(connection)
    yield connection
    connection.close()


def count(conn):
    return conn.execute("SELECT COUNT(*) FROM kp_index").fetchone()[0]


# --- Reading NOAA's answer ---

def test_parse_reads_time_kp_and_kind():
    periods = parse_kp_response(REAL_ANSWER)
    assert periods[0] == {"time": "2026-12-11 06:00", "kp": 2.33, "kind": "observed"}
    assert [p["kind"] for p in periods] == ["observed", "estimated", "predicted", "predicted"]


def test_parse_skips_periods_with_no_kp_and_sorts_oldest_first():
    text = json.dumps([period("2026-12-11T09:00:00", 2.0), period("2026-12-11T06:00:00", None),
                       period("2026-12-11T03:00:00", 1.0)])
    assert [p["time"] for p in parse_kp_response(text)] == ["2026-12-11 03:00", "2026-12-11 09:00"]


@pytest.mark.parametrize("text", ["<html>Service unavailable</html>", "[]", "{}",
                                  json.dumps([period("2026-12-11T06:00:00", None)])])
def test_parse_rejects_answers_with_no_values(text):
    with pytest.raises(ValueError):
        parse_kp_response(text)


def test_parse_rejects_kp_outside_0_to_9():
    with pytest.raises(ValueError, match="outside 0 to 9"):
        parse_kp_response(json.dumps([period("2026-12-11T06:00:00", 12)]))


def test_parse_rejects_missing_parts():
    with pytest.raises(ValueError, match="missing a part"):
        parse_kp_response(json.dumps([{"time_tag": "2026-12-11T06:00:00"}]))


# --- Download and save ---

def test_update_saves_every_period(conn):
    fake = FakeNOAA()
    result = update_kp(conn, NOW, fake)
    assert result == {"status": "updated", "saved": 4, "error": None}
    assert fake.urls == [KP_URL]
    assert count(conn) == 4


def test_update_waits_10_minutes_between_downloads(conn):
    fake = FakeNOAA()
    update_kp(conn, NOW, fake)
    assert update_kp(conn, NOW + timedelta(minutes=9), fake)["status"] == "skipped"
    assert update_kp(conn, NOW + timedelta(minutes=9), fake, force=True)["status"] == "updated"
    # The forced download at minute 9 restarts the 10-minute wait.
    assert update_kp(conn, NOW + timedelta(minutes=18), fake)["status"] == "skipped"
    assert update_kp(conn, NOW + timedelta(minutes=19), fake)["status"] == "updated"
    assert len(fake.urls) == 3


def test_failed_download_leaves_saved_data_alone(conn):
    update_kp(conn, NOW, FakeNOAA())
    result = update_kp(conn, NOW + timedelta(hours=1), FakeNOAA(error=urllib.error.URLError("no internet")))
    assert result["status"] == "failed"
    assert "no internet" in result["error"]
    assert count(conn) == 4


def test_failed_download_is_not_retried_for_10_minutes(conn):
    down = FakeNOAA(error=urllib.error.URLError("no internet"))
    update_kp(conn, NOW, down)
    assert update_kp(conn, NOW + timedelta(minutes=5), down)["status"] == "skipped"
    assert len(down.urls) == 1


def test_too_many_requests_gets_a_plain_message(conn):
    error = urllib.error.HTTPError(KP_URL, 429, "Too Many Requests", None, None)
    result = update_kp(conn, NOW, FakeNOAA(error=error))
    assert result["error"] == "NOAA says too many requests right now; try again in a few minutes"


def test_a_prediction_is_replaced_by_the_measurement(conn):
    save_kp(conn, [{"time": "2026-12-11 12:00", "kp": 3.67, "kind": "predicted"}], NOW)
    save_kp(conn, [{"time": "2026-12-11 12:00", "kp": 4.0, "kind": "observed"}], NOW + timedelta(hours=3))
    assert saved_kp(conn) == [{"time": datetime(2026, 12, 11, 12, 0), "kp": 4.0, "kind": "observed"}]


def test_saved_kp_is_empty_before_any_download():
    assert saved_kp(sqlite3.connect(":memory:")) == []


# --- The command ---

def test_main_downloads_and_prints_the_saved_range(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(kp, "utc_now", lambda: NOW)
    main(db_path=str(tmp_path / "test.db"), fetch=FakeNOAA())
    out = capsys.readouterr().out
    assert "Downloaded NOAA's K-index (4 periods)." in out
    assert "2026-12-11 06:00 to 2026-12-11 15:00 UTC" in out
    assert "not an official briefing" in out


def test_main_after_a_failed_first_download(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(kp, "utc_now", lambda: NOW)
    main(db_path=str(tmp_path / "test.db"), fetch=FakeNOAA(error=urllib.error.URLError("no internet")))
    out = capsys.readouterr().out
    assert "Couldn't download the K-index" in out
    assert "No K-index saved yet." in out


# --- Kp now and ahead ---


def at(hour, value):
    """A saved period starting at that hour on Dec 11, 2026 (like saved_kp() returns)."""
    return {"time": datetime(2026, 12, 11, hour), "kp": value}


def test_kp_now_finds_the_current_period():
    assert kp_now([at(12, 3)], datetime(2026, 12, 11, 13, 30)) == 3


def test_kp_now_counts_the_first_minute_of_a_period():
    assert kp_now([at(12, 3)], datetime(2026, 12, 11, 12, 0)) == 3


def test_kp_now_does_not_count_the_minute_a_period_ends():
    assert kp_now([at(12, 3)], datetime(2026, 12, 11, 15, 0)) is None


def test_kp_now_picks_the_right_period_from_several():
    periods = [at(9, 2), at(12, 3), at(15, 5)]
    assert kp_now(periods, datetime(2026, 12, 11, 16, 0)) == 5


def test_kp_now_with_nothing_saved():
    assert kp_now([], datetime(2026, 12, 11, 13, 0)) is None


def test_highest_kp_ahead_ignores_periods_that_are_over():
    # At 13:30, 9:00-12:00 is over; 12:00-15:00 is now; 15:00-18:00 is ahead.
    periods = [at(9, 6), at(12, 3), at(15, 4)]
    assert highest_kp_ahead(periods, datetime(2026, 12, 11, 13, 30)) == 4


def test_highest_kp_ahead_ignores_a_period_that_ended_exactly_now():
    periods = [at(12, 6), at(15, 2)]
    assert highest_kp_ahead(periods, datetime(2026, 12, 11, 15, 0)) == 2


def test_highest_kp_ahead_includes_the_current_period():
    periods = [at(12, 5), at(15, 1)]
    assert highest_kp_ahead(periods, datetime(2026, 12, 11, 14, 59)) == 5


def test_highest_kp_ahead_ignores_periods_after_the_window():
    periods = [at(12, 2), at(15, 3), at(18, 7)]
    assert highest_kp_ahead(periods, datetime(2026, 12, 11, 12, 0), hours=6) == 3


def test_highest_kp_ahead_with_nothing_saved():
    assert highest_kp_ahead([], datetime(2026, 12, 11, 13, 30)) is None