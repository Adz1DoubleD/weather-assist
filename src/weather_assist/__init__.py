"""Work weather from WindQuest and CEFAS: wind, gusts, lightning, waves and tides,
as plain data for a host to show its own way, with the CEFAS wave chart."""

import asyncio
import contextlib
import logging
import math
import os
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import Any
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

import aiohttp
import sentry_sdk

from weather_assist.data import (
    Forecast,
    Lightning,
    Sea,
    SeaReading,
    Tide,
    WaterLevel,
    WaterPoint,
    Weather,
    WindHour,
)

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
WINDQUEST_SHARE_SECONDS = 60
SHARED: dict[str, Any] = {}
CEFAS_RESULTS_URL = (
    "https://wavenet-api.cefas.co.uk/api/Detail/Results/{buoy}/INT?showForecast=true"
)
CEFAS_CHART_URL = "https://wavenet-api.cefas.co.uk/api/Chart/Line/{buoy}/INT"
CEFAS_PAGE_URL = "https://wavenet.cefas.co.uk/details/{buoy}/INT"
CEFAS_HEADERS = {
    "Referer": "https://wavenet.cefas.co.uk/",
    "User-Agent": "Mozilla/5.0",
}
HEADINGS = tuple("N NNE NE ENE E ESE SE SSE S SSW SW WSW W WNW NW NNW".split())
LIMITS = {"wave": (1.1, 1.5), "wind": (12.0, 15.0)}
LIGHTNING = ("yellow", "amber", "red")
FOG = [1.0, 0.2]
DAYS = 7
LATEST: dict[str, Forecast] = {}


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
    return bool(
        SETTINGS.cefas_buoy
        or (SETTINGS.windquest_api_key and SETTINGS.windquest_api_token)
    )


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
    except (aiohttp.ClientError, TimeoutError) as e:
        logging.warning("Weather Assist: %s didn't answer: %r", urlsplit(url).netloc, e)
        return {"error": True, "status": 999, "message": str(e)}
    except Exception as e:
        sentry_sdk.capture_exception(e)
        return {"error": True, "status": 999, "message": str(e)}


async def _windquest() -> dict | None:
    if not (SETTINGS.windquest_api_key and SETTINGS.windquest_api_token):
        return None
    loop = asyncio.get_running_loop()
    if not (
        SHARED.get("loop") is loop
        and loop.time() - SHARED["at"] < WINDQUEST_SHARE_SECONDS
    ):
        SHARED.update(
            loop=loop,
            at=loop.time(),
            task=loop.create_task(
                fetch(
                    WINDQUEST_URL,
                    params={
                        "APIKey": SETTINGS.windquest_api_key,
                        "APIToken": SETTINGS.windquest_api_token,
                        "Rand": "0",
                    },
                    timeout=WINDQUEST_TIMEOUT,
                )
            ),
        )
    data = await asyncio.shield(SHARED["task"])
    if not data or data.get("error"):
        SHARED.clear()
        return None
    return data


async def get_windquest_service() -> bool:
    """Whether the WindQuest API answers with the configured key and token."""
    data = await _windquest()
    return bool(data and data.get("Forecast"))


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
    except (aiohttp.ClientError, TimeoutError) as e:
        logging.warning("Weather Assist: %s didn't answer: %r", urlsplit(url).netloc, e)
        return None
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


async def _get_sea(hours: int = 6, day: int = 0, chart: bool = True) -> Sea:
    buoy = SETTINGS.cefas_buoy
    now = datetime.now(UTC)
    res, png = await asyncio.gather(
        fetch(CEFAS_RESULTS_URL.format(buoy=buoy), headers=CEFAS_HEADERS, timeout=20),
        _fetch_bytes(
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
        if chart and not day
        else asyncio.sleep(0),
    )
    data = None if res.get("error") else res.get("value")
    if not isinstance(data, list):
        sea = Sea(available=False)
    else:
        local = ZoneInfo(SETTINGS.timezone)
        readings = []
        for r in data:
            if not isinstance(r, dict):
                continue
            vals = {}
            for p in r.get("results", []):
                with contextlib.suppress(TypeError, ValueError, KeyError):
                    vals[p["identifier"]] = float(p["value"])
            if not math.isfinite(vals.get("Hm0", math.nan)):
                continue
            try:
                when = _parse_dt(str(r["timestamp"])).astimezone(local)
            except (KeyError, ValueError):
                continue
            height = round(vals["Hm0"], 2)
            reading = SeaReading(
                when,
                height,
                HEADINGS[round(vals["W_PDIR"] / 22.5) % 16]
                if math.isfinite(vals.get("W_PDIR", math.nan))
                else None,
                _level(height, "wave"),
            )
            readings.append((r.get("isForecast", False), reading))
        observed = sorted((x for f, x in readings if not f), key=lambda x: x.time)
        forecast = sorted((x for f, x in readings if f), key=lambda x: x.time)
        if day:
            target = (datetime.now(local) + timedelta(days=day)).date()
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
                forecast=[x for x in forecast if x.time >= now_hour][:hours],
            )
    sea.chart = png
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
    hours: int = 6, location: str | None = None, day: int = 0
) -> Forecast:
    location = location or SETTINGS.windquest_location
    data = await _windquest()
    if not data:
        return Forecast(available=False, location=location or "")
    for m in data.get("MetaData", []):
        limits = m.get("WeatherWarningLimits") or {}
        for kind, name in (("wind", "WindLimits"), ("wave", "SigWaveLimits")):
            with contextlib.suppress(KeyError, TypeError, ValueError):
                LIMITS[kind] = (
                    float(limits[f"{name}Amber"]),
                    float(limits[f"{name}Red"]),
                )
        for i, name in enumerate(("Amber", "Red")):
            with contextlib.suppress(KeyError, TypeError, ValueError):
                FOG[i] = float(limits[f"VisibilityLimits{name}"])
    forecasts = data.get("Forecast", [])
    loc = (
        (
            location
            and next(
                (
                    f
                    for f in forecasts
                    if (f.get("Location") or {}).get("Name") == location
                ),
                None,
            )
        )
        or next(
            (
                f
                for f in forecasts
                if (f.get("Location") or {}).get("MainLocation") == "1"
            ),
            None,
        )
        or (forecasts[0] if forecasts else None)
    )
    if not loc:
        return Forecast(available=False, location=location or "")

    wqf = loc.get("WindQuestForecast") or {}
    local = ZoneInfo(SETTINGS.timezone)
    now = datetime.now(local).replace(minute=0, second=0, microsecond=0)
    target = (now + timedelta(days=day)).date()
    picked: list[WindHour] = []
    sea: list[SeaReading] = []
    numbers: dict[str, list[float | None]] = {}
    for name in (
        "WindSpeedHeight_ms",
        "GustSpeedHeight_ms",
        "SignificantWaveHeight",
        "Visibility",
    ):
        numbers[name] = []
        for raw in str(wqf.get(name) or "").split(","):
            try:
                numbers[name].append(float(raw))
            except ValueError:
                numbers[name].append(None)
    icing = {
        name: str(wqf.get(key) or "").split(",")
        for name, key in (
            ("turbine_icing", "TurbineIcingRisk"),
            ("ground_icing", "GroundIcingRisk"),
        )
    }
    runs: dict[str, list[Lightning]] = {
        "lightning": [],
        "turbine_icing": [],
        "ground_icing": [],
        "fog": [],
    }
    open_runs: dict[str, Lightning | None] = dict.fromkeys(runs)
    columns = {
        key: str(wqf.get(key) or "").split(",")
        for key in (
            "ValidTime",
            "WindSpeed_ms",
            "GustSpeed_ms",
            "WindDirection",
            "LightningRisk",
        )
    }
    for i, t in enumerate(columns["ValidTime"]):
        s, g, d, lr = (
            (columns[key][i : i + 1] or [""])[0]
            for key in (
                "WindSpeed_ms",
                "GustSpeed_ms",
                "WindDirection",
                "LightningRisk",
            )
        )
        try:
            when = datetime.strptime(t.strip(), "%Y-%m-%d %H:%M").replace(tzinfo=local)
            speed, gust = round(float(s), 1), round(float(g), 1)
        except ValueError:
            continue
        if day:
            if when.date() != target or when.hour < 6 or when.hour % 3:
                continue
        elif when < now:
            continue
        waves = (numbers["SignificantWaveHeight"][i : i + 1] or [None])[0]
        if waves is not None:
            sea.append(
                SeaReading(when, round(waves, 1), None, _level(round(waves, 1), "wave"))
            )
        if len(picked) >= hours:
            break
        hub_speed, hub_gust, visibility = (
            (numbers[name][i : i + 1] or [None])[0]
            for name in (
                "WindSpeedHeight_ms",
                "GustSpeedHeight_ms",
                "Visibility",
            )
        )
        picked.append(
            WindHour(
                when,
                speed,
                gust,
                d,
                _level(speed, "wind"),
                None if hub_speed is None else round(hub_speed, 1),
                None if hub_gust is None else round(hub_gust, 1),
            )
        )
        risks = {
            "lightning": lr.strip().lower(),
            **{
                name: (values[i : i + 1] or [""])[0].strip().lower()
                for name, values in icing.items()
            },
            "fog": ""
            if visibility is None
            else "red"
            if visibility < FOG[1]
            else "yellow"
            if visibility < FOG[0]
            else "",
        }
        for kind, risk in risks.items():
            run = open_runs[kind]
            if risk in LIGHTNING:
                if run is None:
                    open_runs[kind] = Lightning(when, when, risk)
                else:
                    run.end = when
                    if LIGHTNING.index(risk) > LIGHTNING.index(run.level):
                        run.level = risk
            elif run:
                runs[kind].append(run)
                open_runs[kind] = None
    for kind, run in open_runs.items():
        if run:
            runs[kind].append(run)

    hub_height = None
    for m in data.get("MetaData", []):
        with contextlib.suppress(TypeError, ValueError):
            hub_height = hub_height or int(float(m.get("WindHeight")))
    sunrise = sunset = None
    with contextlib.suppress(ValueError, IndexError):
        index = (
            target
            - datetime.strptime(
                wqf["ValidTime"].split(",")[0].strip()[:10], "%Y-%m-%d"
            ).date()
        ).days
        summaries = wqf.get("DaySummaries") or {}
        rises = str(summaries.get("SunRise") or "").split(",")
        sets = str(summaries.get("SunSet") or "").split(",")
        if index >= 0 and rises[index].strip() and sets[index].strip():
            sunrise, sunset = rises[index].strip(), sets[index].strip()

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
    if day:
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
    return Forecast(
        True,
        (loc.get("Location") or {}).get("Name") or location or "",
        picked,
        runs["lightning"],
        tides,
        runs["turbine_icing"],
        runs["ground_icing"],
        runs["fog"],
        hub_height if any(h.hub_speed is not None for h in picked) else None,
        sunrise,
        sunset,
        sea,
    )


async def get_tides() -> list[Tide]:
    """Every high and low water WindQuest forecasts, oldest first, at full
    precision. Empty when WindQuest isn't set up or doesn't answer."""
    data = await _windquest()
    return _tides(data) if data else []


async def get_water_levels() -> list[WaterPoint]:
    """Every WindQuest location with its position and hourly water level (tide plus
    surge, in metres above mean sea level). Empty when WindQuest isn't set up or
    doesn't answer."""
    points = []
    for f in (await _windquest() or {}).get("Forecast", []):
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
    tomorrow: bool = False, chart: bool = True, hours: int = 6, day: int = 0
) -> Weather:
    """Today's work weather, or a later day's from 06:00 every three hours: up to
    hours of wind and waves, lightning risk, the tides and, unless chart is False,
    the CEFAS wave chart as PNG bytes. day is how many days from today, up to
    DAYS - 1; tomorrow=True is the same as day=1."""
    day = day or int(tomorrow)
    forecast, sea = await asyncio.gather(
        _get_forecast(hours, day=day)
        if SETTINGS.windquest_api_key and SETTINGS.windquest_api_token
        else asyncio.sleep(0),
        _get_sea(hours, day, chart) if SETTINGS.cefas_buoy else asyncio.sleep(0),
    )
    if not day and forecast is not None and forecast.available:
        LATEST["today"] = forecast
    return Weather(day == 1, sea, forecast, day)


from weather_assist.page import (  # noqa: E402, F401
    STYLE,
    day_buttons,
    day_from,
    day_title,
    weather_html,
    weather_tile,
)
