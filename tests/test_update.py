"""Tests for update.py. A fake IEM stands in for the real download, so these
tests never use the internet."""

import sqlite3
import urllib.error
from datetime import datetime, timedelta

import pytest

import update
from load import create_tables
from update import iem_url, main, should_check, update_station

NOW = datetime(2026, 11, 29, 15, 0)

HEADER = ("station,valid,tmpf,dwpf,drct,sknt,gust,vsby,"
          "skyc1,skyc2,skyc3,skyc4,skyl1,skyl2,skyl3,skyl4,wxcodes,metar")


def iem_text(*times):
    """What IEM would send back: a CSV with one calm, clear report per time."""
    lines = [HEADER] + [f"ACK,{t},50.00,40.00,220.00,8.00,M,10.00,CLR,M,M,M,M,M,M,M,M,KACK test"
                        for t in times]
    return "\n".join(lines) + "\n"


class FakeIEM:
    """Stands in for update.download: returns set text, and remembers each URL asked for."""

    def __init__(self, text=None, error=None):
        self.text, self.error, self.urls = text, error, []

    def __call__(self, url):
        self.urls.append(url)
        if self.error:
            raise self.error
        return self.text


@pytest.fixture
def conn():
    """An in-memory database with one existing ACK report."""
    connection = sqlite3.connect(":memory:")
    create_tables(connection)
    connection.execute("INSERT INTO metars (station, valid, tmpf) VALUES ('ACK', '2026-11-27 23:53', 45)")
    connection.commit()
    yield connection
    connection.close()


def count(conn):
    return conn.execute("SELECT COUNT(*) FROM metars").fetchone()[0]


def test_iem_url_matches_the_readme_settings():
    url = iem_url("ACK", datetime(2026, 11, 27).date(), datetime(2026, 11, 30).date())
    assert "station=ACK" in url
    assert "year1=2026&month1=11&day1=27" in url
    assert "year2=2026&month2=11&day2=30" in url
    assert "tz=Etc/UTC" in url and "missing=M" in url
    assert "report_type=3&report_type=4" in url  # routine and special reports


def test_should_check_waits_10_minutes():
    assert should_check(None, NOW) is True  # never checked
    assert should_check(NOW - timedelta(minutes=5), NOW) is False
    assert should_check(NOW - timedelta(minutes=10), NOW) is True
    assert should_check(NOW - timedelta(minutes=5), NOW, force=True) is True


def test_update_adds_new_reports_and_skips_the_overlap(conn):
    fake = FakeIEM(iem_text("2026-11-27 23:53", "2026-11-28 00:53", "2026-11-29 14:53"))
    result = update_station(conn, "ACK", NOW, fetch=fake)
    assert result["status"] == "updated"
    assert result["added"] == 2  # the 23:53 report was already there
    assert result["newest"] == datetime(2026, 11, 29, 14, 53)
    assert count(conn) == 3
    # It asked from the newest report's day through the day after "now".
    assert "day1=27" in fake.urls[0] and "day2=30" in fake.urls[0]


def test_update_respects_the_10_minute_limit(conn):
    fake = FakeIEM(iem_text("2026-11-29 14:53"))
    update_station(conn, "ACK", NOW, fetch=fake)
    result = update_station(conn, "ACK", NOW + timedelta(minutes=5), fetch=fake)
    assert result["status"] == "skipped"
    assert len(fake.urls) == 1  # didn't ask IEM the second time
    update_station(conn, "ACK", NOW + timedelta(minutes=5), fetch=fake, force=True)
    assert len(fake.urls) == 2  # --force asks anyway


def test_failed_download_leaves_the_data_untouched(conn):
    fake = FakeIEM(error=urllib.error.URLError("no internet"))
    result = update_station(conn, "ACK", NOW, fetch=fake)
    assert result["status"] == "failed"
    assert "no internet" in result["error"]
    assert count(conn) == 1
    assert result["newest"] == datetime(2026, 11, 27, 23, 53)  # still shows what we have
    log = conn.execute("SELECT result FROM update_log WHERE station = 'ACK'").fetchone()[0]
    assert log.startswith("failed")


def test_iem_error_message_is_reported(conn):
    result = update_station(conn, "ACK", NOW, fetch=FakeIEM("ERROR: Unknown station"))
    assert result["status"] == "failed"
    assert "Unknown station" in result["error"]
    assert count(conn) == 1


def test_empty_database_fetches_a_year():
    empty = sqlite3.connect(":memory:")
    fake = FakeIEM(iem_text("2026-11-29 14:53"))
    update_station(empty, "ACK", NOW, fetch=fake)
    assert "year1=2025&month1=11&day1=29" in fake.urls[0]


def test_main_prints_the_age_and_reruns_the_rules(tmp_path, capsys, monkeypatch):
    db = tmp_path / "test.db"
    conn = sqlite3.connect(db)
    create_tables(conn)
    conn.execute("INSERT INTO airports VALUES ('ACK', 'Test', -14.5, NULL, 'America/New_York', 41.2541, -70.0589)")
    conn.execute("INSERT INTO runways VALUES ('ACK', '24', 240, 1)")
    conn.execute("INSERT INTO minimums VALUES ('tester', 3000, 5, 5, 15, 20, 8, NULL)")
    conn.commit()
    conn.close()
    monkeypatch.setattr(update, "utc_now", lambda: NOW)

    main(station="kack", db_path=str(db), fetch=FakeIEM(iem_text("2026-11-29 14:53")))

    printed = capsys.readouterr().out
    assert "Checked IEM: added 1 new ACK reports." in printed
    assert "Latest ACK report: 2026-11-29 14:53 UTC (7 minutes ago)." in printed
    assert "WARNING" not in printed
    assert "Re-ran the rules on 1 reports using tester's minimums." in printed


def test_main_warns_when_the_latest_report_is_late(tmp_path, capsys, monkeypatch):
    db = tmp_path / "test.db"
    monkeypatch.setattr(update, "utc_now", lambda: NOW)
    main(station="ACK", db_path=str(db), fetch=FakeIEM(error=TimeoutError("timed out")))
    assert "No ACK reports in the database yet." in capsys.readouterr().out

    conn = sqlite3.connect(db)
    conn.execute("INSERT INTO metars (station, valid) VALUES ('ACK', '2026-11-27 23:53')")
    conn.commit()
    conn.close()
    main(station="ACK", db_path=str(db), force=True, fetch=FakeIEM(error=TimeoutError("timed out")))
    printed = capsys.readouterr().out
    assert "Couldn't update from IEM: timed out" in printed
    assert "Your existing data is unchanged." in printed
    assert "(39 hours ago)" in printed
    assert "WARNING: that report is late" in printed


def test_too_many_requests_gets_a_plain_english_message(conn):
    busy = urllib.error.HTTPError(update.IEM_URL, 429, "Too Many Requests", None, None)
    result = update_station(conn, "ACK", NOW, fetch=FakeIEM(error=busy))
    assert result["status"] == "failed"
    assert result["error"] == "IEM says too many requests right now; try again in a few minutes"
    assert count(conn) == 1


def test_download_problem():
    busy = urllib.error.HTTPError("u", 429, "Too Many Requests", None, None)
    down = urllib.error.HTTPError("u", 504, "Gateway Timeout", None, None)
    offline = urllib.error.URLError("no internet")
    assert update.download_problem(busy, "IEM") == "IEM says too many requests right now; try again in a few minutes"
    assert update.download_problem(down, "IEM") == "IEM is having trouble (error 504); try again in a few minutes"
    assert update.download_problem(offline, "IEM") == "<urlopen error no internet>"
