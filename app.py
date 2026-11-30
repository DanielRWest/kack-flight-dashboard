"""The KACK flight conditions dashboard. Run it with:

    streamlit run app.py

It opens in your web browser. It runs only on your computer.

Settings for testing (normally not needed):
    KACK_DB=path/to/test.db   use a different database
    KACK_OFFLINE=1            never contact IEM or aviationweather.gov (the tests use this)
"""

import os
import sqlite3

import altair as alt
import streamlit as st

from dashboard import (
    CATEGORY_COLORS,
    CATEGORY_ORDER,
    RULE_LABELS,
    category_share_by_month,
    first_bar_labels,
    forecast_periods,
    issues_frame,
    label_text_color,
    latest_status,
    limits_are_placeholder,
    needs_flagging,
    pilot_names,
    report_date_range,
    runways_are_approximate,
    taf_status,
)
from flag import flag_reports
from load import DB_PATH
from summarize import DEFAULT_STATION, normalize_station
from taf import latest_taf, update_taf
from update import MIN_MINUTES_BETWEEN_CHECKS, update_station, utc_now

DB = os.environ.get("KACK_DB", DB_PATH)
CHART_HEIGHT_PX = 320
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
    check_now = st.button("Check for new weather now", disabled=OFFLINE,
                          help=f"Reports (IEM) and the forecast (aviationweather.gov) are normally "
                               f"checked automatically, at most every {MIN_MINUTES_BETWEEN_CHECKS} minutes.")

# Fetch new reports and the forecast (at most every 10 minutes, unless the button was pressed).
now = utc_now()
added = 0
if not OFFLINE:
    with st.spinner("Checking IEM for new reports..."):
        result = update_station(conn, station, now, force=check_now)
    added = result["added"]
    if result["status"] == "failed":
        st.info(f"Couldn't update from IEM ({result['error']}). Showing the data already saved.")
    with st.spinner("Checking aviationweather.gov for the forecast..."):
        taf_result = update_taf(conn, station, now, force=check_now)
    if taf_result["status"] == "failed":
        st.info(f"Couldn't download the forecast ({taf_result['error']}). Showing the forecast already saved.")

if added or needs_flagging(conn, station, pilot):
    with st.spinner("Running the rules..."):
        flag_reports(conn, station, pilot)

status = latest_status(conn, station, pilot, now)
if status is None:
    st.error(f"No {station} reports in the database yet. Run: python load.py {station}")
    st.stop()

latest_tab, forecast_tab, history_tab = st.tabs(["Latest report", "Forecast (TAF)", "History"])

# --- Tab 1: status card for the latest report ---
with latest_tab:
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

    if limits_are_placeholder(conn, pilot):
        st.caption(f"**{pilot}** is a placeholder set of limits, not real ones. "
                   "Edit reference/minimums.csv and run load.py.")
    if runways_are_approximate(conn, station):
        st.caption(f"{station} runway headings are approximate, so crosswind is approximate too. "
                   "Edit reference/runways.csv and run load.py.")


# --- Tab 2: the latest TAF forecast ---
with forecast_tab:
    taf = latest_taf(conn, station)
    if taf is None:
        st.info(f"No {station} forecast saved yet. Run: python taf.py {station}")
    else:
        forecast = taf_status(taf, now)
        if forecast["expired"]:
            st.error(f"This forecast expired at {forecast['valid_to']} UTC, so it doesn't cover now "
                     "or later. Check for a newer one.", icon="🕒")
        else:
            st.markdown(f"**Issued {forecast['issued']} UTC** ({forecast['age']} ago), "
                        f"valid until {forecast['valid_to']} UTC.")
            st.dataframe(forecast_periods(taf, now), hide_index=True, width="stretch",
                         column_config={"Might also be": st.column_config.TextColumn(width="large")})
            st.caption("Category is the worst of the main forecast and any TEMPO (temporary), "
                       "PROB (chance of), or BECMG (becoming) section. "
                       f"It's the flight category only: {pilot}'s wind, gust, and crosswind limits "
                       "aren't checked against the forecast yet.")
        st.code(taf["raw_taf"], language=None)


# Issue checkboxes: "All issues" ticks/unticks every box, and follows them.
RULE_KEYS = {rule: f"show_{rule}" for rule in RULE_LABELS}
for key in [*RULE_KEYS.values(), "show_all_issues"]:
    st.session_state.setdefault(key, True)


def tick_all_issues():
    for key in RULE_KEYS.values():
        st.session_state[key] = st.session_state["show_all_issues"]


def update_all_issues_box():
    st.session_state["show_all_issues"] = all(st.session_state[k] for k in RULE_KEYS.values())


# --- Tab 3: history (filters, chart, issues table) ---
with history_tab:
    first_day, last_day = report_date_range(conn, station)
    f1, f2 = st.columns(2)
    picked = f1.date_input("Dates (UTC)", value=(first_day, last_day),
                           min_value=first_day, max_value=last_day)
    # While choosing a range, only one date may be picked so far.
    start, end = ((picked[0], picked[-1]) if isinstance(picked, (list, tuple)) and picked
                  else (picked, picked))
    category_options = CATEGORY_ORDER + ["Unknown"]
    chosen_categories = f2.multiselect("Flight category (issues table)", category_options,
                                       default=category_options)

    # Chart (or table): share of each flight category per month. Follows the dates
    # only; hiding a category would make the percentages misleading.
    heading, switch = st.columns([4, 1], vertical_alignment="center")
    heading.markdown("**Flight category by month** (share of reports)")
    show_table = switch.toggle("Show as table")
    share = category_share_by_month(conn, station, start, end)

    if share.empty:
        st.caption("No reports in these dates.")
    elif show_table:
        table = share.pivot(index="month", columns="category", values="share").reindex(
            columns=[c for c in CATEGORY_ORDER if c in set(share["category"])])
        st.dataframe((table * 100).round(1).astype(str) + "%", width="stretch")
    else:
        theme = "dark" if st.context.theme.type == "dark" else "light"
        colors = CATEGORY_COLORS[theme]
        surface = "#0e1117" if theme == "dark" else "#ffffff"
        bars = alt.Chart(share).mark_bar(stroke=surface, strokeWidth=2).encode(
            x=alt.X("month:O", title=None, axis=alt.Axis(labelAngle=0)),
            y=alt.Y("share:Q", stack="zero", title=None,
                    axis=alt.Axis(format="%", grid=True, gridOpacity=0.3, tickCount=5),
                    scale=alt.Scale(domain=[0, 1])),
            color=alt.Color("category:N", title=None,
                            scale=alt.Scale(domain=CATEGORY_ORDER,
                                            range=[colors[c] for c in CATEGORY_ORDER]),
                            legend=alt.Legend(orient="top", direction="horizontal")),
            order=alt.Order("order:Q"),
            tooltip=[alt.Tooltip("month:O", title="Month"), alt.Tooltip("category:N", title="Category"),
                     alt.Tooltip("share:Q", title="Share", format=".0%"),
                     alt.Tooltip("reports:Q", title="Reports", format=",")],
        )
        # Name each category inside the oldest bar, only where its section is tall enough.
        labels = first_bar_labels(share, CHART_HEIGHT_PX)
        labels["text_color"] = labels["category"].map(lambda c: label_text_color(colors[c]))
        text = alt.Chart(labels).mark_text(fontSize=12, fontWeight="bold").encode(
            x="month:O", y="middle:Q", text="category:N",
            color=alt.Color("text_color:N", scale=None, legend=None))
        chart = alt.layer(bars, text).properties(height=CHART_HEIGHT_PX)
        st.altair_chart(chart, width="stretch", theme="streamlit")

    # Issues table, with issue checkboxes beside it.
    st.markdown("**Issues**")
    side, main = st.columns([1, 4])
    side.checkbox("All issues", key="show_all_issues", on_change=tick_all_issues)
    for rule, label in RULE_LABELS.items():
        side.checkbox(label, key=RULE_KEYS[rule], on_change=update_all_issues_box)
    chosen_rules = [rule for rule, key in RULE_KEYS.items() if st.session_state[key]]

    issues = issues_frame(conn, station, pilot, start, end, chosen_rules, chosen_categories)
    main.caption(f"{len(issues):,} issues in {issues['Time (UTC)'].nunique():,} reports, "
                 f"using {pilot}'s minimums")
    main.dataframe(issues, hide_index=True, width="stretch",
                   column_config={"Reason": st.column_config.TextColumn(width="large")})

conn.close()
