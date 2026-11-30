"""Tests for dashboard.py, using a tiny in-memory database."""

import sqlite3
from datetime import date, datetime, timedelta, timezone

import pandas as pd
import pytest

from dashboard import (
    CATEGORY_COLORS,
    CATEGORY_ORDER,
    category_share_by_month,
    contrast_ratio,
    first_bar_labels,
    forecast_periods,
    issues_frame,
    label_text_color,
    is_missing_data,
    latest_status,
    limits_are_placeholder,
    needs_flagging,
    pilot_names,
    report_date_range,
    runways_are_approximate,
    taf_status,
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


@pytest.fixture
def history():
    """A database with reports and results over two months."""
    c = sqlite3.connect(":memory:")
    create_tables(c)
    rows = [  # (valid, category)
        ("2026-10-31 23:53", "LIFR"),
        ("2026-11-01 00:53", "VFR"), ("2026-11-01 01:53", "VFR"),
        ("2026-11-01 02:53", "IFR"), ("2026-11-02 03:53", None),
    ]
    for valid, category in rows:
        c.execute("INSERT INTO metars (station, valid) VALUES ('ACK', ?)", (valid,))
        c.execute("INSERT INTO conditions (station, valid, category) VALUES ('ACK', ?, ?)", (valid, category))
    issues = [
        ("2026-10-31 23:53", "flight_category", "LIFR: ceiling 200 ft, visibility 0.5 mi"),
        ("2026-11-01 01:53", "gust", "Gusts 30 kt over my 20 kt limit"),
        ("2026-11-01 02:53", "flight_category", "IFR: ceiling 800 ft, visibility 10 mi"),
        ("2026-11-01 02:53", "gust", "Gusts 25 kt over my 20 kt limit"),
        ("2026-11-02 03:53", "flight_category", "Flight category unknown: visibility missing"),
    ]
    c.executemany("INSERT INTO issues VALUES ('ACK', ?, 'tester', ?, ?)", issues)
    c.execute("INSERT INTO issues VALUES ('ACK', '2026-11-01 01:53', 'other', 'gust', 'not mine')")
    return c


def test_report_date_range(history):
    assert report_date_range(history, "ACK") == (date(2026, 10, 31), date(2026, 11, 2))
    assert report_date_range(history, "BOS") is None


def test_issues_frame_columns_order_and_pilot(history):
    df = issues_frame(history, "ACK", "tester", date(2026, 10, 1), date(2026, 11, 30))
    assert list(df.columns) == ["Time (UTC)", "Category", "Issue", "Reason"]
    assert len(df) == 5                                   # not the other pilot's issue
    assert df["Time (UTC)"].iloc[0] == "2026-11-02 03:53"  # newest first
    assert df["Category"].iloc[0] == "Unknown"            # missing category is labeled
    assert set(df["Issue"]) == {"Flight category", "Gusts"}  # friendly names


def test_issues_frame_filters(history):
    nov = issues_frame(history, "ACK", "tester", date(2026, 11, 1), date(2026, 11, 1))
    assert len(nov) == 3  # only Nov 1: end date is included, Oct 31 and Nov 2 are not
    gusts = issues_frame(history, "ACK", "tester", date(2026, 10, 1), date(2026, 11, 30), rules=["gust"])
    assert list(gusts["Issue"]) == ["Gusts", "Gusts"]
    ifr = issues_frame(history, "ACK", "tester", date(2026, 10, 1), date(2026, 11, 30), categories=["IFR"])
    assert set(ifr["Time (UTC)"]) == {"2026-11-01 02:53"}


def test_category_share_by_month(history):
    df = category_share_by_month(history, "ACK", date(2026, 10, 1), date(2026, 11, 30))
    oct_ = df[df["month"] == "2026-10"]
    assert list(oct_["category"]) == ["LIFR"] and oct_["share"].iloc[0] == 1.0
    nov = df[df["month"] == "2026-11"]
    assert list(nov["category"]) == ["VFR", "IFR"]          # best to worst; unknown left out
    assert list(nov["share"]) == pytest.approx([2 / 3, 1 / 3])  # shares, not counts
    assert nov["share"].sum() == pytest.approx(1.0)


def test_category_colors_cover_every_category():
    for theme in ("light", "dark"):
        assert list(CATEGORY_COLORS[theme]) == CATEGORY_ORDER


def test_contrast_ratio_and_label_text_color():
    assert contrast_ratio("#ffffff", "#000000") == pytest.approx(21.0)
    assert contrast_ratio("#ffffff", "#ffffff") == pytest.approx(1.0)
    assert label_text_color("#000080") == "#ffffff"  # dark fill -> white text
    assert label_text_color("#ffff66") == "#191919"  # light fill -> dark text
    # Every flight category color gets a readable label in both modes.
    for theme in ("light", "dark"):
        for fill in CATEGORY_COLORS[theme].values():
            assert contrast_ratio(label_text_color(fill), fill) >= 4


def share_for(first_month_shares):
    """A tiny share table: the given shares for 2026-01, then an even split for 2026-02."""
    rows = [("2026-01", c, s) for c, s in first_month_shares.items()]
    rows += [("2026-02", c, 0.25) for c in CATEGORY_ORDER]
    df = pd.DataFrame(rows, columns=["month", "category", "share"])
    df["order"] = df["category"].map(CATEGORY_ORDER.index)
    return df


def test_first_bar_labels_only_where_they_fit():
    share = share_for({"VFR": 0.80, "MVFR": 0.05, "IFR": 0.10, "LIFR": 0.05})
    labels = first_bar_labels(share, plot_height_px=320)  # 22 px needed = 6.9% of 320
    assert list(labels["category"]) == ["VFR", "IFR"]    # 5% sections (16 px) don't fit
    assert set(labels["month"]) == {"2026-01"}           # only the oldest bar
    assert list(labels["middle"]) == pytest.approx([0.40, 0.90])  # centered in each section


def test_first_bar_labels_come_back_when_the_oldest_bar_changes():
    share = share_for({"VFR": 0.80, "MVFR": 0.05, "IFR": 0.10, "LIFR": 0.05})
    later = share[share["month"] == "2026-02"]  # e.g. the date filter now starts in February
    assert list(first_bar_labels(later, 320)["category"]) == CATEGORY_ORDER  # 25% each: all fit
    assert first_bar_labels(share.iloc[0:0], 320).empty


# --- Forecast (TAF) section ---

def taf_time(day, hour):
    """Nov 30, 2026 (day 30) or Dec 1 (day 31) at an hour UTC, as seconds since 1970."""
    return int((datetime(2026, 11, 30, tzinfo=timezone.utc) + timedelta(days=day - 30, hours=hour)).timestamp())


def taf_block(start, end, change=None, visib="6+", clouds=(("FEW", 9000),), wdir=290, wspd=20, wgst=34):
    return {"timeFrom": taf_time(*start), "timeTo": taf_time(*end), "timeBec": None, "fcstChange": change,
            "probability": None, "wdir": wdir, "wspd": wspd, "wgst": wgst, "visib": visib, "vertVis": None,
            "wxString": None, "clouds": [{"cover": c, "base": b, "type": None} for c, b in clouds]}


# Shaped like the real KACK TAF from Nov 30, 2026, plus a made-up TEMPO.
TEST_TAF = {
    "issued": "2026-11-30 11:34", "valid_from": "2026-11-30 12:00", "valid_to": "2026-12-01 12:00",
    "raw_taf": "TAF KACK 301134Z 3012/0112 ...",
    "blocks": [
        taf_block((30, 12), (30, 14), visib=4, clouds=[("OVC", 2500)], wdir=150, wspd=17, wgst=31),
        taf_block((30, 14), (30, 20), "FM", visib=1, clouds=[("OVC", 800)], wdir=160, wspd=20, wgst=38),
        taf_block((30, 20), (31, 12), "FM"),
        taf_block((31, 3), (31, 6), "TEMPO", visib=2, clouds=(), wspd=None, wdir=None, wgst=None),
    ],
}


def test_taf_status_age_and_expiry():
    status = taf_status(TEST_TAF, datetime(2026, 11, 30, 13, 34))
    assert status["age"] == "2 hours" and not status["expired"]
    assert taf_status(TEST_TAF, datetime(2026, 12, 1, 12, 0))["expired"]


def test_forecast_periods_lists_each_change_from_now_on():
    rows = forecast_periods(TEST_TAF, datetime(2026, 11, 30, 15, 0))
    # The 12:00-14:00 period has already ended, so it's left out.
    assert [(r["From (UTC)"], r["To (UTC)"], r["Category"]) for r in rows] == [
        ("Mon 30 14:00", "Mon 30 20:00", "IFR"),
        ("Mon 30 20:00", "Tue 01 03:00", "VFR"),
        ("Tue 01 03:00", "Tue 01 06:00", "IFR"),   # worst case: the TEMPO
        ("Tue 01 06:00", "Tue 01 12:00", "VFR"),
    ]
    assert rows[0]["Main forecast"] == "wind 160 at 20 G38 kt, 1 mi, ceiling 800 ft"
    assert rows[0]["Might also be"] == ""
    assert rows[2]["Main forecast"] == "wind 290 at 20 G34 kt, more than 6 mi, no ceiling"
    assert rows[2]["Might also be"] == "TEMPO: IFR, wind 290 at 20 G34 kt, 2 mi, no ceiling"


def test_forecast_periods_is_empty_once_the_taf_has_expired():
    assert forecast_periods(TEST_TAF, datetime(2026, 12, 1, 12, 0)) == []
