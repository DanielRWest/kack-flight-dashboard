"""The KACK flight conditions dashboard. Run it with:

    streamlit run app.py

It opens in your web browser. It runs only on your computer.

Settings for testing (normally not needed):
    KACK_DB=path/to/test.db   use a different database
    KACK_OFFLINE=1            never contact IEM (the tests use this)
"""

import os
import sqlite3

import streamlit as st

from dashboard import (
    latest_status,
    limits_are_placeholder,
    needs_flagging,
    pilot_names,
    runways_are_approximate,
)
from flag import flag_reports
from load import DB_PATH
from summarize import DEFAULT_STATION, normalize_station
from update import MIN_MINUTES_BETWEEN_CHECKS, update_station, utc_now

DB = os.environ.get("KACK_DB", DB_PATH)
OFFLINE = os.environ.get("KACK_OFFLINE") == "1"

# How each verdict is shown: Streamlit box, icon, and a plain-English line.
VERDICTS = {
    "GO": (st.success, "✅", "within {pilot}'s minimums"),
    "CAUTION": (st.warning, "⚠️", "no limits exceeded, but read the reasons below"),
    "NO-GO": (st.error, "⛔", "outside {pilot}'s minimums"),
    "UNKNOWN": (st.error, "🕒", "the latest report is {age} old, so conditions may have changed"),
}

st.set_page_config(page_title="KACK Flight Conditions", page_icon="✈️", layout="wide")
st.title("KACK Flight Conditions")
st.warning("**Planning aid only, not an official weather briefing.** "
           "Always get an official briefing before you fly.", icon="⚠️")

conn = sqlite3.connect(DB)

with st.sidebar:
    station = normalize_station(st.text_input("Station", DEFAULT_STATION))
    names = pilot_names(conn)
    if not names:
        st.error("No minimums found. Add a row to reference/minimums.csv and run: python load.py ACK")
        st.stop()
    pilot = st.selectbox("Whose minimums", names)
    check_now = st.button("Check IEM now", disabled=OFFLINE,
                          help=f"Normally checked automatically, at most every "
                               f"{MIN_MINUTES_BETWEEN_CHECKS} minutes.")

# Fetch new reports (at most every 10 minutes, unless the button was pressed).
now = utc_now()
added = 0
if not OFFLINE:
    with st.spinner("Checking IEM for new reports..."):
        result = update_station(conn, station, now, force=check_now)
    added = result["added"]
    if result["status"] == "failed":
        st.info(f"Couldn't update from IEM ({result['error']}). Showing the data already saved.")

if added or needs_flagging(conn, station, pilot):
    with st.spinner("Running the rules..."):
        flag_reports(conn, station, pilot)

status = latest_status(conn, station, pilot, now)
if status is None:
    st.error(f"No {station} reports in the database yet. Run: python load.py {station}")
    st.stop()

# --- Status card ---
st.subheader("Latest report")
box, icon, line = VERDICTS[status["verdict"]]
box(f"### {status['verdict']}\n{line.format(pilot=pilot, age=status['age'])}", icon=icon)

col1, col2, col3, col4 = st.columns(4)
col1.metric("Flight category", status["category"] or "Unknown")
col2.metric("Report time (UTC)", status["valid"][5:], f"{status['age']} ago",
            delta_color="off", help=f"Full date: {status['valid']} UTC")
if status["best_runway"]:
    col3.metric("Best runway", status["best_runway"])
    col4.metric("Crosswind", f"{status['crosswind_kt']:.0f} kt")
else:
    col3.metric("Best runway", "Any (calm or variable)")
    col4.metric("Crosswind", "—")

if status["issues"]:
    st.markdown("**Why:**\n" + "\n".join(f"- {reason}" for _, reason in status["issues"]))
else:
    st.markdown("**No issues found** for this report.")
st.code(status["metar"] or "(raw report not available)", language=None)

notes = []
if limits_are_placeholder(conn, pilot):
    notes.append(f"**{pilot}** is a placeholder set of limits, not real ones. "
                 "Edit reference/minimums.csv and run load.py.")
if runways_are_approximate(conn, station):
    notes.append(f"{station} runway headings are approximate, so crosswind is approximate too. "
                 "Edit reference/runways.csv and run load.py.")
for note in notes:
    st.caption(note)

conn.close()
