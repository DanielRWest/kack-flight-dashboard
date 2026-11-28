"""Tests for load.py, using a tiny fake CSV and a temporary database."""

import sqlite3

import pytest

from load import create_tables, load_csv, main, row_to_record, to_text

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
    tables = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")]
    assert tables == ["metars"]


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


def test_main_loads_the_chosen_station_into_the_database(tmp_path, monkeypatch, capsys):
    # A fake project folder with data/ACK_metar.csv; main() runs from inside it.
    (tmp_path / "data").mkdir()
    write_csv(tmp_path / "data", FAKE_ROWS, name="ACK_metar.csv")
    monkeypatch.chdir(tmp_path)

    main(station="KACK")  # the ICAO code works too

    printed = capsys.readouterr().out
    assert "Added 2 reports for ACK (1 skipped as duplicates)." in printed
    conn = sqlite3.connect(tmp_path / "data" / "weather.db")
    assert conn.execute("SELECT COUNT(*) FROM metars").fetchone()[0] == 2
    conn.close()
