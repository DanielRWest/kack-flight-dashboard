"""Issue rules: small functions that look at one weather report's values and
say whether something is a problem.

Each rule is "pure": it only uses the values you pass in. It doesn't read
files or the database, and it always gives the same answer for the same
values, which makes it easy to test.

Most rules answer:
    True   there is an issue
    False  no issue
    None   can't tell (a value it needs is missing)
fog_risk is the exception: it answers "high", "moderate", "none", or None.
"""

import math
from datetime import datetime, timedelta

# Cloud cover codes that count as a ceiling: broken, overcast, sky obscured.
CEILING_COVERS = {"BKN", "OVC", "VV"}

# Fog risk levels, by temperature/dew point spread in Celsius.
# The data is in whole degrees F, so: high = 0-1 F apart, moderate = 2-3 F apart.
FOG_HIGH_SPREAD_C = 1
FOG_MODERATE_SPREAD_C = 2

# How far ahead fog_outlook_rates looks for conditions turning IFR/LIFR.
FOG_LOOKAHEAD_HOURS = 3

# A wind-specific fog chance is only used when at least this many past reports
# match; smaller groups give misleading percentages, so the overall one is used.
FOG_MIN_WIND_REPORTS = 50

# Categories where fog risk isn't reported, because it's already bad.
ALREADY_BAD = {"IFR", "LIFR"}

# Flight categories from best to worst. Used to pick the worse of two.
CATEGORIES = ["VFR", "MVFR", "IFR", "LIFR"]


def lowest_ceiling(layers):
    """The ceiling in feet: the lowest broken, overcast, or obscured layer.

    layers is a list of (cover, height_ft) pairs, e.g. [("SCT", 300), ("OVC", 800)].
    Returns None if there is no ceiling (clear sky, or only FEW/SCT clouds).
    """
    heights = [height for cover, height in layers
               if cover is not None and cover.strip() in CEILING_COVERS and height is not None]
    return min(heights) if heights else None


def category_from_ceiling(ceiling_ft):
    """Flight category from the ceiling alone. No ceiling (None) counts as VFR."""
    if ceiling_ft is None:
        return "VFR"
    if ceiling_ft < 500:
        return "LIFR"
    if ceiling_ft < 1000:
        return "IFR"
    if ceiling_ft <= 3000:
        return "MVFR"
    return "VFR"


def category_from_visibility(visibility_sm):
    """Flight category from the visibility alone (statute miles)."""
    if visibility_sm < 1:
        return "LIFR"
    if visibility_sm < 3:
        return "IFR"
    if visibility_sm <= 5:
        return "MVFR"
    return "VFR"


def flight_category(ceiling_ft, visibility_sm):
    """VFR, MVFR, IFR, or LIFR. The worse of the ceiling and visibility decides.

    If visibility is missing, a bad ceiling is still reported, but a good one
    returns None: we can't confirm VFR without knowing the visibility.
    """
    from_ceiling = category_from_ceiling(ceiling_ft)
    if visibility_sm is None:
        return None if from_ceiling == "VFR" else from_ceiling
    from_visibility = category_from_visibility(visibility_sm)
    return max(from_ceiling, from_visibility, key=CATEGORIES.index)


def below_minimums(ceiling_ft, visibility_sm, min_ceiling_ft, min_visibility_sm):
    """True if the ceiling or visibility is below the pilot's minimums.

    No ceiling (None) is fine. Exactly at a minimum is fine (it must be *below*).
    If visibility is missing and the ceiling is fine, returns None (can't tell).
    """
    low_ceiling = ceiling_ft is not None and ceiling_ft < min_ceiling_ft
    if low_ceiling:
        return True
    if visibility_sm is None:
        return None
    return visibility_sm < min_visibility_sm


def wind_over_limit(wind_kt, max_wind_kt):
    """True if the steady wind is over the pilot's limit. None if wind or limit is missing."""
    if wind_kt is None or max_wind_kt is None:
        return None
    return wind_kt > max_wind_kt


def gust_over_limit(gust_kt, max_gust_kt):
    """True if gusts are over the pilot's limit.

    No gust reported (None) means no gusts, so that's not an issue.
    """
    if max_gust_kt is None:
        return None
    if gust_kt is None:
        return False
    return gust_kt > max_gust_kt


def fog_risk(temp_f, dewpoint_f, category):
    """How likely fog or low cloud is to form: "high", "moderate", or "none".

    Based on how close the temperature is to the dew point (converted to Celsius):
        under 1 C apart (0-1 F)  -> "high"
        1 to 2 C apart (2-3 F)   -> "moderate"
        more                     -> "none"
    It's a warning about conditions getting worse, so it returns "none" when
    the report is already IFR or LIFR (the flight category already says so).
    Returns None if temperature or dew point is missing.
    """
    if temp_f is None or dewpoint_f is None:
        return None
    if category in ALREADY_BAD:
        return "none"
    spread_c = (temp_f - dewpoint_f) * 5 / 9
    if spread_c < FOG_HIGH_SPREAD_C:
        return "high"
    if spread_c < FOG_MODERATE_SPREAD_C:
        return "moderate"
    return "none"


def wind_sector(direction, speed):
    """Which way the wind is from, in quarters: "north" (315-045 true), "east"
    (045-135), "south" (135-225), "west" (225-315), or "calm" / "variable".
    None if the wind speed is missing."""
    if speed is None:
        return None
    if speed == 0:
        return "calm"
    if direction is None:
        return "variable"
    return ["north", "east", "south", "west"][int(((direction + 45) % 360) // 90)]


def fog_outlook_rates(reports, hours=FOG_LOOKAHEAD_HOURS):
    """From past reports, how often each fog risk level was followed by IFR/LIFR.

    reports is a list of (time, temp_f, dewpoint_f, category), or with a fifth
    value, the wind sector (see wind_sector). time is a datetime. For each
    report that isn't already IFR/LIFR, it works out the fog risk level, then
    checks whether any report in the next `hours` hours was IFR or LIFR.
    (Already-bad reports are skipped: they'd make "none" look riskier than it
    is, since IFR is usually still IFR an hour later.)

    Returns {level: (reports_at_that_level, how_many_turned_IFR_or_LIFR)},
    e.g. {"high": (1451, 609), ...}, plus {(level, sector): (...)} for each
    wind sector seen, e.g. {("moderate", "east"): (307, 120)}.
    """
    reports = sorted(reports, key=lambda r: r[0])
    rates = {"high": (0, 0), "moderate": (0, 0), "none": (0, 0)}
    for i, (time, temp_f, dewpoint_f, category, *wind) in enumerate(reports):
        level = fog_risk(temp_f, dewpoint_f, category)
        if level is None or category in ALREADY_BAD:
            continue
        window_end = time + timedelta(hours=hours)
        turned_bad = False
        for later_time, _, _, later_category, *_ in reports[i + 1:]:
            if later_time > window_end:
                break
            if later_category in ALREADY_BAD:
                turned_bad = True
                break
        for key in [level] + ([(level, wind[0])] if wind and wind[0] else []):
            count, bad = rates.get(key, (0, 0))
            rates[key] = (count + 1, bad + turned_bad)
    return rates


# How each wind sector reads in a sentence ("with an east wind").
WIND_PHRASES = {"north": "a north wind", "east": "an east wind", "south": "a south wind",
                "west": "a west wind", "calm": "calm wind", "variable": "variable wind"}


def fog_outlook_message(level, rates, sector=None, hours=FOG_LOOKAHEAD_HOURS,
                        min_wind_reports=FOG_MIN_WIND_REPORTS):
    """A plain-English fog warning with the historical chance, or None if no warning.

    With the wind sector, the chance comes from past reports with the same
    fog risk level and wind, if there are at least min_wind_reports of them;
    otherwise from all past reports at that level. e.g.
    "High fog risk with an east wind: in past reports like this, conditions
    turned IFR or LIFR within 3 hours about 55% of the time (412 reports)."
    """
    if level not in ("high", "moderate"):
        return None
    name = f"{level.capitalize()} fog risk"
    by_wind = rates.get((level, sector), (0, 0)) if sector else (0, 0)
    if by_wind[0] >= min_wind_reports:
        count, bad = by_wind
        name += f" with {WIND_PHRASES[sector]}"
    else:
        count, bad = rates.get(level, (0, 0))
    if count == 0:
        return f"{name} (no past reports to compare yet)."
    return (f"{name}: in past reports like this, conditions "
            f"turned IFR or LIFR within {hours} hours about {bad / count:.0%} "
            f"of the time ({count:,} reports).")


def magnetic_to_true(heading_mag, mag_var_deg):
    """Convert a magnetic heading to true, in degrees from 0 up to (not including) 360.

    Variation is stored with WEST as negative, so true = magnetic + variation.
    Example at ACK (about -14.5): runway 24 at 240 magnetic is 225.5 true.
    """
    return (heading_mag + mag_var_deg) % 360


def wind_components(wind_dir_true, wind_kt, runway_true):
    """Split the wind into (headwind, crosswind) for one runway, in knots.

    Both directions must be TRUE degrees (METAR winds are true; convert runway
    headings with magnetic_to_true first).
    headwind: along the runway toward you. Negative means a tailwind.
    crosswind: across the runway, always given as a positive number.
    """
    angle = math.radians(wind_dir_true - runway_true)
    headwind = wind_kt * math.cos(angle)
    crosswind = abs(wind_kt * math.sin(angle))
    return headwind, crosswind


def best_runway(wind_dir_true, wind_kt, runways):
    """The runway end with the least crosswind; if tied, the one with more headwind.

    runways is a list of (name, heading_true) pairs, e.g. [("06", 45.5), ("24", 225.5)].
    Returns (name, headwind, crosswind), or None if there are no runways.
    """
    best = None
    for name, heading_true in runways:
        headwind, crosswind = wind_components(wind_dir_true, wind_kt, heading_true)
        # Round so that runway ends with the same crosswind count as tied.
        key = (round(crosswind, 6), -headwind)
        if best is None or key < best[0]:
            best = (key, (name, headwind, crosswind))
    return None if best is None else best[1]


def crosswind_over_limit(wind_dir_true, wind_kt, gust_kt, runways, max_crosswind_kt):
    """True if the crosswind on the best runway is over the pilot's limit.

    - Gusts count: if there's a gust, the gust speed is used, since that's the
      crosswind you'd have to handle.
    - Calm wind (0 kt) is never an issue.
    - Variable wind (no direction) assumes the worst: all of it is crosswind.
    - Returns None if the wind speed or the limit is missing, or there are no runways.
    """
    if wind_kt is None or max_crosswind_kt is None or not runways:
        return None
    speed = max(wind_kt, gust_kt or 0)
    if speed == 0:
        return False
    if wind_dir_true is None:
        return speed > max_crosswind_kt
    _, _, crosswind = best_runway(wind_dir_true, speed, runways)
    return crosswind > max_crosswind_kt


# The station sends a routine report every hour, so anything older than this is late.
LATE_REPORT_MINUTES = 75


def report_is_late(newest_report_time, now, max_minutes=LATE_REPORT_MINUTES):
    """True if the newest report is more than max_minutes old (or there is none).

    Both times are UTC datetimes. A late report means the conditions shown may
    no longer be current, e.g. the station stopped sending or updates failed.
    """
    if newest_report_time is None:
        return True
    return now - newest_report_time > timedelta(minutes=max_minutes)


def describe_age(age):
    """Turn a timedelta into plain words: "just now", "12 minutes", "3 hours", "2 days"."""
    minutes = int(age.total_seconds() // 60)
    if minutes < 1:
        return "just now"
    if minutes < 120:
        return f"{minutes} minute{'s' if minutes != 1 else ''}"
    hours = minutes // 60
    if hours < 48:
        return f"{hours} hours"
    return f"{hours // 24} days"


# --- Day and night ---

# Night, as the FAA defines it (14 CFR 1.1): from the end of evening civil
# twilight to the start of morning civil twilight, which is when the sun's
# center is more than 6 degrees below the horizon.
CIVIL_TWILIGHT_DEG = -6.0


def sun_elevation(lat, lon, when_utc):
    """The sun's height above the horizon in degrees (negative = below it).

    lat, lon: the place, in degrees (north and east positive, so ACK's
    longitude is about -70). when_utc: a UTC datetime without a time zone,
    like the data. Uses NOAA's solar position equations, which are accurate
    to well under a degree: plenty to tell day from night.
    """
    days = (when_utc - datetime(2000, 1, 1, 12)).total_seconds() / 86400
    t = days / 36525  # Julian centuries since the year 2000
    mean_long = (280.46646 + t * (36000.76983 + t * 0.0003032)) % 360
    anomaly = math.radians(357.52911 + t * (35999.05029 - 0.0001537 * t))
    eccent = 0.016708634 - t * (0.000042037 + 0.0000001267 * t)
    center = (math.sin(anomaly) * (1.914602 - t * (0.004817 + 0.000014 * t))
              + math.sin(2 * anomaly) * (0.019993 - 0.000101 * t)
              + math.sin(3 * anomaly) * 0.000289)
    omega = math.radians(125.04 - 1934.136 * t)
    sun_long = math.radians(mean_long + center - 0.00569 - 0.00478 * math.sin(omega))
    obliquity = math.radians(23 + (26 + (21.448 - t * (46.815 + t * (0.00059 - t * 0.001813)))
                                   / 60) / 60 + 0.00256 * math.cos(omega))
    declination = math.asin(math.sin(obliquity) * math.sin(sun_long))

    # Equation of time (minutes): how far sundial time is ahead of clock time.
    y = math.tan(obliquity / 2) ** 2
    l0 = math.radians(mean_long)
    eq_time = 4 * math.degrees(
        y * math.sin(2 * l0) - 2 * eccent * math.sin(anomaly)
        + 4 * eccent * y * math.sin(anomaly) * math.cos(2 * l0)
        - 0.5 * y * y * math.sin(4 * l0) - 1.25 * eccent * eccent * math.sin(2 * anomaly))

    minutes = when_utc.hour * 60 + when_utc.minute + when_utc.second / 60
    solar_time = (minutes + eq_time + 4 * lon) % 1440
    hour_angle = math.radians(solar_time / 4 - 180)
    lat_r = math.radians(lat)
    cos_zenith = (math.sin(lat_r) * math.sin(declination)
                  + math.cos(lat_r) * math.cos(declination) * math.cos(hour_angle))
    return 90 - math.degrees(math.acos(max(-1.0, min(1.0, cos_zenith))))


def is_night(lat, lon, when_utc):
    """True at night (FAA definition, civil twilight), False by day.
    None if the airport's location is missing or impossible, so it can't tell."""
    if lat is None or lon is None or not (-90 <= lat <= 90 and -180 <= lon <= 180):
        return None
    return sun_elevation(lat, lon, when_utc) < CIVIL_TWILIGHT_DEG


def visibility_minimum(day_sm, night_sm, night):
    """Which visibility limit applies, given whether it's night.

    By day: the day limit. At night: the night limit, or the day limit if the
    night one is blank (so the check isn't silently skipped). If it can't tell
    day from night (None): the stricter (higher) of the two.
    """
    if night is None:
        limits = [v for v in (day_sm, night_sm) if v is not None]
        return max(limits) if limits else None
    if night:
        return night_sm if night_sm is not None else day_sm
    return day_sm
