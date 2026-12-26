"""The work weather as part of a web page, so every site shows it the same way.

weather_html() gives the cards for one day and day_buttons() the buttons to pick
the day; STYLE is the CSS only these cards need. The host page supplies the rest
of its look (.card, .note, .muted, .plain, .table, .chips with .chip and .chip.on,
headings, and buttons with .button, .quiet and .small) and these colours as CSS
variables: --good, --warn, --danger and --muted."""

import base64
import html
from datetime import datetime, timedelta
from typing import TYPE_CHECKING
from zoneinfo import ZoneInfo

from weather_assist import DAYS, FOG, LATEST, SETTINGS

if TYPE_CHECKING:
    from weather_assist.data import Weather

SURGE_SHOWN = 0.2
LEVELS = {"green": "Within limits", "yellow": "Near the limit", "red": "Over the limit"}
FOG_LEVELS = {"yellow": "Under 1 km"}

STYLE = """
.level { white-space: nowrap; }
.level::before {
  content: ""; display: inline-block; width: 9px; height: 9px; margin-right: 6px;
  border-radius: 50%; background: var(--muted); vertical-align: 1px;
}
.level.green::before { background: var(--good); }
.level.yellow::before { background: var(--warn); }
.level.red::before { background: var(--danger); }
.card.alert { border-left: 4px solid var(--warn); }
.card.alert.red { border-left-color: var(--danger); }
.weather .now { margin: 0 0 8px; font-size: 1.1rem; display: flex; flex-wrap: wrap;
  align-items: center; justify-content: space-between; gap: 8px 12px; }
.weather .now a.button { margin: 0 0 0 auto; }
.weather img { display: block; width: 100%; height: auto; margin-top: 12px;
  border-radius: 10px; }
.key { display: flex; flex-wrap: wrap; gap: 4px 16px; margin: 10px 0 0;
  font-size: 13px; }
"""


def weather_tile(href: str | None = None) -> dict[str, str]:
    """A tile for a host's home page that opens the work weather, as
    {"title": ..., "sub": ..., "href": ..., "note": ...}. href defaults to
    /weather-assist. note is "2 alerts" while lightning, icing or fog alerts from
    today's last get_weather() are still to come today, else ""."""
    now = datetime.now(ZoneInfo(SETTINGS.timezone)).replace(
        minute=0, second=0, microsecond=0
    )
    forecast = LATEST.get("today")
    waiting = sum(
        1
        for kind in ("lightning", "turbine_icing", "ground_icing", "fog")
        if forecast is not None
        and any(
            x.end >= now and x.end.date() == now.date() for x in getattr(forecast, kind)
        )
    )
    return {
        "title": "Weather Assist",
        "sub": "Sea state, wind and tides",
        "href": href or "/weather-assist",
        "note": f"{waiting} alert{'s' if waiting != 1 else ''}" if waiting else "",
    }


def day_from(asked: str | None) -> int:
    """The day a page's day= value asks for, in days from today: "tomorrow" or a
    number up to DAYS - 1. Anything else is today, 0."""
    return (
        1
        if asked == "tomorrow"
        else int(asked)
        if asked and asked.isdecimal() and int(asked) < DAYS
        else 0
    )


def day_title(day: int) -> str:
    """The day for a heading: "today", "tomorrow" or "on Saturday"."""
    return (
        "today"
        if day == 0
        else "tomorrow"
        if day == 1
        else f"on {datetime.now(ZoneInfo(SETTINGS.timezone)) + timedelta(days=day):%A}"
    )


def day_buttons(day: int, url: str) -> str:
    """A button for each day this week, Today and Tomorrow then the days by name,
    with day on. Each links to url with day= added (none for today), which
    day_from() reads back."""
    today = datetime.now(ZoneInfo(SETTINGS.timezone))
    return (
        "<nav class='chips' aria-label='Day'>"
        + "".join(
            f"<a class='chip{' on' if d == day else ''}' href='"
            + html.escape(
                url
                + (
                    ""
                    if d == 0
                    else ("&" if "?" in url else "?")
                    + ("day=tomorrow" if d == 1 else f"day={d}")
                )
            )
            + "'"
            + (" aria-current=page" if d == day else "")
            + ">"
            + (
                "Today"
                if d == 0
                else "Tomorrow"
                if d == 1
                else f"{today + timedelta(days=d):%a}"
            )
            + "</a>"
            for d in range(DAYS)
        )
        + "</nav>"
    )


def weather_html(
    report: "Weather", tomorrow: bool = False, cefas_url: str | None = None
) -> str:
    """The sea state, wind, lightning risk and tides for one day, as page HTML.
    cefas_url adds a View on Cefas button by the buoy reading. Empty when there
    is nothing to show."""
    sea, wind = report.sea, report.forecast
    body = "".join(
        "<div class='card note alert "
        + ("red" if any(x.level == "red" for x in runs) else "yellow")
        + f"'><b>{title}</b>"
        + "".join(
            "<br>"
            + (
                (
                    f"Under {FOG[1] * 1000:.0f} m"
                    if x.level == "red"
                    else FOG_LEVELS.get(x.level, x.level.capitalize())
                )
                if title == "Poor visibility"
                else x.level.capitalize()
            )
            + f": {x.start:%H:%M}"
            + (f"–{x.end:%H:%M}" if x.end != x.start else "")
            for x in runs
        )
        + "</div>"
        for title, runs in (
            ()
            if wind is None
            else (
                ("Lightning risk", wind.lightning),
                ("Turbine icing risk", wind.turbine_icing),
                ("Ground icing risk", wind.ground_icing),
                ("Poor visibility", wind.fog),
            )
        )
        if runs
    )
    day = report.day or int(tomorrow)
    windquest = {w.time: w for w in wind.waves} if wind is not None else {}
    buoy = {x.time: x for x in sea.forecast} if sea is not None else {}
    reading = (
        min(windquest)
        if sea is not None
        and sea.now
        and windquest
        and min(windquest) not in buoy
        and timedelta(0) <= min(windquest) - sea.now.time <= timedelta(hours=1)
        else None
    )
    if reading and sea is not None and sea.now:
        buoy[reading] = sea.now
    headings = any(x.heading for x in buoy.values())
    if windquest or buoy or sea is not None:
        body += (
            "<h2>Sea state</h2><div class='card weather'>"
            + (
                "<div class='table'><table><tr><th>Time</th>"
                + (
                    "<th>WindQuest</th><th>Cefas</th>"
                    if windquest and buoy
                    else "<th>Waves</th>"
                )
                + ("<th>From</th>" if headings else "")
                + "</tr>"
                + "".join(
                    f"<tr><td>{t:%H:%M}</td>"
                    + "".join(
                        f"<td><span class='level {x.level}'>"
                        f"{x.height:.{places}f} m</span></td>"
                        if x
                        else "<td></td>"
                        for x, places, shown in (
                            (windquest.get(t), 1, windquest),
                            (buoy.get(t), 2, buoy),
                        )
                        if shown
                    )
                    + (
                        f"<td>{getattr(buoy.get(t), 'heading', None) or ''}</td>"
                        if headings
                        else ""
                    )
                    + "</tr>"
                    for t in sorted(set(windquest) | set(buoy))
                )
                + "</table></div>"
                + (
                    "<p class='muted'>WindQuest is the forecast for your site; "
                    "Cefas is the buoy's"
                    + (
                        f", and at {reading:%H:%M} its latest reading"
                        if reading and sea is not None and sea.now
                        else ""
                    )
                    + ".</p>"
                    if windquest and buoy
                    else "<p class='muted'>The buoy's forecast doesn't reach this "
                    "far yet.</p>"
                    if day and sea is not None and sea.available
                    else ""
                )
                if windquest or buoy
                else "No wave forecast for "
                + ("tomorrow" if day == 1 else "that day")
                + " yet."
                if day
                else "No wave forecast right now."
            )
            + "</div>"
        )
    if sea is not None and (not day or not sea.available):
        cefas = (
            "<a class='button quiet small' href='"
            + html.escape(cefas_url)
            + "' rel='noopener noreferrer'>View on Cefas</a>"
            if cefas_url
            else ""
        )
        inner = (
            (
                "<p class='now'><span>"
                + (
                    f"<b>Now</b> <span class='level {sea.now.level}'>"
                    f"{sea.now.height:.2f} m</span> "
                    + (f"{sea.now.heading} · " if sea.now.heading else "")
                    + f"<span class='muted'>buoy at {sea.now.time:%H:%M}</span>"
                    if sea.now
                    else ""
                )
                + f"</span>{cefas}</p>"
                if sea.now or cefas
                else ""
            )
            + ("" if sea.available else "The wave buoy isn't answering right now.")
            + (
                "<img src='data:image/png;base64,"
                + base64.b64encode(sea.chart).decode()
                + "' alt='Wave height chart from the buoy'>"
                if sea.chart
                else ""
            )
        )
        body += (
            f"<h2>Cefas buoy</h2><div class='card weather'>{inner}</div>"
            if inner
            else ""
        )
    if wind is not None:
        hub = any(h.hub_speed is not None for h in wind.hours)
        body += (
            "<h2>Wind</h2><div class='card weather'>"
            + (
                f"<p class='muted'>Daylight {wind.sunrise}–{wind.sunset}</p>"
                if wind.available and wind.sunrise and wind.sunset
                else ""
            )
            + (
                "WindQuest isn't answering right now."
                if not wind.available
                else "No wind forecast for this time."
                if not wind.hours
                else "<div class='table'><table><tr><th>Time</th><th>Wind</th>"
                "<th>Gust</th>"
                + (
                    f"<th>At {wind.hub_height} m</th>"
                    if hub and wind.hub_height
                    else "<th>At hub</th>"
                    if hub
                    else ""
                )
                + "<th>From</th></tr>"
                + "".join(
                    f"<tr><td>{h.time:%H:%M}</td><td><span class='level {h.level}'>"
                    f"{h.speed:.1f} m/s</span></td><td>{h.gust:.1f} m/s</td>"
                    + (
                        "<td>"
                        + (
                            f"{h.hub_speed:.1f} / {h.hub_gust:.1f} m/s"
                            if h.hub_speed is not None and h.hub_gust is not None
                            else f"{h.hub_speed:.1f} m/s"
                            if h.hub_speed is not None
                            else ""
                        )
                        + "</td>"
                        if hub
                        else ""
                    )
                    + f"<td>{html.escape(h.direction)}</td></tr>"
                    for h in wind.hours
                )
                + "</table></div>"
                + ("<p class='muted'>At hub height: wind / gust.</p>" if hub else "")
            )
            + "</div>"
        )
        if wind.tides:
            body += (
                "<h2>Tides"
                + (
                    f" · {html.escape(wind.tides[0].station)}"
                    if wind.tides[0].station
                    else ""
                )
                + "</h2><div class='card'><ul class='plain'>"
                + "".join(
                    f"<li><b>{t.kind} water</b> {t.time:%H:%M} · {t.height:.1f} m"
                    + (
                        f" <span class='muted'>· surge {t.surge:+.1f} m</span>"
                        if t.surge is not None and abs(t.surge) >= SURGE_SHOWN
                        else ""
                    )
                    + "</li>"
                    for t in wind.tides
                )
                + "</ul></div>"
            )
    if "level " in body:
        body += (
            "<p class='muted key'>"
            + " ".join(
                f"<span class='level {level}'>{label}</span>"
                for level, label in LEVELS.items()
            )
            + "</p>"
        )
    return body
