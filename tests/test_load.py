"""Tests for load.py, using a tiny fake CSV and a temporary database."""

import sqlite3
from pathlib import Path

import pytest

from load import (
    LIMITS,
    REFERENCE_TABLES,
    create_tables,
    limit_problems,
    load_csv,
    load_reference,
    main,
    row_to_record,
    save_minimums,
    to_flag,
    to_text,
)

# The project's real reference/ folder (one level up from tests/).
REAL_REFERENCE_DIR = Path(__file__).parent.parent / "reference"

# Tiny made-up reference files. "kack" is deliberately lowercase ICAO.
FAKE_REFERENCE = {
    "airports.csv": ("station,name,mag_var_deg,timezone,lat,lon,notes\n"
                     "kack,Test Airport,-14.5,America/New_York,41.2541,-70.0589,test\n"),
    "runways.csv": ("station,runway,heading_mag,approximate\n"
                    "ACK,06,60,yes\nACK,24,240,yes\nACK,15,150,no\nACK,33,330,no\n"),
    "minimums.csv": ("name,ceiling_ft,vis_day_sm,vis_night_sm,max_wind_kt,"
                     "max_gust_kt,max_crosswind_kt,notes\n"
                     "tester,3000,5,5,15,20,8,fake\n"),
}


def write_reference(folder, files=FAKE_REFERENCE):
    """Write fake reference CSVs into a folder and return the folder."""
    folder.mkdir(exist_ok=True)
    for name, text in files.items():
        (folder / name).write_text(text)
    return folder

HEADER = ("station,valid,tmpf,dwpf,drct,sknt,gust,vsby,"
          "skyc1,skyc2,skyc3,skyc4,skyl1,skyl2,skyl3,skyl4,wxcodes,metar")

FAKE_ROWS = [
    # 1. A normal report: clear sky, no weather.
    "ACK,2026-09-01 00:53,64.00,57.00,150.00,7.00,M,10.00,CLR,M,M,M,M,M,M,M,M,KACK 010053Z 15007KT",
    # 2. Fog: lowercase station, "VV " with a stray space, gusts, missing temperature.
    "ack,2026-09-01 01:53,M,58.00,50.00,20.00,30.00,0.25,VV ,M,M,M,200.00,M,M,M,FG,KACK 010153Z 05020G30KT",
    # 3. Same station and time as row 1, but incomplete (like the real duplicate). Skipped.
    "ACK,2026-09-01 00:53,M,M,150.00,7.00,M,10.00,CLR,M,M,M,M,M,M,M,M,KACK 010053Z AUTO",
]


def write_csv(folder, rows, name="fake.csv"):
    """Write a fake CSV and return its path."""
    path = folder / name
    path.write_text("\n".join([HEADER, *rows]) + "\n")
    return path


@pytest.fixture
def conn():
    """A brand-new database that lives only in memory, with the tables created."""
    connection = sqlite3.connect(":memory:")
    create_tables(connection)
    yield connection
    connection.close()


def test_to_text_treats_M_and_blank_as_missing():
    assert to_text("M") is None
    assert to_text("") is None
    assert to_text("VV ") == "VV"


def test_row_to_record_cleans_values():
    row = dict(zip(HEADER.split(","), FAKE_ROWS[1].split(",")))
    record = dict(zip(HEADER.split(","), row_to_record(row)))
    assert record["station"] == "ACK"   # lowercase fixed
    assert record["tmpf"] is None       # "M" became NULL
    assert record["gust"] == 30.0       # text became a number
    assert record["skyc1"] == "VV"      # stray space removed
    assert record["skyl1"] == 200.0


def test_create_tables_can_run_twice(conn):
    create_tables(conn)  # running it again must not fail or wipe anything
    tables = [r[0] for r in conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")]
    assert tables == ["airports", "conditions", "issues", "kp_index", "metars", "minimums", "runways", "tafs",
                      "update_log"]


def test_create_tables_upgrades_an_older_database():
    # Databases made before the timezone column existed get it added, data kept.
    old = sqlite3.connect(":memory:")
    old.execute("CREATE TABLE airports (station TEXT PRIMARY KEY, name TEXT NOT NULL, "
                "mag_var_deg REAL NOT NULL, notes TEXT)")
    old.execute("INSERT INTO airports VALUES ('ACK', 'Test', -14.5, NULL)")
    create_tables(old)
    create_tables(old)  # and again: no error once it's there
    assert old.execute("SELECT station, timezone FROM airports").fetchall() == [("ACK", None)]


def test_load_csv_skips_duplicate_times_and_keeps_the_first(conn, tmp_path):
    added, skipped = load_csv(conn, write_csv(tmp_path, FAKE_ROWS))
    assert (added, skipped) == (2, 1)
    # The complete first report was kept, not the incomplete copy.
    temp = conn.execute(
        "SELECT tmpf FROM metars WHERE station = 'ACK' AND valid = '2026-09-01 00:53'"
    ).fetchone()[0]
    assert temp == 64.0


def test_loading_twice_does_not_duplicate(conn, tmp_path):
    path = write_csv(tmp_path, FAKE_ROWS)
    load_csv(conn, path)
    added, skipped = load_csv(conn, path)
    assert (added, skipped) == (0, 3)
    assert conn.execute("SELECT COUNT(*) FROM metars").fetchone()[0] == 2


def test_reports_can_be_queried_with_sql(conn, tmp_path):
    load_csv(conn, write_csv(tmp_path, FAKE_ROWS))
    # Reports with visibility under 3 miles: only the fog report.
    rows = conn.execute("SELECT valid, wxcodes FROM metars WHERE vsby < 3").fetchall()
    assert rows == [("2026-09-01 01:53", "FG")]
    # Missing values are stored as NULL, so SQL can find them.
    missing = conn.execute("SELECT COUNT(*) FROM metars WHERE tmpf IS NULL").fetchone()[0]
    assert missing == 1


def test_to_flag_turns_yes_no_into_1_0():
    assert to_flag("yes") == 1
    assert to_flag(" YES ") == 1
    assert to_flag("no") == 0
    assert to_flag("") is None


def test_load_reference_fills_all_three_tables(conn, tmp_path):
    counts = load_reference(conn, write_reference(tmp_path / "reference"))
    assert counts == {"airports": 1, "runways": 4, "minimums": 1}
    # "kack" was cleaned up to ACK, and the variation is a number.
    assert conn.execute("SELECT station, mag_var_deg FROM airports").fetchall() == [("ACK", -14.5)]
    # "yes"/"no" became 1/0, and runway "06" kept its leading zero.
    assert conn.execute(
        "SELECT runway, approximate FROM runways WHERE runway IN ('06', '15') ORDER BY runway"
    ).fetchall() == [("06", 1), ("15", 0)]
    # The tables can be joined with SQL: true heading = magnetic + variation (west is negative).
    true_heading = conn.execute(
        "SELECT r.heading_mag + a.mag_var_deg FROM runways r JOIN airports a USING (station) "
        "WHERE r.runway = '06'"
    ).fetchone()[0]
    assert true_heading == pytest.approx(45.5)


def test_reloading_reference_replaces_the_tables(conn, tmp_path):
    folder = write_reference(tmp_path / "reference")
    load_reference(conn, folder)
    # Edit the file: exact heading for 06, and runway 33 removed.
    (folder / "runways.csv").write_text(
        "station,runway,heading_mag,approximate\nACK,06,63,no\nACK,24,240,yes\nACK,15,150,no\n")
    load_reference(conn, folder)
    rows = conn.execute("SELECT runway, heading_mag FROM runways ORDER BY runway").fetchall()
    assert rows == [("06", 63.0), ("15", 150.0), ("24", 240.0)]  # no old or duplicate rows


def test_real_reference_files_load(conn):
    # Catches typos in the project's actual reference/ files.
    counts = load_reference(conn, REAL_REFERENCE_DIR)
    assert counts == {"airports": 1, "runways": 4, "minimums": 1}
    runways = conn.execute("SELECT runway FROM runways WHERE station = 'ACK' ORDER BY runway")
    assert [r[0] for r in runways] == ["06", "15", "24", "33"]


def test_main_loads_the_chosen_station_into_the_database(tmp_path, monkeypatch, capsys):
    # A fake project folder with data/ACK_metar.csv; main() runs from inside it.
    (tmp_path / "data").mkdir()
    write_csv(tmp_path / "data", FAKE_ROWS, name="ACK_metar.csv")
    write_reference(tmp_path / "reference")
    monkeypatch.chdir(tmp_path)

    main(station="KACK")  # the ICAO code works too

    printed = capsys.readouterr().out
    assert "Added 2 reports for ACK (1 skipped as duplicates)." in printed
    assert "Reference data: 1 airports, 4 runway ends, 1 sets of minimums." in printed
    conn = sqlite3.connect(tmp_path / "data" / "weather.db")
    assert conn.execute("SELECT COUNT(*) FROM metars").fetchone()[0] == 2
    conn.close()


# --- Saving pilot limits (the Settings tab) ---

MINIMUMS_CSV = (
    "name,ceiling_ft,vis_day_sm,vis_night_sm,max_wind_kt,max_gust_kt,max_crosswind_kt,notes\n"
    'student,3000,5,5,15,20,8,"PLACEHOLDER, not real"\n'
    "other,2000,3,5,20,25,12,From my CFI\n"
)
GOOD_LIMITS = {"ceiling_ft": 2500.0, "vis_day_sm": 4.0, "vis_night_sm": 5.0, "max_wind_kt": 15.0,
               "max_gust_kt": 22.0, "max_crosswind_kt": 10.0, "notes": "Solo endorsement, Nov 2026"}


def write_minimums(tmp_path):
    (tmp_path / "minimums.csv").write_text(MINIMUMS_CSV)
    return tmp_path / "minimums.csv"


def test_limit_problems():
    assert limit_problems(GOOD_LIMITS) == []
    assert limit_problems({"max_gust_kt": None}) == []  # blank means "don't check"
    assert limit_problems({"ceiling_ft": 30000}) == [
        "Lowest ceiling must be between 100 and 20,000 ft (it was 30,000)"]
    assert limit_problems({"max_crosswind_kt": 0}) == [
        "Highest crosswind must be between 1 and 60 kt (it was 0)"]
    assert len(limit_problems({"vis_day_sm": -1, "max_wind_kt": 99})) == 2


def test_save_minimums_changes_only_that_pilots_row(tmp_path):
    path = write_minimums(tmp_path)
    save_minimums("student", {**GOOD_LIMITS, "max_gust_kt": None}, tmp_path)
    assert path.read_text() == (
        "name,ceiling_ft,vis_day_sm,vis_night_sm,max_wind_kt,max_gust_kt,max_crosswind_kt,notes\n"
        "student,2500,4,5,15,,10,\"Solo endorsement, Nov 2026\"\n"   # whole numbers stay whole
        "other,2000,3,5,20,25,12,From my CFI\n"                    # unchanged
    )


def test_saved_limits_load_into_the_database(conn, tmp_path):
    write_reference(tmp_path)
    write_minimums(tmp_path)
    save_minimums("student", {**GOOD_LIMITS, "vis_day_sm": 1.5}, tmp_path)
    load_reference(conn, str(tmp_path))
    row = conn.execute("SELECT ceiling_ft, vis_day_sm, max_gust_kt, notes FROM minimums "
                       "WHERE name = 'student'").fetchone()
    assert row == (2500, 1.5, 22, "Solo endorsement, Nov 2026")


def test_bad_limits_change_nothing(tmp_path):
    path = write_minimums(tmp_path)
    with pytest.raises(ValueError, match="Lowest ceiling must be between"):
        save_minimums("student", {**GOOD_LIMITS, "ceiling_ft": 30000}, tmp_path)
    with pytest.raises(ValueError, match="No minimums named 'nobody'"):
        save_minimums("nobody", GOOD_LIMITS, tmp_path)
    assert path.read_text() == MINIMUMS_CSV
    assert not (tmp_path / "minimums.csv.tmp").exists()


def test_limits_have_a_name_and_a_sensible_range():
    for column, (label, low, high, unit) in LIMITS.items():
        assert label and unit, column
        assert low < high, column


def test_limits_match_the_reference_table():
    assert set(LIMITS) == REFERENCE_TABLES["minimums"]["numbers"]
