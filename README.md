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
