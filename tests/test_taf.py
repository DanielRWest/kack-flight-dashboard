"""Tests for taf.py. A fake aviationweather.gov stands in for the real download,
so these tests never use the internet."""

import json
import sqlite3
import urllib.error
from datetime import datetime, timedelta, timezone

import pytest

import taf
from load import create_tables
from taf import (
    describe_weather,
    forecast_at,
    latest_taf,
    main,
    parse_taf_response,
    taf_url,
    to_visibility,
    update_taf,
    worst_category,
)

NOW = datetime(2026, 11, 30, 12, 0)


def epoch(day, hour):
    """A UTC time as seconds since 1970 (how aviationweather.gov sends times).
    Day 30 is Nov 30; day 31 means Dec 1."""
    when = datetime(2026, 11, 30, tzinfo=timezone.utc) + timedelta(days=day - 30, hours=hour)
    return int(when.timestamp())


def block(start, end, change=None, wdir=None, wspd=None, wgst=None, visib="", clouds=(),
          wx=None, probability=None, becoming_done=None, vert_vis=None):
    """One decoded time block, shaped like aviationweather.gov's JSON."""
    return {"timeFrom": epoch(*start), "timeTo": epoch(*end), "timeBec": becoming_done and epoch(*becoming_done),
            "fcstChange": change, "probability": probability, "wdir": wdir, "wspd": wspd, "wgst": wgst,
            "visib": visib, "vertVis": vert_vis, "wxString": wx,
            "clouds": [{"cover": cover, "base": base, "type": None} for cover, base in clouds]}


# The real KACK TAF from Nov 30, 2026 (FM blocks only), shortened to three blocks.
REAL_BLOCKS = [
    block((30, 12), (30, 14), wdir=150, wspd=17, wgst=31, visib=4, wx="RA BR", clouds=[("OVC", 2500)]),
    block((30, 14), (30, 16), "FM", wdir=160, wspd=20, wgst=38, visib=1, wx="RA BR", clouds=[("OVC", 800)]),
    block((30, 16), (31, 12), "FM", wdir=290, wspd=20, wgst=34, visib="6+", clouds=[("FEW", 9000)]),
]


def answer(blocks=REAL_BLOCKS, issued="2026-11-30T11:34:00.000Z"):
    """What aviationweather.gov would send back for one TAF."""
    return json.dumps([{"icaoId": "KACK", "issueTime": issued, "validTimeFrom": epoch(30, 12),
                        "validTimeTo": epoch(31, 12), "rawTAF": "TAF KACK 301134Z 3012/0112 ...",
                        "fcsts": blocks}])


class FakeAviationWeather:
    """Stands in for the download: returns set text, and remembers each URL asked for."""

    def __init__(self, text=None, error=None):
        self.text, self.error, self.urls = text, error, []

    def __call__(self, url):
        self.urls.append(url)
        if self.error:
            raise self.error
        return self.text


@pytest.fixture(autouse=True)
def forget_download_attempts():
    """Each test starts as if taf.py had never tried a download."""
    taf._last_attempts.clear()


@pytest.fixture
def conn():
    connection = sqlite3.connect(":memory:")
    create_tables(connection)
    yield connection
    connection.close()


def count(conn):
    return conn.execute("SELECT COUNT(*) FROM tafs").fetchone()[0]


# --- Download and save ---

def test_taf_url_uses_the_icao_code():
    assert taf_url("ACK") == "https://aviationweather.gov/api/data/taf?ids=KACK&format=json"


def test_parse_taf_response_reads_times_as_utc_text():
    taf = parse_taf_response(answer(), "ACK")
    assert taf["issued"] == "2026-11-30 11:34"
    assert taf["valid_from"] == "2026-11-30 12:00"
    assert taf["valid_to"] == "2026-12-01 12:00"
    assert len(taf["blocks"]) == 3


def test_parse_taf_response_picks_the_newest_taf():
    two = json.loads(answer(issued="2026-11-30T05:20:00.000Z")) + json.loads(answer())
    assert parse_taf_response(json.dumps(two), "ACK")["issued"] == "2026-11-30 11:34"


@pytest.mark.parametrize("text", ["", "[]", "Service unavailable", '[{"issueTime": "x"}]'])
def test_parse_taf_response_rejects_answers_without_a_taf(text):
    with pytest.raises(ValueError):
        parse_taf_response(text, "ACK")


def test_update_taf_saves_the_taf(conn):
    fake = FakeAviationWeather(answer())
    result = update_taf(conn, "ACK", NOW, fake)
    assert result == {"status": "updated", "new": True, "error": None}
    assert fake.urls == ["https://aviationweather.gov/api/data/taf?ids=KACK&format=json"]
    assert latest_taf(conn, "ACK")["blocks"] == REAL_BLOCKS


def test_update_taf_waits_10_minutes_between_downloads(conn):
    fake = FakeAviationWeather(answer())
    update_taf(conn, "ACK", NOW, fake)
    assert update_taf(conn, "ACK", NOW + timedelta(minutes=9), fake)["status"] == "skipped"
    assert len(fake.urls) == 1
    assert update_taf(conn, "ACK", NOW + timedelta(minutes=9), fake, force=True)["status"] == "updated"


def test_same_taf_twice_is_saved_once_and_an_amendment_is_added(conn):
    update_taf(conn, "ACK", NOW, FakeAviationWeather(answer()))
    again = update_taf(conn, "ACK", NOW + timedelta(minutes=30), FakeAviationWeather(answer()))
    assert again["new"] is False and count(conn) == 1
    update_taf(conn, "ACK", NOW + timedelta(hours=1),
               FakeAviationWeather(answer(issued="2026-11-30T12:40:00.000Z")))
    assert count(conn) == 2
    assert latest_taf(conn, "ACK")["issued"] == "2026-11-30 12:40"


@pytest.mark.parametrize("error, says", [
    (urllib.error.HTTPError("u", 504, "Gateway Timeout", None, None), "having trouble (error 504)"),
    (urllib.error.HTTPError("u", 429, "Too Many Requests", None, None), "too many requests"),
    (urllib.error.URLError("no internet"), "no internet"),
    (TimeoutError("timed out"), "timed out"),
])
def test_failed_download_leaves_the_data_unchanged(conn, error, says):
    update_taf(conn, "ACK", NOW, FakeAviationWeather(answer()))
    result = update_taf(conn, "ACK", NOW + timedelta(hours=1), FakeAviationWeather(error=error))
    assert result["status"] == "failed" and says in result["error"]
    assert count(conn) == 1
    assert latest_taf(conn, "ACK")["issued"] == "2026-11-30 11:34"


def test_failed_download_also_waits_10_minutes(conn):
    down = FakeAviationWeather(error=urllib.error.HTTPError("u", 504, "Gateway Timeout", None, None))
    update_taf(conn, "ACK", NOW, down)
    assert update_taf(conn, "ACK", NOW + timedelta(minutes=5), down)["status"] == "skipped"
    assert len(down.urls) == 1  # not asked again on every click
    assert update_taf(conn, "ACK", NOW + timedelta(minutes=10), down)["status"] == "failed"


def test_latest_taf_is_none_when_nothing_is_saved(conn):
    assert latest_taf(conn, "ACK") is None


# --- Reading the forecast ---

def test_to_visibility():
    assert to_visibility(4) == 4
    assert to_visibility("6+") == 6   # more than 6 miles: still VFR
    assert to_visibility("0.75") == 0.75
    assert to_visibility("1 1/2") == 1.5
    assert to_visibility("") is None  # not given
    assert to_visibility(None) is None


def test_forecast_at_picks_the_block_covering_that_time():
    [early] = forecast_at(REAL_BLOCKS, datetime(2026, 11, 30, 13, 0))
    assert early["category"] == "MVFR" and early["wind_kt"] == 17
    # An FM block starts exactly at its time.
    [storm] = forecast_at(REAL_BLOCKS, datetime(2026, 11, 30, 14, 0))
    assert storm["category"] == "IFR" and storm["ceiling_ft"] == 800 and storm["gust_kt"] == 38
    [clearing] = forecast_at(REAL_BLOCKS, datetime(2026, 12, 1, 3, 0))
    assert clearing["category"] == "VFR" and clearing["ceiling_ft"] is None


def test_forecast_at_outside_the_taf_is_empty():
    assert forecast_at(REAL_BLOCKS, datetime(2026, 11, 30, 11, 59)) == []
    assert forecast_at(REAL_BLOCKS, datetime(2026, 12, 1, 12, 0)) == []


def test_tempo_keeps_whatever_it_does_not_mention():
    blocks = REAL_BLOCKS + [block((30, 18), (30, 22), "TEMPO", visib=2, wx="BR")]
    main_forecast, tempo = forecast_at(blocks, datetime(2026, 11, 30, 19, 0))
    assert main_forecast["category"] == "VFR"
    assert tempo["label"] == "TEMPO" and tempo["category"] == "IFR"
    assert tempo["visibility_sm"] == 2
    # Wind and sky weren't in the TEMPO, so they carry over from the main forecast.
    assert tempo["wind_dir"] == 290 and tempo["gust_kt"] == 34 and tempo["ceiling_ft"] is None
    assert worst_category([main_forecast, tempo]) == "IFR"
    # After the TEMPO period it's gone.
    assert len(forecast_at(blocks, datetime(2026, 11, 30, 22, 0))) == 1


def test_tempo_wind_replaces_direction_speed_and_gust_together():
    blocks = REAL_BLOCKS + [block((30, 18), (30, 22), "TEMPO", wdir="VRB", wspd=5)]
    _, tempo = forecast_at(blocks, datetime(2026, 11, 30, 19, 0))
    assert tempo["wind_variable"] and tempo["wind_dir"] is None
    assert tempo["wind_kt"] == 5 and tempo["gust_kt"] is None


def test_prob_blocks_are_labeled_with_their_chance():
    blocks = REAL_BLOCKS + [
        block((30, 18), (30, 20), "PROB", probability=30, visib=1, wx="FG", clouds=[("OVC", 300)]),
        block((30, 18), (30, 20), "TEMPO", probability=40, visib=3)]
    labels = [p["label"] for p in forecast_at(blocks, datetime(2026, 11, 30, 19, 0))]
    assert labels == ["Main forecast", "PROB30", "PROB40 TEMPO"]
    assert worst_category(forecast_at(blocks, datetime(2026, 11, 30, 19, 0))) == "LIFR"


def test_becmg_gives_both_while_changing_then_only_the_new_weather():
    blocks = REAL_BLOCKS + [block((30, 18), (31, 12), "BECMG", becoming_done=(30, 20),
                                  clouds=[("BKN", 1500)])]
    during = forecast_at(blocks, datetime(2026, 11, 30, 19, 0))
    assert [p["category"] for p in during] == ["VFR", "MVFR"]
    assert during[1]["label"] == "BECMG (changing)"
    [after] = forecast_at(blocks, datetime(2026, 11, 30, 21, 0))
    assert after["category"] == "MVFR" and after["ceiling_ft"] == 1500
    assert after["wind_dir"] == 290  # not mentioned, so unchanged


def test_a_new_fm_block_ends_an_earlier_becmg():
    blocks = [block((30, 12), (30, 18), wdir=150, wspd=10, visib="6+", clouds=[("SKC", None)]),
              block((30, 13), (30, 18), "BECMG", becoming_done=(30, 14), visib=2),
              block((30, 18), (31, 12), "FM", wdir=200, wspd=8, visib="6+", clouds=[("SCT", 4000)])]
    assert forecast_at(blocks, datetime(2026, 11, 30, 15, 0))[0]["category"] == "IFR"
    assert forecast_at(blocks, datetime(2026, 11, 30, 19, 0))[0]["category"] == "VFR"


def test_obscured_sky_counts_as_a_ceiling():
    blocks = [block((30, 12), (31, 12), wdir=0, wspd=0, visib=0.25, wx="FG", vert_vis=100)]
    [fog] = forecast_at(blocks, datetime(2026, 11, 30, 13, 0))
    assert fog["ceiling_ft"] == 100 and fog["category"] == "LIFR"


def test_missing_sky_is_never_reported_as_vfr():
    blocks = [block((30, 12), (31, 12), wdir=200, wspd=8, visib="6+")]  # no clouds given
    [unknown] = forecast_at(blocks, datetime(2026, 11, 30, 13, 0))
    assert unknown["category"] is None
    assert worst_category([unknown]) is None


def test_worst_category():
    assert worst_category([]) is None
    assert worst_category([{"category": "VFR"}, {"category": "MVFR"}]) == "MVFR"
    # Unknown + VFR can't be confirmed as VFR, but unknown + IFR is at least IFR.
    assert worst_category([{"category": "VFR"}, {"category": None}]) is None
    assert worst_category([{"category": "IFR"}, {"category": None}]) == "IFR"


def test_describe_weather():
    [storm] = forecast_at(REAL_BLOCKS, datetime(2026, 11, 30, 14, 0))
    assert describe_weather(storm) == "wind 160 at 20 G38 kt, 1 mi RA BR, ceiling 800 ft"
    [clearing] = forecast_at(REAL_BLOCKS, datetime(2026, 12, 1, 3, 0))
    assert describe_weather(clearing) == "wind 290 at 20 G34 kt, more than 6 mi, no ceiling"


# --- Command line ---

def test_main_prints_the_forecast(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr("taf.utc_now", lambda: NOW)
    main("kack", db_path=str(tmp_path / "test.db"), fetch=FakeAviationWeather(answer()))
    out = capsys.readouterr().out
    assert "Downloaded the ACK TAF (new)" in out
    assert "not an official weather briefing" in out
    assert "From Mon 14:00 UTC: IFR" in out
    assert "expired" not in out


def test_main_warns_about_an_expired_taf_after_a_failed_download(tmp_path, monkeypatch, capsys):
    db = str(tmp_path / "test.db")
    monkeypatch.setattr("taf.utc_now", lambda: NOW)
    main("ACK", db_path=db, fetch=FakeAviationWeather(answer()))
    monkeypatch.setattr("taf.utc_now", lambda: NOW + timedelta(days=2))
    main("ACK", db_path=db, fetch=FakeAviationWeather(error=urllib.error.URLError("no internet")))
    out = capsys.readouterr().out
    assert "Your saved data is unchanged." in out
    assert "WARNING: this TAF has expired" in out
