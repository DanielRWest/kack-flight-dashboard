"""Tests for summarize.py, using a tiny fake CSV instead of the real data file."""

import pytest

from summarize import (
    ceiling_ft,
    data_path,
    format_summary,
    icao_id,
    is_ifr,
    load_reports,
    main,
    normalize_station,
    summarize,
    to_number,
)

HEADER = "station,valid,tmpf,sknt,vsby,skyc1,skyc2,skyc3,skyc4,skyl1,skyl2,skyl3,skyl4"

# Four made-up reports, each chosen to exercise a different rule.
# All have 10 mi visibility, so these test the ceiling rules on their own.
FAKE_ROWS = [
    # 1. Clear sky, normal values. Not IFR.
    "ACK,2026-09-01 00:53,60.00,10.00,10.00,CLR,M,M,M,M,M,M,M",
    # 2. Missing temperature. Low scattered clouds (don't count) above an
    #    overcast layer at 800 ft (does count). IFR.
    "ACK,2026-09-01 01:53,M,20.00,10.00,SCT,OVC,M,M,300.00,800.00,M,M",
    # 3. Missing wind. Broken layer at exactly 1,000 ft. Not IFR (must be *below* 1,000).
    "ACK,2026-09-02 02:53,50.00,M,10.00,BKN,M,M,M,1000.00,M,M,M",
    # 4. Fog: "VV " with a stray trailing space, like the real data. IFR.
    "ACK,2026-09-03 03:53,70.00,6.00,10.00,VV ,M,M,M,200.00,M,M,M",
]


def write_csv(folder, rows):
    """Write a fake CSV into pytest's temporary folder and return its path."""
    path = folder / "fake.csv"
    path.write_text("\n".join([HEADER, *rows]) + "\n")
    return path


@pytest.fixture
def fake_reports(tmp_path):
    """The four fake rows above, loaded through the real load_reports() function."""
    return load_reports(write_csv(tmp_path, FAKE_ROWS))


def test_to_number_treats_M_and_blank_as_missing():
    assert to_number("M") is None
    assert to_number("") is None
    assert to_number(" 64.00 ") == 64.0


def test_to_number_counts_trace_as_zero():
    # Rain and ice columns say "T" for amounts too small to measure.
    assert to_number("T") == 0.0
    assert to_number(" T ") == 0.0
    assert to_number("0.01") == 0.01


def test_load_reports_reads_every_row(fake_reports):
    assert len(fake_reports) == 4
    assert fake_reports[0]["tmpf"] == "60.00"


def test_ceiling_ignores_few_and_scattered_layers(fake_reports):
    assert ceiling_ft(fake_reports[0]) is None   # clear sky: no ceiling at all
    assert ceiling_ft(fake_reports[1]) == 800.0  # skips SCT at 300, uses OVC at 800


def test_ifr_rules(fake_reports):
    assert [is_ifr(row) for row in fake_reports] == [False, True, False, True]


def test_ifr_from_low_visibility_alone(tmp_path):
    rows = [
        # Clear sky but only 2 mi visibility (e.g. fog or haze). IFR.
        "ACK,2026-09-01 00:53,60.00,5.00,2.00,CLR,M,M,M,M,M,M,M",
        # Exactly 3 mi. Not IFR (must be *below* 3).
        "ACK,2026-09-01 01:53,60.00,5.00,3.00,CLR,M,M,M,M,M,M,M",
        # Visibility missing. Not IFR on its own.
        "ACK,2026-09-01 02:53,60.00,5.00,M,CLR,M,M,M,M,M,M,M",
    ]
    reports = load_reports(write_csv(tmp_path, rows))
    assert [is_ifr(row) for row in reports] == [True, False, False]


def test_summary_counts_and_dates(fake_reports):
    s = summarize(fake_reports)
    assert s["count"] == 4
    assert s["start"] == "2026-09-01 00:53"
    assert s["end"] == "2026-09-03 03:53"
    assert s["ifr_count"] == 2


def test_summary_skips_missing_temperature_and_wind(fake_reports):
    s = summarize(fake_reports)
    # Temperatures 60, 50, 70 (the "M" is skipped, not counted as 0).
    assert s["temp_readings"] == 3
    assert s["temp_avg"] == pytest.approx(60.0)
    assert s["temp_min"] == 50.0
    assert s["temp_max"] == 70.0
    # Winds 10, 20, 6.
    assert s["wind_readings"] == 3
    assert s["wind_avg"] == pytest.approx(12.0)
    assert s["wind_max"] == 20.0


def test_all_missing_values_do_not_crash(tmp_path):
    rows = ["ACK,2026-09-01 00:53,M,M,M,M,M,M,M,M,M,M,M"]
    s = summarize(load_reports(write_csv(tmp_path, rows)))
    assert s["temp_avg"] is None
    assert s["wind_max"] is None
    assert "n/a" in format_summary(s)


def test_empty_file_does_not_crash(tmp_path):
    s = summarize(load_reports(write_csv(tmp_path, [])))
    assert s["count"] == 0
    assert "Reports:          0" in format_summary(s)


def test_printed_output_looks_right(fake_reports):
    text = format_summary(summarize(fake_reports))
    assert "Reports:          4" in text
    assert "Temperature (F):  avg 60.0, min 50, max 70  (3 readings)" in text
    assert "IFR (ceiling < 1,000 ft or vis < 3 mi): 2 reports (50.0%)" in text


def test_normalize_station_accepts_iem_and_icao_codes():
    # Already standard, lowercase, or with stray spaces: all become ACK.
    assert normalize_station("ACK") == "ACK"
    assert normalize_station(" ack ") == "ACK"
    # ICAO codes (K + IEM ID), in either case, also become ACK.
    assert normalize_station("KACK") == "ACK"
    assert normalize_station("kack") == "ACK"
    # A 3-letter ID that happens to start with K must NOT lose its K.
    assert normalize_station("KTN") == "KTN"
    # IDs with numbers in them are left alone apart from uppercasing.
    assert normalize_station("1b9") == "1B9"


def test_icao_id_adds_the_k_prefix():
    # aviationweather.gov wants the 4-letter ICAO code, whatever the user typed.
    assert icao_id("ACK") == "KACK"
    assert icao_id("kack") == "KACK"
    assert icao_id(" KACK ") == "KACK"


def test_data_path_uses_uppercase_station_id():
    assert data_path("ACK") == "data/ACK_metar.csv"
    # Lowercase, stray spaces, or the ICAO code all point to the same file.
    assert data_path(" ack ") == "data/ACK_metar.csv"
    assert data_path("KACK") == "data/ACK_metar.csv"


def test_main_reads_the_chosen_stations_file(tmp_path, monkeypatch, capsys):
    # Build a fake project folder with data/XYZ_metar.csv and run main() from inside it.
    (tmp_path / "data").mkdir()
    write_csv(tmp_path / "data", FAKE_ROWS).rename(tmp_path / "data" / "XYZ_metar.csv")
    monkeypatch.chdir(tmp_path)

    main(station="XYZ")

    printed = capsys.readouterr().out
    assert "Reports:          4" in printed
