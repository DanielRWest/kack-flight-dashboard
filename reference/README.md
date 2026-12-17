# Reference data

Small, hand-edited tables that describe airports, runways, and pilot limits.
Unlike `data/`, this folder **is** saved in git.

These files are the master copy. Each time you run `python load.py ACK`,
the `airports`, `runways`, and `minimums` database tables are replaced with
what's in these files. To change something, edit the file here and re-run
`load.py`.

Open them in any text editor or a spreadsheet app. Keep the first line (the
column names) as it is.

## airports.csv
One row per airport.

| Column | Meaning |
| --- | --- |
| `station` | IEM station ID, uppercase, no "K" (`ACK`) |
| `name` | Airport name |
| `mag_var_deg` | Magnetic variation in degrees. **West is negative** (ACK is -14). True heading = magnetic heading + `mag_var_deg`. |
| `timezone` | Local time zone name, e.g. `America/New_York` (daylight saving is handled automatically). The dashboard shows times in this zone next to UTC. Blank means UTC only. |
| `lat` / `lon` | Latitude and longitude in degrees, used to tell day from night. **West is negative** (ACK is 41.2541, -70.0589). Blank means day/night can't be told, so the stricter visibility limit is used. |
| `notes` | Anything worth remembering |

## runways.csv
One row per runway **end** (each direction you can land), so runway 6/24 is
two rows: `06` and `24`.

| Column | Meaning |
| --- | --- |
| `station` | Which airport (must match `airports.csv`) |
| `runway` | Runway end as painted, e.g. `06` |
| `heading_mag` | Magnetic heading in degrees |
| `approximate` | `yes` if the heading was estimated from the runway number (06 = 60 degrees), `no` if it came from the FAA airport diagram |

ACK's headings are the FAA's published magnetic headings (06 = 059,
24 = 239, 15 = 149, 33 = 329; FAA data effective 26 Nov 2026). Check them
again if the FAA publishes new numbers (magnetic headings drift slowly).

## minimums.csv
One row per set of pilot limits. A flight is outside the limits if the
weather is worse than any of these.

| Column | Meaning |
| --- | --- |
| `name` | Whose limits, e.g. `example_student` |
| `ceiling_ft` | Lowest ceiling allowed, in feet |
| `vis_day_sm` / `vis_night_sm` | Lowest visibility allowed, in statute miles, by day and at night |
| `max_wind_kt` | Highest steady wind allowed, in knots |
| `max_gust_kt` | Highest gust allowed, in knots |
| `max_crosswind_kt` | Highest crosswind allowed, in knots |
| `notes` | Where the limits came from |

You can also change a pilot's limits in the dashboard's **Settings** tab,
which saves them to this file. A blank limit means that check is skipped;
the dashboard warns about it, and only this file can make a limit blank.

The `example_student` row is a **placeholder**, not real limits. Replace it
with the limits from your CFI's solo endorsement.
