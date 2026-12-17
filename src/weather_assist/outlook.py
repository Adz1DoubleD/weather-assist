"""The week ahead from the same WindQuest and CEFAS forecasts, a day at a time."""

from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from weather_assist import LIGHTNING, SETTINGS, _get_forecast, _get_sea
from weather_assist.data import Outlook, OutlookDay


async def get_outlook(days: int = 7, start: int = 6, end: int = 18) -> Outlook:
    """The week ahead from today: for each day, the highest wind, gust, hub-height
    wind and waves between start and end o'clock (today only from now on), and
    the lightning, icing and fog risk in those hours. Days with no figures are
    left out."""
    forecast = (
        await _get_forecast(24 * days)
        if SETTINGS.windquest_api_key and SETTINGS.windquest_api_token
        else None
    )
    sea = await _get_sea(24 * days, chart=False) if SETTINGS.cefas_buoy else None
    local = ZoneInfo(SETTINGS.timezone)
    today = datetime.now(local).date()
    outlook = Outlook(
        [],
        start,
        end,
        forecast.hub_height if forecast else None,
        None if forecast is None else forecast.available,
        None if sea is None else sea.available,
    )
    for n in range(days):
        day = today + timedelta(days=n)
        first = datetime.combine(day, time(start), tzinfo=local)
        last = datetime.combine(day, time(end), tzinfo=local)
        hours = [
            h for h in (forecast.hours if forecast else []) if first <= h.time <= last
        ]
        waves = [
            w for w in (forecast.waves if forecast else []) if first <= w.time <= last
        ]
        cefas = [x for x in (sea.forecast if sea else []) if first <= x.time <= last]
        if not (hours or waves or cefas):
            continue
        windiest = max(hours, key=lambda h: h.speed, default=None)
        hubs = [h.hub_speed for h in hours if h.hub_speed is not None]
        hub_gusts = [h.hub_gust for h in hours if h.hub_gust is not None]
        risks = {}
        for kind in ("lightning", "turbine_icing", "ground_icing", "fog"):
            levels = [
                r.level
                for r in (getattr(forecast, kind) if forecast else [])
                if r.start <= last and r.end >= first and r.level in LIGHTNING
            ]
            if levels:
                risks[kind] = max(levels, key=LIGHTNING.index)
        outlook.days.append(
            OutlookDay(
                day,
                windiest.speed if windiest else None,
                max((h.gust for h in hours), default=None),
                windiest.level if windiest else None,
                max(hubs, default=None),
                max(hub_gusts, default=None),
                max(waves, key=lambda w: w.height, default=None),
                max(cefas, key=lambda x: x.height, default=None),
                risks,
            )
        )
    return outlook
