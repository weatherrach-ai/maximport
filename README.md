# Max import

Finished FOX61 Weather Impact graphics for TruVu Max. Each address below always shows the newest picture.

| Graphic | Address |
|---|---|
| Outages by county | https://raw.githubusercontent.com/weatherrach-ai/maximport/live/outages-county.jpg |
| Outages by town | https://raw.githubusercontent.com/weatherrach-ai/maximport/live/outages-town.jpg |
| Christmas outlook, stand left | https://raw.githubusercontent.com/weatherrach-ai/maximport/main/christmas/stand-left.jpg |
| Christmas outlook, stand right | https://raw.githubusercontent.com/weatherrach-ai/maximport/main/christmas/stand-right.jpg |
| Christmas outlook, full screen | https://raw.githubusercontent.com/weatherrach-ai/maximport/main/christmas/full-screen.jpg |
| Christmas outlook, feed (1080 x 1350) | https://raw.githubusercontent.com/weatherrach-ai/maximport/main/christmas/feed.jpg |
| Rain so far | https://raw.githubusercontent.com/weatherrach-ai/maximport/main/storm/rain-so-far.jpg |
| Peak gusts so far | https://raw.githubusercontent.com/weatherrach-ai/maximport/main/storm/peak-gusts-so-far.jpg |
| Snow so far | https://raw.githubusercontent.com/weatherrach-ai/maximport/main/storm/snow-so-far.jpg |

The Christmas outlook was updated Dec 21, 2026 and does not update by itself. Data: ECMWF, NOAA, Environment Canada, modified.

## How the outage graphics update
- **Eversource** loads by itself. The job is set for every 10 minutes, but GitHub can run it late.
- **United Illuminating** is typed in, because its site does not allow automatic reading:
  1. Open [UI's outage list](https://www.uinet.com/outages/reportviewoutage/viewoutagelist).
  2. Edit [`outages/ui_numbers.txt`](https://github.com/weatherrach-ai/maximport/edit/main/outages/ui_numbers.txt): change the TIME line and the number for each town.
  3. Press **Commit changes**. The graphics rebuild in about a minute.
- UI numbers more than 1 hour old are ignored. The graphics then say **EVERSOURCE ONLY** and the UI area turns gray on the town map.
- If Eversource's data stops updating, the last picture stays up. Always check the AS OF time.
- When more than **50,000** customers are out, the same addresses switch to the red **Weather Impact Alert** look. They switch back at 50,000 or fewer. The number is `ALERT_OVER` in `outages/make_graphics.py`.
- Towns with their own electric company (Norwich, Wallingford and others) are not covered.

To update right now: **Actions > Update outage graphics > Run workflow**. To stop it: **Actions > Update outage graphics > ... > Disable workflow**.

## Storm totals: rain so far and peak gusts so far
Measured numbers only, no forecasts. Also shown at https://weatherrach-ai.github.io/Model-blender-public-/storm-totals.html with the source and time of every number.
- The job rebuilds both maps about every 15 minutes. GitHub can start it late, so always check the AS OF time.
- The rain map shows tenths of an inch; `status.json` keeps hundredths. Ellington and Hebron gusts come from NWS Boston reports.
- Nine airports update by themselves. So do five river-network and USGS rain gauges on the rain map: Falls Village, Thomaston, Thompson, Norwich and Greenwich. These run 30 to 90 minutes behind the airports, and one is left off if it stops, jumps or does not fit radar. Norfolk and Litchfield show only when Falls Village and Thomaston are missing. Norfolk, Newtown and Litchfield come from weather observers and change only when a new report is sent. When radar and nearby gauges show a report has fallen well behind, that town is left off until a newer one arrives.
- The gust map also uses measured gusts from NWS storm reports anywhere in Connecticut, and the local stations listed under `gust_local` in `storm/storm.json` (home, school and small-airport stations from the NWS feed). Estimated gusts are not used. A town is added only when its label has room: airports first, then storm reports, then local stations from the highest gust down. A local reading is left off if it is more than 12 mph above everything within 25 miles, under 75% of the typical airport gust (likely sheltered), or if the station has been quiet for 3 hours. `status.json` lists what was left off and why.
- If most airports stop reporting or the radar data is old, the last pictures stay up.
- **For a new storm:** edit the name, start and end in `storm/storm.json`. After the end time the pictures stop changing. Titles, background and letters are pictures in `storm/assets/`, drawn from the style guide.

To update right now: **Actions > Update storm totals > Run workflow**.

## Snow so far (automatic updates are OFF for now)
https://raw.githubusercontent.com/weatherrach-ai/maximport/main/storm/snow-so-far.jpg

Measured reports only, no forecasts. Between storms the picture does not change.
- **The timer is off.** To have it update about every 15 minutes during a storm, remove the # from the two schedule lines in `.github/workflows/snow.yml`.
- **For a new storm:** edit the name, start and end in [`storm/snow.json`](https://github.com/weatherrach-ai/maximport/edit/main/storm/snow.json). Times are Eastern. Set the start just before the first flakes, so snow from an earlier storm is not counted.
- Reports come from NWS Boston, New York and Albany (spotters, CoCoRaHS, co-op, airports) and NWS storm reports. Snow has no automatic gauges, so the map changes only when people send new measurements. Expect few numbers early on and most of them in the morning.
- A town gets a number only from a report within 4 miles of its center. Reports named for the town itself and official NWS readings come first, then a neighbor's (West Hartford for Hartford). When labels would touch, the first town in the `TOWNS` list in `storm/make_snow.py` wins.
- It says WAITING FOR REPORTS until 3 towns have one.
- `"labels": "highest"` in `storm/snow.json` names the town each report is really in and places the biggest totals first. Remove it for the usual list of big towns.
- To use your own number for a town, put it in `"set"` in `storm/snow.json`, like `{"Seymour": 2.0}`. It can only lower a report. Clear it for a new storm.
- Totals covering more than 24 hours are left off when they could include snow from before the start time.
- Reports far above their neighbors, or well behind newer ones nearby, are left off. `storm/snow-status.json` lists every number with its source and time, and what was left off.
- AS OF is the time of the newest report. Others can be older.
- Colors are the same as the snowfall map in Rachel's Connecticut Model Center (picked Dec 25, 2026), so a color means the same amount on both.

To update right now: **Actions > Update snow totals > Run workflow**.

## River level graphs (update every hour)
| River | Address |
|---|---|
| Connecticut River at Hartford | https://raw.githubusercontent.com/weatherrach-ai/maximport/rivers/connecticut-hartford.jpg |
| Connecticut River at Thompsonville | https://raw.githubusercontent.com/weatherrach-ai/maximport/rivers/connecticut-thompsonville.jpg |
| Connecticut River at Middle Haddam | https://raw.githubusercontent.com/weatherrach-ai/maximport/rivers/connecticut-middle-haddam.jpg |
| Farmington River at Simsbury | https://raw.githubusercontent.com/weatherrach-ai/maximport/rivers/farmington-simsbury.jpg |
| Farmington River at Tariffville | https://raw.githubusercontent.com/weatherrach-ai/maximport/rivers/farmington-tariffville.jpg |
| Farmington River at Unionville | https://raw.githubusercontent.com/weatherrach-ai/maximport/rivers/farmington-unionville.jpg |
| Housatonic River at Falls Village | https://raw.githubusercontent.com/weatherrach-ai/maximport/rivers/housatonic-falls-village.jpg |
| Housatonic River at Gaylordsville | https://raw.githubusercontent.com/weatherrach-ai/maximport/rivers/housatonic-gaylordsville.jpg |
| Housatonic River at Stevenson | https://raw.githubusercontent.com/weatherrach-ai/maximport/rivers/housatonic-stevenson.jpg |
| Naugatuck River at Beacon Falls | https://raw.githubusercontent.com/weatherrach-ai/maximport/rivers/naugatuck-beacon-falls.jpg |
| Quinebaug River at Jewett City | https://raw.githubusercontent.com/weatherrach-ai/maximport/rivers/quinebaug-jewett-city.jpg |
| Quinebaug River at Putnam | https://raw.githubusercontent.com/weatherrach-ai/maximport/rivers/quinebaug-putnam.jpg |
| Shetucket River at Willimantic | https://raw.githubusercontent.com/weatherrach-ai/maximport/rivers/shetucket-willimantic.jpg |
| Yantic River in Norwich | https://raw.githubusercontent.com/weatherrach-ai/maximport/rivers/yantic-yantic.jpg |
| Coastal: Bridgeport | https://raw.githubusercontent.com/weatherrach-ai/maximport/rivers/coastal-bridgeport.jpg |
| Coastal: New London | https://raw.githubusercontent.com/weatherrach-ai/maximport/rivers/coastal-groton-new-london.jpg |

- Levels, forecasts and flood stages load by themselves from NOAA. White line: what has been measured. Light blue line: the National Weather Service forecast.
- The job is set for 23 minutes past each hour, but GitHub can run it late or skip an hour. Always check the time in the NOW box.
- NWS forecasts stop after 2 to 3 days. When a river is still climbing at that point, the graph says **STILL RISING**, and the real crest may be higher.
- When minor or worse flooding is forecast or happening, that graph shows the **Weather Impact Alert** logo. The background is always blue.
- The bands, the forecast number box and the headline box use NOAA's flood map colors: orange for minor, red for moderate, purple for major. With no flooding, the number box is light blue and the headline is navy.
- Every flood stage band is the same height, so the climb is not drawn to scale. The numbers are exact.
- **Room to stand:** all 16 graphs leave the right side open for the presenter (full screen was tested Dec 26, 2026). To fill the screen instead, change `FULL_SCREEN = False` to `True` near the top of `rivers/make_rivers.py`.
- A single reading that jumps more than 2 feet and comes right back is treated as a gauge error and left off.
- The first design (white chart, red alert background) is saved on the `river-graphs-original-look` branch.
- If a gauge goes down, its last picture stays up and the others keep updating.
- The coastal graphs show NOAA tide levels in feet above MLLW (average low tide). New London uses the New London Harbor gauge.
- To add a river, add a line to `rivers/rivers.json` with its gauge code from [water.noaa.gov](https://water.noaa.gov).

To update right now: **Actions > Update river graphs > Run workflow**. To stop it: **Actions > Update river graphs > ... > Disable workflow**.

## Smaller rivers board (set to update every 15 minutes)
https://raw.githubusercontent.com/weatherrach-ai/maximport/streams/smaller-rivers.jpg

- Nine smaller rivers with a live USGS gauge and an official flood stage. These are levels right now, not forecasts.
- The river closest to flooding is at the top. The trend compares the level with three hours earlier: rising is 0.2 ft or more, rising fast is 1 ft or more.
- GitHub can run late, so always check the AS OF time. A gauge with no reading in the last 3 hours is left off.
- The rivers, towns and flood stages are in `rivers/streams.json`. If the Weather Service changes a flood stage, change it there.

To update right now: **Actions > Update smaller rivers board > Run workflow**.

## River Flood Hub (set to update every 15 minutes)
Page, once GitHub Pages is on: https://weatherrach-ai.github.io/maximport/

- To turn the page on, one time: **Settings > Pages > Deploy from a branch > `flood-hub`, `/ (root)` > Save**.
- Covers Connecticut river gauges with official flood stages and forecasts, other USGS gauges, NWS flood alerts, and CREST unit streamflow from NOAA MRMS.
- The Smaller Rivers board is on the page too, under the river list. It always shows the newest picture.
- The River flooding graphic (vertical and TV) is drawn on the page from the same data as the river list, so it never needs its own update. Press and hold it to save it. A river that is flooding and forecast to get worse is in both lists.
- River levels load fresh from USGS each time the page is opened. Everything else is as new as the last check. GitHub can run late, so look at the time at the top.
- New alerts are posted under **Issues**, and GitHub emails them to the owner. An alert goes out when a river reaches a flood category or is forecast to, when NWS issues a flood alert for Connecticut, when CREST reaches 2.0 in a town, or when a river with no flood stage reaches its typical yearly high.
- "High water" is a comparison with each river's own yearly highs since 1986. It is not an NWS flood category.
- The CREST levels are in the `CREST` line at the top of `hub/collect.py`.

To update right now: **Actions > Update flood hub > Run workflow**. To stop it and its emails: **Actions > Update flood hub > ... > Disable workflow**.

## Rivers flooding now, full screen list (set to update every 15 minutes)
https://raw.githubusercontent.com/weatherrach-ai/maximport/streams/rivers-flooding-now.jpg

For a website article (Iframe embed): https://weatherrach-ai.github.io/maximport/rivers-now.html. It is the same list as large text that fits phones and computers, read from `rivers-flooding-now.json` on the `streams` branch. It checks for new data every 5 minutes. The TEGNA editor takes pixels, not percent: use width 360 and height 740.

- Lists every river spot above flood stage right now, worst first, out of 25 gauges with an official flood stage. Rivers join and drop off by themselves.
- Arrows compare the level with three hours earlier and take the flood level color. STEADY means it moved less than 0.1 ft.
- A filled box with an up arrow, like MODERATE MONDAY, means NOAA forecasts the river to reach that higher flood level, starting that day. It goes away if the forecast drops.
- MINOR SOON in an outlined box means it is not flooding yet but is forecast to start within 12 hours. These are not in the count under the title.
- The time under the title is the oldest reading on the list. A gauge with no reading in the last 3 hours is left off.
- With nothing flooding, it says NO RIVERS ABOVE FLOOD STAGE. With more than 14, it shows the worst 14.
- It updates with the smaller rivers board: **Actions > Update smaller rivers board > Run workflow**.
- Spots and flood stages are in `rivers/flood_spots.json`.

## Storm graphics for website articles (any mix, one iframe)
https://weatherrach-ai.github.io/maximport/live.html?show=auto

- One box holds any number of graphics, with arrows to move between them. Suggested iframe size: width 360, height 400 (560 with outages). The TEGNA editor takes pixels, not percent.
- `?show=auto` picks by itself: the rivers flooding list, a graph for each river or coast spot that is flooding or forecast to flood (worst first), and the rain, gust and snow maps while a storm is being tracked. With nothing going on it says no rivers are above flood stage.
- To choose them yourself, list the names in order: `?show=outages,rain,connecticut-hartford`. `auto` can be mixed in: `?show=auto,outages`.
- Names: `rivers`, `outages`, `outages-town`, `rain`, `gusts`, `snow`, `smaller-rivers`, and any river graph's file name without `.jpg`.
- Outages are never added by `auto`, because United Illuminating numbers are typed in by hand.
- It shows the same pictures that feed Max, cropped to read on a phone, and looks for new ones every 5 minutes. To add a graphic, add a line to `G` in `hub/site/live.html`.

## Storm damage map (`damage/`)
Connecticut wind, tornado, lightning and hail damage from NWS Local Storm Reports, checked every 5 minutes. Picture: `damage/damage-reports.jpg`. Every report with its original wording: `damage/status.json`.
- The dates are in `damage/damage.json`. After `end` the picture stops changing. The date in the title is part of `damage/assets/base.png`.
- Any county with two or more reports also gets a light close-up map, such as `damage/zoom-fairfield.jpg` and `damage/zoom-new-london.jpg`.
- NWS places a report by distance from a town ("4 NE Greenwich"). If the spot is clearly inside another town, the maps name that town. `status.json` keeps the NWS wording in `place`.
- Reports from police or towns, such as flooding, go in `add` in `damage/damage.json` with who said it in `label`. They stay up until removed. NWS flooding reports are not added automatically.
- To take a report off the map, put its town or a few of its words in `hide`.
