"""Work weather from WindQuest and CEFAS: wind, gusts, lightning, waves and tides,
as plain data for a host to show its own way, with the CEFAS wave chart."""

import contextlib
import os
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import Any
from zoneinfo import ZoneInfo

import aiohttp
import sentry_sdk

SETTINGS = SimpleNamespace(
    cefas_buoy=None,
    windquest_api_key=None,
    windquest_api_token=None,
    windquest_location=None,
    timezone="Europe/London",
)
ENV_VARS = {
    "cefas_buoy": "CEFAS_BUOY",
    "windquest_api_key": "WINDQUEST_API_KEY",
    "windquest_api_token": "WINDQUEST_API_TOKEN",
    "windquest_location": "WINDQUEST_LOCATION",
    "timezone": "TIMEZONE",
}

WINDQUEST_URL = "https://api.weatherquest.co.uk/API/WindQuest/API-Forecast"
WINDQUEST_TIMEOUT = 30
CEFAS_RESULTS_URL = (
    "https://wavenet-api.cefas.co.uk/api/Detail/Results/{buoy}/INT?showForecast=true"
)
CEFAS_CHART_URL = "https://wavenet-api.cefas.co.uk/api/Chart/Line/{buoy}/INT"
CEFAS_PAGE_URL = "https://wavenet.cefas.co.uk/details/{buoy}/INT"
CEFAS_HEADERS = {
    "Referer": "https://wavenet.cefas.co.uk/",
    "User-Agent": "Mozilla/5.0",
}
HEADINGS = (
    "N",
    "NNE",
    "NE",
    "ENE",
    "E",
    "ESE",
    "SE",
    "SSE",
    "S",
    "SSW",
    "SW",
    "WSW",
    "W",
    "WNW",
    "NW",
    "NNW",
)
LIMITS = {"wave": (0.8, 1.3), "wind": (12.0, 18.0)}
LIGHTNING = ("yellow", "amber", "red")


@dataclass
class SeaReading:
    """One wave reading or forecast hour. height is the significant wave height in
    metres; level is "green", "yellow" or "red" against the wave limits."""

    time: datetime
    height: float
    heading: str | None
    level: str


@dataclass
class Sea:
    """The CEFAS buoy: its latest reading (today only) and the forecast hours.
    available is False when CEFAS didn't answer."""

    available: bool
    now: SeaReading | None = None
    forecast: list[SeaReading] = field(default_factory=list)
    chart: bytes | None = None


@dataclass
class WindHour:
    """One forecast hour. Speeds are in m/s; level is "green", "yellow" or "red"
    against the wind limits."""

    time: datetime
    speed: float
    gust: float
    direction: str
    level: str


@dataclass
class Lightning:
    """A run of hours with lightning risk, at its highest level: "yellow", "amber"
    or "red"."""

    start: datetime
    end: datetime
    level: str


@dataclass
class Tide:
    """A high or low water. kind is "High" or "Low"; height is in metres above
    Chart Datum; station is the tide station it's for, such as "Ramsgate".
    surge is the forecast storm surge at the wind location around that time, in
    metres (None when it isn't known)."""

    time: datetime
    kind: str
    height: float
    station: str = ""
    surge: float | None = None


@dataclass
class WaterLevel:
    """The forecast water level for one hour, in metres above mean sea level:
    the tide plus the surge, with the surge also on its own."""

    time: datetime
    level: float
    surge: float


@dataclass
class WaterPoint:
    """A WindQuest location with its hourly water levels."""

    name: str
    latitude: float
    longitude: float
    levels: list[WaterLevel] = field(default_factory=list)


@dataclass
class Forecast:
    """WindQuest for one location: wind by hour, lightning risk and the tides.
    available is False when WindQuest didn't answer."""

    available: bool
    location: str = ""
    hours: list[WindHour] = field(default_factory=list)
    lightning: list[Lightning] = field(default_factory=list)
    tides: list[Tide] = field(default_factory=list)


@dataclass
class Weather:
    """Today's or tomorrow's work weather. sea is None when no buoy is set up and
    forecast is None when WindQuest isn't."""

    tomorrow: bool
    sea: Sea | None
    forecast: Forecast | None


def setup(env_prefix: str = "", **options: Any) -> None:
    """Read the settings from environment variables (with an optional prefix),
    then apply any given here, such as setup(timezone="Europe/London")."""
    unknown = set(options) - set(vars(SETTINGS))
    if unknown:
        raise TypeError(f"Unknown weather settings: {sorted(unknown)}")
    for name, var in ENV_VARS.items():
        value = (os.environ.get(f"{env_prefix}{var}") or "").strip()
        if value:
            setattr(SETTINGS, name, value)
    for name, value in options.items():
        setattr(SETTINGS, name, value)


def cefas_page_url() -> str | None:
    """The CEFAS WaveNet page for the buoy, if there is one."""
    return (
        CEFAS_PAGE_URL.format(buoy=SETTINGS.cefas_buoy) if SETTINGS.cefas_buoy else None
    )


def is_enabled() -> bool:
    """Whether WindQuest or CEFAS is set up."""
    return bool(SETTINGS.cefas_buoy or SETTINGS.windquest_api_key)


async def fetch(
    url: str,
    headers: dict[str, str] | None = None,
    params: dict[str, Any] | None = None,
    timeout: int = 5,
) -> Any:
    try:
        async with (
            aiohttp.ClientSession() as session,
            session.get(
                url,
                headers=headers,
                params=params,
                timeout=aiohttp.ClientTimeout(total=timeout),
            ) as response,
        ):
            if response.status == 200:
                res = await response.json()
                return res if isinstance(res, dict) else {"value": res, "status": 200}
            return {"error": True, "status": response.status}
    except Exception as e:
        sentry_sdk.capture_exception(e)
        return {"error": True, "status": 999, "message": str(e)}


async def _windquest() -> Any:
    return await fetch(
        WINDQUEST_URL,
        params={
            "APIKey": SETTINGS.windquest_api_key,
            "APIToken": SETTINGS.windquest_api_token,
            "Rand": "0",
        },
        timeout=WINDQUEST_TIMEOUT,
    )


async def get_windquest_service() -> bool:
    """Whether the WindQuest API answers with the configured key and token."""
    if not (SETTINGS.windquest_api_key and SETTINGS.windquest_api_token):
        return False
    data = await _windquest()
    return bool(data) and not data.get("error") and bool(data.get("Forecast"))


async def _fetch_bytes(
    url: str,
    headers: dict[str, str] | None = None,
    params: dict[str, Any] | None = None,
    timeout: int = 5,
) -> bytes | None:
    try:
        async with (
            aiohttp.ClientSession(
                timeout=aiohttp.ClientTimeout(total=timeout)
            ) as session,
            session.get(url, headers=headers, params=params) as response,
        ):
            return await response.read() if response.status == 200 else None
    except Exception as e:
        sentry_sdk.capture_exception(e)
        return None


def _level(value: float, kind: str) -> str:
    amber, red = LIMITS[kind]
    return "red" if value > red else "yellow" if value >= amber else "green"


def _parse_dt(raw_str: str) -> datetime:
    if "T" in raw_str:
        dt = datetime.fromisoformat(raw_str.replace("Z", "+00:00"))
        return dt if dt.tzinfo else dt.replace(tzinfo=UTC)
    return datetime.strptime(raw_str, "%Y-%m-%d").replace(tzinfo=UTC)


async def _get_sea(hours: int = 6, tomorrow: bool = False, chart: bool = True) -> Sea:
    buoy = SETTINGS.cefas_buoy
    res = await fetch(
        CEFAS_RESULTS_URL.format(buoy=buoy), headers=CEFAS_HEADERS, timeout=20
    )
    data = None if res.get("error") else res.get("value")
    if data is None:
        sea = Sea(available=False)
    else:
        local = ZoneInfo(SETTINGS.timezone)
        readings = []
        for r in data:
            vals = {}
            for p in r.get("results", []):
                with contextlib.suppress(TypeError, ValueError, KeyError):
                    vals[p["identifier"]] = float(p["value"])
            if "Hm0" not in vals:
                continue
            height = round(vals["Hm0"], 2)
            reading = SeaReading(
                _parse_dt(r["timestamp"]).astimezone(local),
                height,
                HEADINGS[round(vals["W_PDIR"] / 22.5) % 16]
                if "W_PDIR" in vals
                else None,
                _level(height, "wave"),
            )
            readings.append((r.get("isForecast", False), reading))
        observed = sorted((x for f, x in readings if not f), key=lambda x: x.time)
        forecast = sorted((x for f, x in readings if f), key=lambda x: x.time)
        if tomorrow:
            target = (datetime.now(local) + timedelta(days=1)).date()
            picked = [
                x
                for x in forecast
                if x.time.date() == target and x.time.hour >= 6 and not x.time.hour % 3
            ]
            sea = Sea(available=True, forecast=picked[:hours])
        else:
            now_hour = datetime.now(local).replace(minute=0, second=0, microsecond=0)
            sea = Sea(
                available=True,
                now=observed[-1] if observed else None,
                forecast=[x for x in forecast if x.time > now_hour][:hours],
            )
    if chart:
        now = datetime.now(UTC)
        sea.chart = await _fetch_bytes(
            CEFAS_CHART_URL.format(buoy=buoy),
            headers=CEFAS_HEADERS,
            params={
                "parameterCode": "Hm0",
                "start": (now - timedelta(days=2)).strftime("%Y-%m-%dT%H:%M:%S"),
                "end": (now + timedelta(days=3)).strftime("%Y-%m-%dT%H:%M:%S"),
                "showForecast": "true",
                "showWQ": "true",
                "multi": "false",
            },
            timeout=20,
        )
    return sea


def _tides(data: dict) -> list[Tide]:
    local = ZoneInfo(SETTINGS.timezone)
    station = next(
        (
            str(m["Tides"].get("LocationName") or "")
            for m in data.get("MetaData", [])
            if isinstance(m.get("Tides"), dict)
        ),
        "",
    )
    tides = []
    for x in data.get("TidalForecast", []):
        tide = x.get("Tides", {})
        try:
            when = (
                datetime.strptime(tide["ValidDate"], "%Y-%m-%d %H:%M:%S")
                .replace(tzinfo=UTC)
                .astimezone(local)
            )
            height = float(tide["Height"])
        except (KeyError, ValueError, TypeError):
            continue
        kind = "High" if tide.get("EventType") == "HighWater" else "Low"
        tides.append(Tide(when, kind, height, station))
    return sorted(tides, key=lambda t: t.time)


def _water_levels(wqf: dict) -> list[WaterLevel]:
    local = ZoneInfo(SETTINGS.timezone)
    levels = []
    for t, level, surge in zip(
        wqf.get("ValidTime", "").split(","),
        wqf.get("StillWaterLevel", "").split(","),
        wqf.get("SeaSurge", "").split(","),
        strict=False,
    ):
        try:
            levels.append(
                WaterLevel(
                    datetime.strptime(t.strip(), "%Y-%m-%d %H:%M").replace(
                        tzinfo=local
                    ),
                    float(level),
                    float(surge),
                )
            )
        except ValueError:
            continue
    return levels


async def _get_forecast(
    hours: int = 6, location: str | None = None, tomorrow: bool = False
) -> Forecast:
    location = location or SETTINGS.windquest_location
    data = await _windquest()
    if not data or data.get("error"):
        return Forecast(available=False, location=location or "")
    forecasts = data.get("Forecast", [])
    loc = (
        (
            location
            and next((f for f in forecasts if f["Location"]["Name"] == location), None)
        )
        or next(
            (f for f in forecasts if f["Location"].get("MainLocation") == "1"), None
        )
        or (forecasts[0] if forecasts else None)
    )
    if not loc:
        return Forecast(available=False, location=location or "")

    wqf = loc["WindQuestForecast"]
    local = ZoneInfo(SETTINGS.timezone)
    now = datetime.now(local).replace(minute=0, second=0, microsecond=0)
    target = (now + timedelta(days=1)).date()
    picked: list[WindHour] = []
    lightning: list[Lightning] = []
    run: Lightning | None = None
    for t, s, g, d, lr in zip(
        wqf["ValidTime"].split(","),
        wqf["WindSpeed_ms"].split(","),
        wqf["GustSpeed_ms"].split(","),
        wqf["WindDirection"].split(","),
        wqf["LightningRisk"].split(","),
        strict=False,
    ):
        try:
            when = datetime.strptime(t.strip(), "%Y-%m-%d %H:%M").replace(tzinfo=local)
        except ValueError:
            continue
        if tomorrow:
            if when.date() != target or when.hour < 6 or when.hour % 3:
                continue
        elif when < now:
            continue
        speed = round(float(s), 1)
        picked.append(
            WindHour(when, speed, round(float(g), 1), d, _level(speed, "wind"))
        )
        risk = lr.strip().lower()
        if risk in LIGHTNING:
            if run is None:
                run = Lightning(when, when, risk)
            else:
                run.end = when
                if LIGHTNING.index(risk) > LIGHTNING.index(run.level):
                    run.level = risk
        elif run:
            lightning.append(run)
            run = None
        if len(picked) >= hours:
            break
    if run:
        lightning.append(run)

    levels = _water_levels(wqf)
    tides = [
        Tide(
            t.time,
            t.kind,
            round(t.height, 1),
            t.station,
            round(
                min(levels, key=lambda w: abs(w.time - t.time)).surge,
                1,
            )
            if levels
            and min(abs(w.time - t.time) for w in levels) <= timedelta(hours=1)
            else None,
        )
        for t in _tides(data)
    ]
    if tomorrow:
        tides = [t for t in tides if t.time.date() == target]
    else:
        after = datetime.now(local)
        tides = sorted(
            (
                t
                for t in (
                    next((t for t in tides if t.kind == k and t.time > after), None)
                    for k in ("High", "Low")
                )
                if t
            ),
            key=lambda t: t.time,
        )
    return Forecast(True, loc["Location"]["Name"], picked, lightning, tides)


async def get_tides() -> list[Tide]:
    """Every high and low water WindQuest forecasts, oldest first, at full
    precision. Empty when WindQuest isn't set up or doesn't answer."""
    if not (SETTINGS.windquest_api_key and SETTINGS.windquest_api_token):
        return []
    data = await _windquest()
    if not data or data.get("error"):
        return []
    return _tides(data)


async def get_water_levels() -> list[WaterPoint]:
    """Every WindQuest location with its position and hourly water level (tide plus
    surge, in metres above mean sea level). Empty when WindQuest isn't set up or
    doesn't answer."""
    if not (SETTINGS.windquest_api_key and SETTINGS.windquest_api_token):
        return []
    data = await _windquest()
    if not data or data.get("error"):
        return []
    points = []
    for f in data.get("Forecast", []):
        place = f.get("Location", {})
        try:
            points.append(
                WaterPoint(
                    place["Name"],
                    float(place["Coordinates"]["Latitude"]),
                    float(place["Coordinates"]["Longitude"]),
                    _water_levels(f.get("WindQuestForecast", {})),
                )
            )
        except (KeyError, ValueError, TypeError):
            continue
    return points


async def get_weather(
    tomorrow: bool = False, chart: bool = True, hours: int = 6
) -> Weather:
    """Today's work weather, or tomorrow's from 06:00 every three hours: up to
    hours of wind and waves, lightning risk, the next tides and, unless chart is
    False, the CEFAS wave chart as PNG bytes."""
    return Weather(
        tomorrow,
        await _get_sea(hours, tomorrow, chart) if SETTINGS.cefas_buoy else None,
        await _get_forecast(hours, tomorrow=tomorrow)
        if SETTINGS.windquest_api_key and SETTINGS.windquest_api_token
        else None,
    )


from weather_assist.page import STYLE, weather_html  # noqa: E402, F401
