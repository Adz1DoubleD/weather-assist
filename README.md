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
weather = await weather_assist.get_weather(day=1)  # tomorrow, from 06:00, 3-hourly
weather = await weather_assist.get_weather(day=3)  # three days from today, the same way
weather = await weather_assist.get_weather(chart=False)  # without the wave chart
```

`day` goes up to `weather_assist.DAYS - 1` (6), the week WindQuest forecasts. CEFAS's wave forecast runs about five days, so later days have WindQuest's waves only.

`get_weather()` returns a `Weather`:

| Field | What it is |
|---|---|
| `day` | How many days from today it's for |
| `sea` | A `Sea`, or `None` when no buoy is set up: `available` (False when CEFAS didn't answer), `now` (the latest buoy reading, today only), `forecast` (up to six `SeaReading`s) and `chart` (the wave chart as PNG bytes, today only, or `None`) |
| `forecast` | A `Forecast`, or `None` when WindQuest isn't set up: `available`, `location`, `hours` (up to six `WindHour`s), `lightning`, `turbine_icing`, `ground_icing` and `fog` (runs of risk, each a `Lightning`), `tides` (today the next high and low water, a later day that day's), `hub_height` (m, from your WindQuest account, or `None`), `sunrise` and `sunset` (like `07:54`, or `None`) and `waves` (WindQuest's wave forecast as `SeaReading`s, for the same hours plus one more so it covers the CEFAS forecast hours) |

Each `SeaReading` has `time`, `height` (m), `heading` (like `SW`, or `None`) and `level`. Each `WindHour` has `time`, `speed` and `gust` (m/s), `direction` and `level`, and, when WindQuest gives them, `hub_speed` and `hub_gust` (m/s at the hub height). Each `Lightning` has `start`, `end` and `level` (`yellow`, `amber` or `red`); for `fog`, `yellow` and `red` are visibility under your WindQuest account's amber and red limits (1 km and 200 m when it has none). Each `Tide` has `time`, `kind` (`High` or `Low`), `height` (m above Chart Datum) and `station`, the tide station WindQuest gives tides for on your account (such as `Ramsgate`), which may not be where your wind locations are. In `get_weather()` each `Tide` also has `surge`: the forecast storm surge at the wind location around that time, in metres, or `None`. Times are in the `TIMEZONE`; WindQuest's hours are read in the time zone WindQuest gives for your account.

Also:

- `weather_assist.is_enabled()`: whether WindQuest or CEFAS is set up.
- `await weather_assist.get_windquest_service()`: whether WindQuest answers with your key, for health checks.
- `weather_assist.cefas_page_url()`: the buoy's WaveNet page, for a link.
- `await weather_assist.get_tides()`: every high and low water WindQuest forecasts, oldest first, as `Tide`s at full precision. Empty when WindQuest isn't set up or doesn't answer. For working out tide heights between them yourself, such as when a boat can reach a shallow spot.
- `weather_assist.weather_html(weather, cefas_url=None)`: the whole work weather (lightning, icing and poor visibility alerts; sea state with WindQuest's wave forecast and, where the buoy's forecast reaches, CEFAS's beside it; on today, a Cefas buoy card with the latest reading and the chart; wind with daylight and hub-height wind; tides; and a colour key) as HTML cards for a web page, so every site shows it the same way. Add `weather_assist.STYLE` to the page's CSS. The page supplies its own `.card`, `.note`, `.muted`, `.plain`, `.table`, `.chips` with `.chip` and `.chip.on`, and buttons with `.button`, `.quiet` and `.small`, and these colours as CSS variables: `--good`, `--warn`, `--danger` and `--muted`. `cefas_url` adds a View on Cefas button beside the buoy reading.
- `weather_assist.weather_tile(href=None)`: a tile for a host's home page, as `{"title", "sub", "href", "note"}`, like the other plug-ins' tiles. `href` defaults to `/weather-assist`. `note` is `2 alerts` while lightning, icing or fog alerts from today's last `get_weather()` are still to come today, else empty, so the host can light the tile up.
- `weather_assist.day_buttons(day, url)`: a button for each day this week (Today, Tomorrow, then the days by name, like `Sat`) as `<nav class='chips'>` with `<a class='chip'>` links, the one for `day` marked `on`. Each links to `url` with `day=` added; `weather_assist.day_from(request.query.get("day"))` reads it back as the `day` for `get_weather()`, and `weather_assist.day_title(day)` gives `today`, `tomorrow` or `on Saturday` for a heading.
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
