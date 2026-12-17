"""The KACK flight conditions dashboard. Run it with:

    streamlit run app.py

It opens in your web browser. It runs only on your computer.

Settings for testing (normally not needed):
    KACK_DB=path/to/test.db   use a different database
    KACK_OFFLINE=1            never contact IEM or aviationweather.gov (the tests use this)
    KACK_REFERENCE=folder     use a different reference/ folder (the tests use a copy,
                              so they never change the real minimums.csv)
"""

import os
import sqlite3
from datetime import datetime

import altair as alt
import pandas as pd
import streamlit as st

from dashboard import (
    CATEGORY_COLORS,
    CATEGORY_ORDER,
    RULE_LABELS,
    airport_choices,
    airport_zone,
    category_badge_html,
    category_cell_style,
    clock,
    category_share_by_month,
    checks_turned_off,
    describe_ceiling,
    describe_temperature,
    describe_visibility,
    describe_weather_codes,
    describe_wind,
    first_bar_labels,
    forecast_periods,
    format_time,
    issues_frame,
    label_text_color,
    latest_status,
    limits_are_placeholder,
    needs_flagging,
    pilot_names,
    report_date_range,
    runways_are_approximate,
    short_time,
    space_weather,
    taf_status,
)
from flag import flag_reports, load_limits
from kp import saved_kp, update_kp
from load import DB_PATH, REFERENCE_DIR, load_reference, save_minimums
from summarize import DEFAULT_STATION
from taf import latest_taf, update_taf
from update import MIN_MINUTES_BETWEEN_CHECKS, update_station, utc_now

DB = os.environ.get("KACK_DB", DB_PATH)
REFERENCE = os.environ.get("KACK_REFERENCE", REFERENCE_DIR)
CHART_HEIGHT_PX = 320
# Coloring a table's cells is slow for big tables (about 1 second for 23,000
# rows, on every click), so bigger tables are shown without colors.
COLOR_ROW_LIMIT = 2000
LOCAL_TIME_COLUMN = st.column_config.DatetimeColumn(format="ddd MMM D, h:mm A")
OFFLINE = os.environ.get("KACK_OFFLINE") == "1"

# How each verdict is shown: background color (as red, green, blue numbers), icon, and a
# plain-English line. The colors are see-through, so they work in light and dark mode.
VERDICTS = {
    "GO": ("33, 195, 84", "✅", "within {pilot}'s minimums"),
    "CAUTION": ("255, 189, 69", "⚠️", "no limits exceeded, but read the reasons below"),
    "NO-GO": ("255, 43, 43", "⛔", "outside {pilot}'s minimums"),
    "UNKNOWN": ("255, 43, 43", "🕒", "the latest report is {age} old, so conditions may have changed"),
}

# The airport code in the heading turns this color when hovered, to show it's a button.
HOVER_RED = {"light": "#c62828", "dark": "#ff6b6b"}

st.set_page_config(page_title="Flight Conditions", page_icon="✈️", layout="wide")

# Light or dark, so colors match the page.
theme = "dark" if st.context.theme.type == "dark" else "light"

# Styles for the heading's airport button and the status bar. Streamlit gives a
# container with key="x" the CSS class "st-key-x", which is how they're found.
st.html(f"""<style>
.st-key-airport_picker button {{ padding: 0 0.25rem; min-height: 0; gap: 0.4rem; }}
.st-key-airport_picker button p, .st-key-airport_picker button span {{
    font-size: 2.75rem; font-weight: 700; line-height: 1.2; }}
.st-key-airport_picker button:hover, .st-key-airport_picker button:hover * {{
    color: {HOVER_RED[theme]}; }}
.st-key-status_card {{ border-radius: 0.5rem; padding: 1rem 1.25rem; }}
.st-key-status_card h3 {{ padding: 0; }}
/* The last tab (Settings) sits at the far right of the tab bar. */
.stTabs [data-baseweb="tab-list"] button[role="tab"]:last-of-type {{ margin-left: auto; }}
</style>""")

conn = sqlite3.connect(DB)

airports = dict(airport_choices(conn))
if not airports:
    st.error("No airports found. Add one to reference/airports.csv and run: python load.py ACK")
    st.stop()
codes = list(airports)
if st.session_state.get("station") not in codes:
    st.session_state["station"] = DEFAULT_STATION if DEFAULT_STATION in codes else codes[0]

# Header: the airport code as pilots know it (ACK, not KACK) is a button; click
# it to pick another airport from a list that drops down below it.
with st.container(horizontal=True, vertical_alignment="center", gap="small"):
    with st.popover(st.session_state["station"], type="tertiary", key="airport_picker",
                    help="Choose the airport"):
        st.radio("Airport", codes, key="station", label_visibility="collapsed",
                 format_func=lambda code: f"{code} · {airports[code]}")
    st.title("Flight Conditions", anchor=False)
station = st.session_state["station"]
st.caption(airports[station])
zone = airport_zone(conn, station)  # local time zone, or None for UTC only

# Whose minimums to use. It's chosen in the Settings tab (drawn last), so the
# choice is read from Streamlit's memory here, before it's needed.
names = pilot_names(conn)
if not names:
    st.error(f"No minimums found. Add a row to reference/minimums.csv and run: python load.py {station}")
    st.stop()
if st.session_state.get("pilot") not in names:
    st.session_state["pilot"] = names[0]
pilot = st.session_state["pilot"]

# The Refresh button (in the status bar, drawn further down) sets this flag;
# Streamlit runs its on_click before the page re-runs, so it's ready here.
check_now = st.session_state.pop("refresh_requested", False)


def request_refresh():
    st.session_state["refresh_requested"] = True

st.warning("**Planning aid only, not an official weather briefing.** "
           "Always get an official briefing before you fly.", icon="⚠️")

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
    with st.spinner("Checking NOAA for space weather..."):
        kp_result = update_kp(conn, now, force=check_now)
    if kp_result["status"] == "failed":
        st.info(f"Couldn't download the K-index ({kp_result['error']}). Showing the K-index already saved.")

if added or needs_flagging(conn, station, pilot):
    with st.spinner("Running the rules..."):
        flag_reports(conn, station, pilot)

status = latest_status(conn, station, pilot, now)
if status is None:
    st.error(f"No {station} reports in the database yet. Run: python load.py {station}")
    st.stop()

latest_tab, history_tab, settings_tab = st.tabs(["Latest report", "History", "Settings"])


def color_categories(table):
    """The table with its Category column tinted by flight category.

    A styled table shows its own text, so a "Local time" column is formatted
    here too (sorting still uses the real times).
    """
    frame = pd.DataFrame(table)
    if frame.empty or len(frame) > COLOR_ROW_LIMIT:
        return frame
    styled = frame.style.map(lambda c: category_cell_style(c, theme), subset=["Category"])
    if "Local time" in frame:
        styled = styled.format({"Local time": lambda t: f"{t:%a %b} {t.day}, {clock(t)}"})
    return styled


# --- Tab 1: status card for the latest report ---
with latest_tab:
    # Status bar: the verdict on the left, Refresh on the right.
    rgb, icon, line = VERDICTS[status["verdict"]]
    st.html(f"<style>.st-key-status_card {{ background-color: rgba({rgb}, 0.15); }}</style>")
    with st.container(key="status_card", horizontal=True, vertical_alignment="center"):
        st.markdown(f"### {icon} {status['verdict']}\n{line.format(pilot=pilot, age=status['age'])}",
                    width="stretch")
        st.button("Refresh", key="refresh", icon=":material/refresh:", type="tertiary",
                  on_click=request_refresh, disabled=OFFLINE,
                  help=f"Check for new reports (IEM) and the forecast (aviationweather.gov) now. "
                       f"Normally checked automatically, at most every {MIN_MINUTES_BETWEEN_CHECKS} minutes.")

    col1, col2, col3, col4 = st.columns(4)
    col1.markdown(f'<div style="font-size: 0.875rem; margin-bottom: 0.25rem;">Flight category</div>'
                  f'{category_badge_html(status["category"], theme)}', unsafe_allow_html=True)
    report_time = datetime.fromisoformat(status["valid"])
    light = {"day": " · daylight", "night": " · night"}.get(status["light"], "")
    col2.metric("Report time", short_time(report_time, zone), f"{status['age']} ago{light}",
                delta_color="off", delta_arrow="off",
                help=f"{format_time(report_time, zone)}. Night is from the end of evening civil "
                     "twilight to the start of morning civil twilight (FAA definition); it "
                     "decides whether the day or night visibility limit applies.")
    if status["best_runway"]:
        col3.metric("Best runway", status["best_runway"])
        col4.metric("Crosswind", f"{status['crosswind_kt']:.0f} kt")
    else:
        col3.metric("Best runway", "Any (calm or variable)")
        col4.metric("Crosswind", "—")

    # At a glance: the report's numbers, so the raw METAR doesn't need decoding.
    col1, col2, col3, col4 = st.columns(4)
    col1.metric("Wind (true)", describe_wind(status["wind_dir"], status["wind_kt"], status["gust_kt"]))
    col2.metric("Visibility", describe_visibility(status["visibility_sm"]))
    col3.metric("Ceiling", describe_ceiling(status["ceiling_ft"]),
                help="Lowest broken or overcast cloud layer. None means no ceiling.")
    col4.metric("Temp / dew point", describe_temperature(status["temp_f"], status["dewpoint_f"]),
                help="When these are close, fog is more likely.")
    weather = describe_weather_codes(status["weather_codes"])
    if weather:
        st.markdown(f"**Weather:** {weather}")

    if status["issues"]:
        st.markdown("**Why:**\n" + "\n".join(f"- {reason}" for _, reason in status["issues"]))
    else:
        st.markdown("**No issues found** for this report.")
    st.code(status["metar"] or "(raw report not available)", language=None)

    if limits_are_placeholder(conn, pilot):
        st.caption(f"**{pilot}** is a placeholder set of limits, not real ones. "
                   "Change them in the Settings tab.")
    if runways_are_approximate(conn, station):
        st.caption(f"{station} runway headings are approximate, so crosswind is approximate too. "
                   "Edit reference/runways.csv and run load.py.")

    # Space weather (NOAA K-index): information only, never part of the verdict.
    space = space_weather(saved_kp(conn), now)
    if space["level"] == "storm":
        st.warning(f"{space['message']} (Information only: doesn't change the verdict.)", icon="🛰️")
    else:
        st.caption(f"{space['message']} (Information only: doesn't change the verdict.)")


# --- Tab 1, continued: the latest TAF forecast, below the report ---
with latest_tab:
    st.divider()
    st.subheader("Forecast (TAF)")
    taf = latest_taf(conn, station)
    if taf is None:
        st.info(f"No {station} forecast saved yet. Run: python taf.py {station}")
    else:
        forecast = taf_status(taf, now)
        if forecast["expired"]:
            expired_at = format_time(datetime.fromisoformat(forecast["valid_to"]), zone)
            st.error(f"This forecast expired {expired_at}, so it doesn't cover now "
                     "or later. Check for a newer one.", icon="🕒")
        else:
            issued = format_time(datetime.fromisoformat(forecast["issued"]), zone)
            until = format_time(datetime.fromisoformat(forecast["valid_to"]), zone)
            st.markdown(f"**Issued {issued}** ({forecast['age']} ago), valid until {until}.")
            st.dataframe(color_categories(forecast_periods(taf, now, zone)), hide_index=True, width="stretch",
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


# --- Tab 2: history (filters, chart, issues table) ---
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

    issues = issues_frame(conn, station, pilot, start, end, chosen_rules, chosen_categories, zone)
    main.caption(f"{len(issues):,} issues in {issues['Time (UTC)'].nunique():,} reports, "
                 f"using {pilot}'s minimums")
    main.dataframe(color_categories(issues), hide_index=True, width="stretch",
                   column_config={"Reason": st.column_config.TextColumn(width="large"),
                                  "Local time": LOCAL_TIME_COLUMN})
    if len(issues) > COLOR_ROW_LIMIT:
        main.caption(f"Category colors are shown for up to {COLOR_ROW_LIMIT:,} issues; "
                     "narrow the dates to see them.")


# --- Tab 3: settings (the pilot's preferences) ---
with settings_tab:
    st.selectbox("Whose minimums", names, key="pilot",
                 help="The pilot limits used for the verdict and the issues.")
    _, limits = load_limits(conn, pilot)
    saved_message = st.session_state.pop("limits_saved", None)
    if saved_message:
        st.success(saved_message, icon="✅")

    # The limits form. Nothing changes until Save is clicked. Keys include the
    # pilot's name, so switching pilots shows that pilot's numbers.
    with st.form(f"limits_{pilot}"):
        st.markdown(f"**{pilot}'s limits**")
        c1, c2, c3 = st.columns(3)
        new = {
            "ceiling_ft": c1.number_input("Lowest ceiling (ft)", value=limits["ceiling_ft"],
                                          min_value=0.0, step=100.0, format="%g", placeholder="Not checked"),
            "vis_day_sm": c2.number_input("Lowest visibility, day (mi)", value=limits["vis_day_sm"],
                                          min_value=0.0, step=0.5, format="%g", placeholder="Not checked"),
            "vis_night_sm": c3.number_input("Lowest visibility, night (mi)", value=limits["vis_night_sm"],
                                            min_value=0.0, step=0.5, format="%g", placeholder="Not checked",
                                            help="Used at night: from the end of evening civil twilight "
                                                 "to the start of morning civil twilight (FAA definition). "
                                                 "Blank means the day limit is used at night too."),
            "max_wind_kt": c1.number_input("Highest wind (kt)", value=limits["max_wind_kt"],
                                           min_value=0.0, step=1.0, format="%g", placeholder="Not checked"),
            "max_gust_kt": c2.number_input("Highest gust (kt)", value=limits["max_gust_kt"],
                                           min_value=0.0, step=1.0, format="%g", placeholder="Not checked"),
            "max_crosswind_kt": c3.number_input("Highest crosswind (kt)", value=limits["max_crosswind_kt"],
                                                min_value=0.0, step=1.0, format="%g", placeholder="Not checked"),
        }
        new["notes"] = st.text_input("Notes", value=limits["notes"] or "",
                                     help="Where these limits came from, e.g. your CFI's solo endorsement.")
        save = st.form_submit_button("Save", type="primary")

    if save:
        try:
            save_minimums(pilot, new, REFERENCE)
            load_reference(conn, REFERENCE)
            with st.spinner("Re-running the rules with the new limits..."):
                flag_reports(conn, station, pilot)
        except (ValueError, OSError) as problem:
            st.error(f"Not saved: {problem}")
        else:
            st.session_state["limits_saved"] = f"Saved {pilot}'s limits to reference/minimums.csv."
            st.rerun()

    off = checks_turned_off(limits)
    if off:
        st.warning(f"Not checked, because they're blank: {', '.join(off)}. "
                   "Fill in a box and save to turn that check on.")
    st.caption("Saved to reference/minimums.csv (the master copy), so the change is kept "
               "and shows up in Git. To turn a check off on purpose, leave that limit blank "
               f"in the file and run: python load.py {station}")

conn.close()
