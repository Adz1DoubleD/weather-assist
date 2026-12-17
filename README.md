# Weather Assist

Work weather for wind turbine technicians, as plain data you can show in a bot, a website or a morning briefing:

- **WindQuest**: wind speed, gusts and direction by the hour (also at hub height), wave height, lightning, icing and fog risk, sunrise and sunset, and the high and low waters.
- **CEFAS WaveNet**: wave height and direction from a wave buoy, its forecast, and its wave chart.

Wind and waves come with a level, `green`, `yellow` or `red`, against the limits set on your WindQuest account (read each time WindQuest answers; until then wind 12 and 15 m/s, waves 1.1 and 1.5 m). The CEFAS buoy uses the same limits, and poor visibility turns red below the account's visibility limit (200 m until WindQuest answers). It has no formatting, Telegram or website code of its own: each app shows the data its own way.

## Install

```bash
pip install weather-assist
```

## Use

```python
import weather_assist

weather_assist.setup(timezone="Europe/London")  # reads the settings below too

weather = await weather_assist.get_weather()  # today
weather = await weather_assist.get_weather(tomorrow=True)  # from 06:00, 3-hourly
weather = await weather_assist.get_weather(chart=False)  # without the wave chart
```

`get_weather()` returns a `Weather`:

| Field | What it is |
|---|---|
| `tomorrow` | Whether it's tomorrow's |
| `sea` | A `Sea`, or `None` when no buoy is set up: `available` (False when CEFAS didn't answer), `now` (the latest buoy reading, today only), `forecast` (up to six `SeaReading`s) and `chart` (the wave chart as PNG bytes, or `None`) |
| `forecast` | A `Forecast`, or `None` when WindQuest isn't set up: `available`, `location`, `hours` (up to six `WindHour`s), `lightning`, `turbine_icing`, `ground_icing` and `fog` (runs of risk, each a `Lightning`), `tides` (today the next high and low water, tomorrow that day's), `hub_height` (m, from your WindQuest account, or `None`), `sunrise` and `sunset` (like `07:54`, or `None`) and `waves` (WindQuest's wave forecast as `SeaReading`s, for the same hours plus one more so it covers the CEFAS forecast hours) |

Each `SeaReading` has `time`, `height` (m), `heading` (like `SW`, or `None`) and `level`. Each `WindHour` has `time`, `speed` and `gust` (m/s), `direction` and `level`, and, when WindQuest gives them, `hub_speed` and `hub_gust` (m/s at the hub height). Each `Lightning` has `start`, `end` and `level` (`yellow`, `amber` or `red`); for `fog`, `yellow` is visibility under 1 km and `red` under 200 m. Each `Tide` has `time`, `kind` (`High` or `Low`), `height` (m above Chart Datum) and `station`, the tide station WindQuest gives tides for on your account (such as `Ramsgate`), which may not be where your wind locations are. In `get_weather()` each `Tide` also has `surge`: the forecast storm surge at the wind location around that time, in metres, or `None`. Times are in the `TIMEZONE`.

Also:

- `weather_assist.is_enabled()`: whether WindQuest or CEFAS is set up.
- `await weather_assist.get_windquest_service()`: whether WindQuest answers with your key, for health checks.
- `weather_assist.cefas_page_url()`: the buoy's WaveNet page, for a link.
- `await weather_assist.get_tides()`: every high and low water WindQuest forecasts, oldest first, as `Tide`s at full precision. Empty when WindQuest isn't set up or doesn't answer. For working out tide heights between them yourself, such as when a boat can reach a shallow spot.
- `await weather_assist.get_outlook(days=7, start=6, end=18)`: the week ahead from today as an `Outlook`: `days` (one `OutlookDay` per day with figures), `start`, `end`, `hub_height`, and `windquest` and `cefas` (`None` when not set up, `False` when they didn't answer). Each `OutlookDay` has `day`, the highest `wind`, `gust` and `level`, `hub_speed` and `hub_gust`, `waves` (WindQuest) and `cefas` (the buoy's forecast) as `SeaReading`s at their peak, and `risks`, mapping `lightning`, `turbine_icing`, `ground_icing` and `fog` to the highest level touching those hours. Each covers `start` to `end` o'clock, and today only from now on.
- `weather_assist.outlook_html(outlook)`: the week ahead as HTML cards: an alert card per risk with the days it touches, then a table with a row a day. Uses the same `STYLE`.
- `weather_assist.weather_html(weather, tomorrow=False, cefas_url=None)`: the whole work weather (lightning, icing and poor visibility alerts, sea state with CEFAS's and WindQuest's wave forecasts side by side and the chart, wind with daylight and hub-height wind (and WindQuest's waves when there's no buoy), tides and a colour key) as HTML cards for a web page, so every site shows it the same way. Add `weather_assist.STYLE` to the page's CSS. The page supplies its own `.card`, `.note`, `.muted`, tables and buttons, and these colours as CSS variables: `--good`, `--warn`, `--danger`, `--muted` and `--line`. `cefas_url` adds a View on Cefas button beside the buoy reading.
- `await weather_assist.get_water_levels()`: every WindQuest location as a `WaterPoint` (`name`, `latitude`, `longitude`) with its hourly `levels`: each a `WaterLevel` with `time`, `level` (tide plus surge, in metres above mean sea level, not Chart Datum) and `surge`. Better than the tide station for a spot out at sea, because it's forecast there and includes the surge. Empty when WindQuest isn't set up or doesn't answer.

## Settings

Set these as environment variables (with an optional prefix, `setup(env_prefix="MYAPP_")`) or pass them to `setup()`:

| Variable | What it is |
|---|---|
| `WINDQUEST_API_KEY`, `WINDQUEST_API_TOKEN` | Your WindQuest API key and token |
| `WINDQUEST_LOCATION` | Optional: which forecast location to use, by name; otherwise the main one |
| `CEFAS_BUOY` | Optional: the CEFAS WaveNet buoy ID |
| `TIMEZONE` | Optional: times are shown in this zone (default `Europe/London`) |

Either WindQuest or CEFAS on its own is fine; you get whichever is set up, and the other is `None`.

## Development

See [CONTRIBUTING.md](CONTRIBUTING.md).
