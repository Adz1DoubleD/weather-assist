# Weather Assist

Work weather for wind turbine technicians, as a short report you can drop into a bot, a website or a morning briefing:

- **WindQuest**: wind speed, gusts, direction and lightning risk through the working day, with 🟢🟡🔴 against the wind limits.
- **CEFAS WaveNet**: wave height, period and the next tides from a wave buoy, with its wave chart.

It has no Telegram or website code of its own. Hosts put their own buttons or pages around the report.

## Install

```bash
pip install weather-assist
```

## Use

```python
import weather_assist

weather_assist.setup(timezone="Europe/London")  # reads the settings below too

text, chart = await weather_assist.get_weather()  # today
text, chart = await weather_assist.get_weather(tomorrow=True)  # tomorrow
text, chart = await weather_assist.get_weather(brief=True)  # shorter, for a briefing
```

`text` uses Telegram-style Markdown (`*bold*`, `` `code` ``). `chart` is the CEFAS wave chart as a PNG in a `BytesIO`, or `None`.

Also:

- `weather_assist.is_enabled()`: whether WindQuest or CEFAS is set up.
- `await weather_assist.get_windquest_service()`: whether WindQuest answers with your key, for health checks.
- `weather_assist.cefas_page_url()`: the buoy's WaveNet page, for a link.

## Settings

Set these as environment variables (with an optional prefix, `setup(env_prefix="MYAPP_")`) or pass them to `setup()`:

| Variable | What it is |
|---|---|
| `WINDQUEST_API_KEY`, `WINDQUEST_API_TOKEN` | Your WindQuest API key and token |
| `WINDQUEST_LOCATION` | Optional: which forecast location to use, by name; otherwise the main one |
| `CEFAS_BUOY` | Optional: the CEFAS WaveNet buoy ID |
| `TIMEZONE` | Optional: times are shown in this zone (default `Europe/London`) |

Either WindQuest or CEFAS on its own is fine; the report shows what's set up.

## Development

See [CONTRIBUTING.md](CONTRIBUTING.md).
