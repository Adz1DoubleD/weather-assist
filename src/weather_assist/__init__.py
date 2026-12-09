"""Work weather from WindQuest and CEFAS: wind, gusts, lightning, waves and tides
as a short report, with the CEFAS wave chart."""

import contextlib
import os
from datetime import UTC, datetime, timedelta
from io import BytesIO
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


def setup(env_prefix: str = "", **options: Any) -> None:
    """Read the settings from environment variables (with an optional prefix),
    then apply any given here, such as setup(timezone="Europe/London")."""
    unknown = set(options) - set(vars(SETTINGS))
    if unknown:
        raise TypeError(f"Unknown weather settings: {sorted(unknown)}")
    for name, var in ENV_VARS.items():
        value = os.environ.get(f"{env_prefix}{var}")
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


async def get_windquest_service() -> bool:
    """Whether the WindQuest API answers with the configured key and token."""
    if not (SETTINGS.windquest_api_key and SETTINGS.windquest_api_token):
        return False

    data = await fetch(
        WINDQUEST_URL,
        params={
            "APIKey": SETTINGS.windquest_api_key,
            "APIToken": SETTINGS.windquest_api_token,
            "Rand": "0",
        },
        timeout=WINDQUEST_TIMEOUT,
    )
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


def _degrees_to_heading(deg: float) -> str:
    return HEADINGS[round(deg / 22.5) % 16]


def _get_safety_emoji(value: float, kind: str = "wave") -> str:
    if kind == "wind":
        if value > 18:
            return "🔴"
        if value >= 12:
            return "🟡"
        return "🟢"
    if value > 1.3:
        return "🔴"
    if value >= 0.8:
        return "🟡"
    return "🟢"


def _parse_dt(raw_str: str) -> tuple[datetime, bool]:
    if "T" in raw_str:
        dt = datetime.fromisoformat(raw_str.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=UTC)
        return dt, True
    dt = datetime.strptime(raw_str, "%Y-%m-%d").replace(tzinfo=UTC)
    return dt, False


async def _get_cefas_data(
    brief: bool = False, hours: int = 6, tomorrow: bool = False
) -> tuple[str | None, BytesIO | None]:
    buoy = SETTINGS.cefas_buoy
    if not buoy:
        return None, None

    text = "🌊 *Sea State*\n └ ⚠️ Service unavailable\n"
    image = None

    res = await fetch(
        CEFAS_RESULTS_URL.format(buoy=buoy), headers=CEFAS_HEADERS, timeout=20
    )
    data = None if res.get("error") else res.get("value")

    if data is not None:
        local = ZoneInfo(SETTINGS.timezone)

        rows = []
        for r in data:
            vals = {}
            for p in r.get("results", []):
                with contextlib.suppress(TypeError, ValueError, KeyError):
                    vals[p["identifier"]] = float(p["value"])
            if "Hm0" not in vals:
                continue
            dt, _ = _parse_dt(r["timestamp"])
            dt = dt.astimezone(local)
            rows.append((dt, r.get("isForecast", False), vals))

        obs = sorted((x for x in rows if not x[1]), key=lambda x: x[0])
        fc = sorted((x for x in rows if x[1]), key=lambda x: x[0])

        def line(dt: datetime, v: dict[str, float]) -> str:
            h = round(v["Hm0"], 2)
            head = _degrees_to_heading(v["W_PDIR"]) if "W_PDIR" in v else "N/A"
            return f" ├ {dt:%H:%M} {_get_safety_emoji(h)} {h}m · {head}"

        if tomorrow:
            target = (datetime.now(local) + timedelta(days=1)).date()
            lines = ["🌊 *Sea State — Tomorrow*  _(Met Office)_"]
            count = 0
            for dt, _, v in fc:
                if dt.date() != target or dt.hour < 6 or dt.hour % 3:
                    continue
                lines.append(line(dt, v))
                count += 1
                if count >= hours:
                    break
            text = (
                "🌊 *Sea State — Tomorrow*\n └ ⚠️ No forecast available.\n"
                if len(lines) == 1
                else "\n".join(
                    [lines[0]] + lines[1:-1] + [lines[-1].replace(" ├ ", " └ ", 1)]
                )
                + "\n"
            )

        elif obs or fc:
            lines = ["🌊 *Sea State*  _(Cefas / Met Office)_"]
            if obs:
                dt, _, v = obs[-1]
                h = round(v["Hm0"], 2)
                head = _degrees_to_heading(v["W_PDIR"]) if "W_PDIR" in v else "N/A"
                lines.append(
                    f" ├ Now: {_get_safety_emoji(h)} {h}m · {head}  _(buoy {dt:%H:%M})_"
                )

            now_hour = datetime.now(local).replace(minute=0, second=0, microsecond=0)
            count = 0
            for dt, _, v in fc:
                if dt <= now_hour:
                    continue
                lines.append(line(dt, v))
                count += 1
                if count >= hours:
                    break

            lines[-1] = lines[-1].replace(" ├ ", " └ ", 1)
            text = "\n".join(lines) + "\n"
        else:
            text = "🌊 *Sea State*\n └ ⚠️ No data available right now.\n"

    if not brief:
        now = datetime.now(ZoneInfo("UTC"))
        params = {
            "parameterCode": "Hm0",
            "start": (now - timedelta(days=2)).strftime("%Y-%m-%dT%H:%M:%S"),
            "end": (now + timedelta(days=3)).strftime("%Y-%m-%dT%H:%M:%S"),
            "showForecast": "true",
            "showWQ": "true",
            "multi": "false",
        }
        img = await _fetch_bytes(
            CEFAS_CHART_URL.format(buoy=buoy),
            headers=CEFAS_HEADERS,
            params=params,
            timeout=20,
        )
        if img:
            image = BytesIO(img)
            image.name = "sea_state.png"

    return text, image


async def _get_windquest_data(
    hours: int = 6, location: str | None = None, tomorrow: bool = False
) -> str | None:
    if not (SETTINGS.windquest_api_key and SETTINGS.windquest_api_token):
        return None
    location = location or SETTINGS.windquest_location

    data = await fetch(
        WINDQUEST_URL,
        params={
            "APIKey": SETTINGS.windquest_api_key,
            "APIToken": SETTINGS.windquest_api_token,
            "Rand": "0",
        },
        timeout=WINDQUEST_TIMEOUT,
    )

    if not data or data.get("error"):
        return None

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
        return None

    wqf = loc["WindQuestForecast"]
    times = wqf["ValidTime"].split(",")
    spd = wqf["WindSpeed_ms"].split(",")
    gst = wqf["GustSpeed_ms"].split(",")
    dirs = wqf["WindDirection"].split(",")
    lgt = wqf["LightningRisk"].split(",")

    local = ZoneInfo(SETTINGS.timezone)
    now = datetime.now(local).replace(minute=0, second=0, microsecond=0, tzinfo=None)
    target = (now + timedelta(days=1)).date() if tomorrow else None

    header = (
        "💨 *Wind — Tomorrow*" if tomorrow else f"💨 *Wind — {loc['Location']['Name']}*"
    )
    lines = [f"{header}  _(WindQuest)_"]
    rank = {"Yellow": 1, "Amber": 2, "Red": 3}
    windows = []
    run = None
    count = 0
    for t, s, g, d, lr in zip(times, spd, gst, dirs, lgt, strict=False):
        try:
            dt = datetime.strptime(t.strip(), "%Y-%m-%d %H:%M")
        except ValueError:
            continue
        if tomorrow:
            if dt.date() != target or dt.hour < 6 or dt.hour % 3:
                continue
        elif dt < now:
            continue
        ms = round(float(s), 1)
        gms = round(float(g), 1)
        lines.append(
            f" ├ {dt:%H:%M} {_get_safety_emoji(ms, 'wind')} {ms}m/s (gust {gms}) · {d}"
        )
        lvl = lr.strip()
        if lvl in rank:
            if run is None:
                run = [dt, dt, lvl]
            else:
                run[1] = dt
                if rank[lvl] > rank[run[2]]:
                    run[2] = lvl
        elif run:
            windows.append(run)
            run = None
        count += 1
        if count >= hours:
            break
    if run:
        windows.append(run)

    if len(lines) > 1:
        lines[-1] = lines[-1].replace(" ├ ", " └ ", 1)
        wind_text = "\n".join(lines) + "\n"
    else:
        wind_text = ""

    colour = {"Yellow": "🟡", "Amber": "🟠", "Red": "🔴"}
    wlines = []
    for start, end, lvl in windows:
        span = f"{start:%H:%M}" if start == end else f"{start:%H:%M}–{end:%H:%M}"
        wlines.append(f"*⚡ Lightning risk {colour[lvl]} {span}*")
    lightning_text = "\n".join(wlines) + "\n" if wlines else ""

    utc = ZoneInfo("UTC")
    now_local = datetime.now(local)
    events = []
    for x in data.get("TidalForecast", []):
        tide = x.get("Tides", {})
        try:
            dt = (
                datetime.strptime(tide["ValidDate"], "%Y-%m-%d %H:%M:%S")
                .replace(tzinfo=utc)
                .astimezone(local)
            )
            h = round(float(tide["Height"]), 1)
        except (KeyError, ValueError, TypeError):
            continue
        kind = "High" if tide.get("EventType") == "HighWater" else "Low"
        events.append((dt, kind, h))
    events.sort(key=lambda e: e[0])

    if tomorrow:
        picks = [e for e in events if e[0].date() == target]
    else:
        nh = next((e for e in events if e[1] == "High" and e[0] > now_local), None)
        nl = next((e for e in events if e[1] == "Low" and e[0] > now_local), None)
        picks = sorted([e for e in (nh, nl) if e], key=lambda e: e[0])

    if picks:
        tlines = [
            "🌙 *Tides — Tomorrow*  _(WindQuest)_"
            if tomorrow
            else "🌙 *Tides*  _(WindQuest)_"
        ]
        for dt, kind, h in picks:
            tlines.append(f" ├ {kind} {dt:%H:%M} · {h}m")
        tlines[-1] = tlines[-1].replace(" ├ ", " └ ", 1)
        tide_text = "\n".join(tlines) + "\n"
    else:
        tide_text = ""

    out = tide_text
    if wind_text:
        out += ("\n" if out else "") + wind_text
    if lightning_text:
        out += "\n" + lightning_text
    return out or None


async def get_weather(
    tomorrow: bool = False, brief: bool = False
) -> tuple[str, BytesIO | None]:
    sea, image = await _get_cefas_data(brief=brief, tomorrow=tomorrow)
    wind = await _get_windquest_data(tomorrow=tomorrow)

    parts = [p for p in (sea, wind) if p]
    if not parts:
        return "🌊 *Weather*\n └ ⚠️ No weather data available right now.\n", None

    return "\n".join(parts) + "\n", image
