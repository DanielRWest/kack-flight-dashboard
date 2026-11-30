"""Tests for rules.py. Each rule is tested with made-up numbers, including the
exact boundary values where the answer changes."""

from datetime import datetime, timedelta

from rules import (
    below_minimums,
    category_from_ceiling,
    category_from_visibility,
    flight_category,
    fog_outlook_message,
    fog_outlook_rates,
    fog_risk,
    gust_over_limit,
    lowest_ceiling,
    wind_over_limit,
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
