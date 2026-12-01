"""Tests for rules.py. Each rule is tested with made-up numbers, including the
exact boundary values where the answer changes."""

import math
from datetime import datetime, timedelta

import pytest

from rules import (
    below_minimums,
    best_runway,
    category_from_ceiling,
    category_from_visibility,
    crosswind_over_limit,
    describe_age,
    flight_category,
    fog_outlook_message,
    fog_outlook_rates,
    fog_risk,
    gust_over_limit,
    is_night,
    lowest_ceiling,
    magnetic_to_true,
    report_is_late,
    sun_elevation,
    visibility_minimum,
    wind_components,
    wind_over_limit,
    wind_sector,
)


def test_lowest_ceiling_uses_only_broken_overcast_or_obscured():
    assert lowest_ceiling([("SCT", 300), ("OVC", 800)]) == 800  # SCT doesn't count
    assert lowest_ceiling([("BKN", 2500), ("OVC", 1200)]) == 1200  # lowest one wins
    assert lowest_ceiling([("VV ", 200)]) == 200  # stray space, like the real data
    assert lowest_ceiling([("CLR", None), (None, None)]) is None  # no ceiling
    assert lowest_ceiling([]) is None


def test_category_from_ceiling_boundaries():
    assert category_from_ceiling(None) == "VFR"
    assert category_from_ceiling(499) == "LIFR"
    assert category_from_ceiling(500) == "IFR"
    assert category_from_ceiling(999) == "IFR"
    assert category_from_ceiling(1000) == "MVFR"
    assert category_from_ceiling(3000) == "MVFR"
    assert category_from_ceiling(3100) == "VFR"


def test_category_from_visibility_boundaries():
    assert category_from_visibility(0.75) == "LIFR"
    assert category_from_visibility(1) == "IFR"
    assert category_from_visibility(2.5) == "IFR"
    assert category_from_visibility(3) == "MVFR"
    assert category_from_visibility(5) == "MVFR"
    assert category_from_visibility(10) == "VFR"


def test_flight_category_takes_the_worse_of_ceiling_and_visibility():
    assert flight_category(None, 10) == "VFR"       # clear and 10 miles
    assert flight_category(800, 10) == "IFR"        # low ceiling, good visibility
    assert flight_category(None, 2) == "IFR"        # fog under a clear sky
    assert flight_category(2000, 0.5) == "LIFR"     # MVFR ceiling, LIFR visibility


def test_flight_category_with_missing_visibility():
    assert flight_category(400, None) == "LIFR"  # bad ceiling is still reported
    assert flight_category(None, None) is None   # can't confirm VFR


def test_below_minimums():
    # Example limits: 3,000 ft ceiling, 5 mi visibility.
    assert below_minimums(None, 10, 3000, 5) is False   # clear, 10 mi
    assert below_minimums(2500, 10, 3000, 5) is True    # ceiling too low
    assert below_minimums(None, 4, 3000, 5) is True     # visibility too low
    assert below_minimums(3000, 5, 3000, 5) is False    # exactly at minimums is OK
    assert below_minimums(2500, None, 3000, 5) is True  # ceiling alone is enough
    assert below_minimums(None, None, 3000, 5) is None  # can't tell


def test_wind_over_limit():
    assert wind_over_limit(16, 15) is True
    assert wind_over_limit(15, 15) is False  # exactly at the limit is OK
    assert wind_over_limit(None, 15) is None
    assert wind_over_limit(16, None) is None


def test_gust_over_limit():
    assert gust_over_limit(25, 20) is True
    assert gust_over_limit(20, 20) is False
    assert gust_over_limit(None, 20) is False  # no gust reported = no gusts
    assert gust_over_limit(25, None) is None   # no limit set


def test_fog_risk_levels_by_spread():
    assert fog_risk(60, 60, "VFR") == "high"       # 0 F apart
    assert fog_risk(60, 59, "VFR") == "high"       # 1 F = 0.6 C
    assert fog_risk(60, 58, "MVFR") == "moderate"  # 2 F = 1.1 C
    assert fog_risk(60, 57, "VFR") == "moderate"   # 3 F = 1.7 C
    assert fog_risk(60, 56, "VFR") == "none"       # 4 F = 2.2 C
    assert fog_risk(None, 55, "VFR") is None       # can't tell


def test_fog_risk_is_quiet_when_already_ifr():
    assert fog_risk(60, 60, "IFR") == "none"
    assert fog_risk(60, 60, "LIFR") == "none"
    # Unknown category (e.g. visibility missing): still warn.
    assert fog_risk(60, 60, None) == "high"


def test_fog_outlook_rates_counts_what_happened_next():
    t = datetime(2026, 1, 1, 0, 0)
    reports = [
        (t, 60, 60, "VFR"),                       # high; IFR 1 hour later -> turned bad
        (t + timedelta(hours=1), 60, 60, "IFR"),  # already IFR -> skipped
        (t + timedelta(hours=10), 60, 58, "VFR"), # moderate; next IFR is 4 hours later -> not counted
        (t + timedelta(hours=12), 60, 50, "VFR"), # spread 10 F -> "none"; IFR 2 hours later
        (t + timedelta(hours=14), 60, 50, "IFR"), # already IFR -> skipped
        (t + timedelta(hours=20), 60, 50, "VFR"), # spread 10 F -> "none"; nothing after
        (t + timedelta(hours=22), None, 50, "VFR"),  # missing temp -> skipped
    ]
    rates = fog_outlook_rates(reports)
    assert rates["high"] == (1, 1)
    assert rates["moderate"] == (1, 0)
    assert rates["none"] == (2, 1)


def test_fog_outlook_rates_sorts_by_time_first():
    t = datetime(2026, 1, 1, 0, 0)
    out_of_order = [(t + timedelta(hours=1), 60, 60, "IFR"), (t, 60, 60, "VFR")]
    assert fog_outlook_rates(out_of_order)["high"] == (1, 1)


def test_fog_outlook_message():
    rates = {"high": (1451, 609), "moderate": (2425, 590), "none": (100, 1)}
    assert fog_outlook_message("high", rates) == (
        "High fog risk: in past reports like this, conditions turned IFR or LIFR "
        "within 3 hours about 42% of the time (1,451 reports).")
    assert fog_outlook_message("none", rates) is None
    assert fog_outlook_message(None, rates) is None
    assert fog_outlook_message("moderate", {"moderate": (0, 0)}) == (
        "Moderate fog risk (no past reports to compare yet).")


def test_wind_sector():
    assert wind_sector(0, 10) == "north" and wind_sector(360, 10) == "north"
    assert wind_sector(44, 10) == "north" and wind_sector(45, 10) == "east"  # edges
    assert wind_sector(90, 10) == "east"
    assert wind_sector(180, 10) == "south"
    assert wind_sector(270, 10) == "west" and wind_sector(314, 10) == "west"
    assert wind_sector(0, 0) == "calm"
    assert wind_sector(None, 5) == "variable"
    assert wind_sector(180, None) is None


def test_fog_outlook_rates_by_wind():
    t = datetime(2026, 1, 1, 0, 0)
    reports = [
        (t, 60, 60, "VFR", "east"),                        # high, east; IFR next hour
        (t + timedelta(hours=1), 60, 60, "IFR", "east"),   # already IFR -> skipped
        (t + timedelta(hours=10), 60, 60, "VFR", "west"),  # high, west; nothing after
        (t + timedelta(hours=20), 60, 60, "VFR", None),    # high, wind missing: overall only
    ]
    rates = fog_outlook_rates(reports)
    assert rates["high"] == (3, 1)
    assert rates[("high", "east")] == (1, 1)
    assert rates[("high", "west")] == (1, 0)
    assert ("high", None) not in rates


def test_fog_outlook_message_uses_the_wind_when_there_are_enough_reports():
    rates = {"high": (1451, 609), ("high", "east"): (300, 180), ("high", "west"): (20, 1)}
    assert fog_outlook_message("high", rates, "east") == (
        "High fog risk with an east wind: in past reports like this, conditions turned IFR "
        "or LIFR within 3 hours about 60% of the time (300 reports).")
    # Only 20 west-wind reports: too few, so the overall chance is used.
    assert fog_outlook_message("high", rates, "west") == fog_outlook_message("high", rates)
    # A wind with no past reports at all: the overall chance.
    assert fog_outlook_message("high", rates, "calm") == fog_outlook_message("high", rates)


# ACK runways converted to TRUE headings with -14.5 variation.
ACK_RUNWAYS_TRUE = [("06", 45.5), ("24", 225.5), ("15", 135.5), ("33", 315.5)]


def test_magnetic_to_true():
    assert magnetic_to_true(240, -14.5) == pytest.approx(225.5)  # west variation subtracts
    assert magnetic_to_true(5, -14.5) == pytest.approx(350.5)    # wraps around past north
    assert magnetic_to_true(355, 10) == pytest.approx(5)         # east variation, wraps the other way


def test_wind_components_basic_angles():
    head, cross = wind_components(90, 10, 90)    # straight down the runway
    assert head == pytest.approx(10) and cross == pytest.approx(0)
    head, cross = wind_components(180, 10, 90)   # 90 degrees off: all crosswind
    assert head == pytest.approx(0, abs=1e-9) and cross == pytest.approx(10)
    head, cross = wind_components(270, 10, 90)   # from behind: tailwind
    assert head == pytest.approx(-10) and cross == pytest.approx(0, abs=1e-9)
    head, cross = wind_components(120, 10, 90)   # 30 degrees off: half is crosswind
    assert cross == pytest.approx(5)
    head, cross = wind_components(60, 10, 90)    # 30 degrees off the other side: still positive
    assert cross == pytest.approx(5)


def test_wind_components_across_north():
    # Wind from 350 onto a runway heading 010 is only 20 degrees off, not 340.
    head, cross = wind_components(350, 10, 10)
    assert head == pytest.approx(10 * math.cos(math.radians(20)))
    assert cross == pytest.approx(10 * math.sin(math.radians(20)))


def test_true_vs_magnetic_matters_at_ack():
    # Wind from 240 TRUE looks lined up with runway 24 (240 magnetic), but runway 24
    # is really 225.5 true, so there's a 14.5-degree angle and real crosswind.
    _, cross = wind_components(240, 10, magnetic_to_true(240, -14.5))
    assert cross == pytest.approx(10 * math.sin(math.radians(14.5)))  # about 2.5 kt
    assert cross > 2.4


def test_best_runway_picks_least_crosswind_then_headwind():
    # Wind from 225 true: runway 24 (225.5 true) is almost straight into the wind.
    name, head, cross = best_runway(225, 20, ACK_RUNWAYS_TRUE)
    assert name == "24" and head > 19.9 and cross < 0.2
    # Wind from 45 true: same crosswind on 06 and 24, but 06 has the headwind.
    name, head, _ = best_runway(45, 20, ACK_RUNWAYS_TRUE)
    assert name == "06" and head > 0
    # Wind from 135 true: runway 15.
    assert best_runway(135, 20, ACK_RUNWAYS_TRUE)[0] == "15"
    assert best_runway(90, 10, []) is None


def test_crosswind_over_limit():
    # Wind from 90 true is 44.5 degrees off runways 06 and 15: about 7 kt crosswind at 10 kt.
    assert crosswind_over_limit(90, 10, None, ACK_RUNWAYS_TRUE, 8) is False
    assert crosswind_over_limit(90, 10, 15, ACK_RUNWAYS_TRUE, 8) is True   # the gust counts
    assert crosswind_over_limit(225, 25, None, ACK_RUNWAYS_TRUE, 8) is False  # strong but straight down 24


def test_crosswind_calm_variable_and_missing():
    assert crosswind_over_limit(0, 0, None, ACK_RUNWAYS_TRUE, 8) is False     # calm
    assert crosswind_over_limit(None, 5, None, ACK_RUNWAYS_TRUE, 8) is False  # variable, 5 kt: worst case 5
    assert crosswind_over_limit(None, 10, None, ACK_RUNWAYS_TRUE, 8) is True  # variable, 10 kt: worst case 10
    assert crosswind_over_limit(90, None, None, ACK_RUNWAYS_TRUE, 8) is None  # wind missing
    assert crosswind_over_limit(90, 10, None, ACK_RUNWAYS_TRUE, None) is None # no limit set
    assert crosswind_over_limit(90, 10, None, [], 8) is None                  # no runways


def test_report_is_late():
    now = datetime(2026, 11, 29, 15, 0)
    assert report_is_late(now - timedelta(minutes=10), now) is False
    assert report_is_late(now - timedelta(minutes=75), now) is False  # exactly 75 is OK
    assert report_is_late(now - timedelta(minutes=76), now) is True
    assert report_is_late(now - timedelta(days=2), now) is True
    assert report_is_late(None, now) is True  # no reports at all


def test_describe_age():
    assert describe_age(timedelta(seconds=30)) == "just now"
    assert describe_age(timedelta(minutes=1)) == "1 minute"
    assert describe_age(timedelta(minutes=12)) == "12 minutes"
    assert describe_age(timedelta(minutes=119)) == "119 minutes"
    assert describe_age(timedelta(hours=3)) == "3 hours"
    assert describe_age(timedelta(hours=47)) == "47 hours"
    assert describe_age(timedelta(days=2, hours=5)) == "2 days"


# --- Day and night ---
# Known answers for ACK (41.2541, -70.0589) from sunrise-sunset.org.

ACK_LAT, ACK_LON = 41.2541, -70.0589


@pytest.mark.parametrize("when, expected", [
    (datetime(2026, 11, 30, 21, 42, 53), -6.0),    # Nov 30 civil twilight ends
    (datetime(2026, 11, 30, 11, 15, 1), -6.0),     # Nov 30 civil twilight begins
    (datetime(2026, 6, 22, 0, 50, 35), -6.0),      # Jun 21 civil twilight ends (evening, local)
    (datetime(2026, 6, 21, 8, 33, 36), -6.0),      # Jun 21 civil twilight begins
    (datetime(2026, 11, 30, 21, 12, 21), -0.833),  # Nov 30 sunset (standard sunset angle)
    (datetime(2026, 6, 21, 9, 7, 23), -0.833),     # Jun 21 sunrise
])
def test_sun_elevation_matches_published_times(when, expected):
    assert sun_elevation(ACK_LAT, ACK_LON, when) == pytest.approx(expected, abs=0.1)


def test_is_night():
    assert is_night(ACK_LAT, ACK_LON, datetime(2026, 11, 30, 17, 0)) is False  # noon local
    assert is_night(ACK_LAT, ACK_LON, datetime(2026, 12, 1, 5, 0)) is True    # midnight local
    assert is_night(None, ACK_LON, datetime(2026, 11, 30, 17, 0)) is None     # location unknown
    assert is_night(141.25, ACK_LON, datetime(2026, 11, 30, 17, 0)) is None   # impossible latitude


def test_visibility_minimum():
    assert visibility_minimum(3, 5, night=False) == 3
    assert visibility_minimum(3, 5, night=True) == 5
    assert visibility_minimum(3, 5, night=None) == 5        # can't tell: the stricter one
    assert visibility_minimum(3, None, night=True) == 3     # blank night limit: use the day one
    assert visibility_minimum(None, 5, night=False) is None  # blank day limit: check skipped
    assert visibility_minimum(None, None, night=None) is None
