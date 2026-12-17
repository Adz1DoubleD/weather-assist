"""The work weather as part of a web page, so every site shows it the same way.

weather_html() gives the cards for one day and outlook_html() for the week ahead;
STYLE is the CSS only these cards need. The host page supplies the rest of its look (.card, .note, .muted, tables,
headings and buttons) and these colours as CSS variables: --good, --warn,
--danger, --muted and --line."""

import base64
import html
from typing import TYPE_CHECKING

from weather_assist import FOG

if TYPE_CHECKING:
    from weather_assist.data import Outlook, Weather

SURGE_SHOWN = 0.2
LEVELS = {"green": "Within limits", "yellow": "Near the limit", "red": "Over the limit"}
KEY = (
    "<p class='muted key'>"
    + " ".join(
        f"<span class='level {level}'>{label}</span>" for level, label in LEVELS.items()
    )
    + "</p>"
)
ALERTS = {
    "lightning": "Lightning risk",
    "turbine_icing": "Turbine icing risk",
    "ground_icing": "Ground icing risk",
    "fog": "Poor visibility",
}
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
.week th, .week td { white-space: nowrap; }
.key { display: flex; flex-wrap: wrap; gap: 4px 16px; margin: 10px 0 0;
  font-size: 13px; }
"""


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
            else ((title, getattr(wind, kind)) for kind, title in ALERTS.items())
        )
        if runs
    )
    if sea is not None:
        windquest = {w.time: w for w in (wind.waves if wind is not None else [])}
        windquest = windquest if any(x.time in windquest for x in sea.forecast) else {}
        cefas = (
            "<a class='button quiet small' href='"
            + html.escape(cefas_url)
            + "' rel='noopener noreferrer'>View on Cefas</a>"
            if cefas_url
            else ""
        )
        body += (
            "<h2>Sea state</h2><div class='card weather'>"
            + (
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
            + (
                "The wave buoy isn't answering right now."
                if not sea.available
                else "No wave forecast for tomorrow yet."
                if tomorrow and not sea.forecast
                else "No wave readings right now."
                if not (sea.now or sea.forecast)
                else (
                    "<div class='table'><table><tr><th>Time</th>"
                    + (
                        "<th>Cefas</th><th>WindQuest</th>"
                        if windquest
                        else "<th>Waves</th>"
                    )
                    + "<th>From</th></tr>"
                    + "".join(
                        f"<tr><td>{x.time:%H:%M}</td><td><span class='level "
                        f"{x.level}'>{x.height:.2f} m</span></td>"
                        + (
                            f"<td><span class='level {windquest[x.time].level}'>"
                            f"{windquest[x.time].height:.1f} m</span></td>"
                            if x.time in windquest
                            else "<td></td>"
                            if windquest
                            else ""
                        )
                        + f"<td>{x.heading or ''}</td></tr>"
                        for x in sea.forecast
                    )
                    + "</table></div>"
                    + (
                        "<p class='muted'>Cefas is the buoy's forecast; WindQuest "
                        "is the forecast for your site.</p>"
                        if windquest
                        else ""
                    )
                    if sea.forecast
                    else ""
                )
            )
        )
        body += (
            "<img src='data:image/png;base64,"
            + base64.b64encode(sea.chart).decode()
            + "' alt='Wave height chart from the buoy'>"
            if sea.chart
            else ""
        ) + "</div>"
    if wind is not None:
        hub = any(h.hub_speed is not None for h in wind.hours)
        waves = {w.time: w for w in wind.waves} if sea is None else {}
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
                + ("<th>Waves</th>" if waves else "")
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
                    + (
                        f"<td><span class='level {waves[h.time].level}'>"
                        f"{waves[h.time].height:.1f} m</span></td>"
                        if h.time in waves
                        else "<td></td>"
                        if waves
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
    return body + (KEY if "level " in body else "")


def outlook_html(outlook: "Outlook") -> str:
    """The week ahead as page HTML: an alert card for each risk with the days it
    touches, then a table of each day's highest figures. Empty when neither
    WindQuest nor CEFAS is set up."""
    if outlook.windquest is None and outlook.cefas is None:
        return ""
    days = outlook.days
    hub = any(d.hub_speed is not None for d in days)
    cefas = any(d.cefas is not None for d in days)
    waves = any(d.waves is not None for d in days)
    body = "".join(
        "<div class='card note alert "
        + ("red" if any(d.risks[kind] == "red" for d in hit) else "yellow")
        + f"'><b>{title}</b>"
        + "".join(
            f"<br>{d.day:%a %d}: "
            + (
                (
                    f"Under {FOG[1] * 1000:.0f} m"
                    if d.risks[kind] == "red"
                    else FOG_LEVELS.get(d.risks[kind], d.risks[kind].capitalize())
                )
                if kind == "fog"
                else d.risks[kind].capitalize()
            )
            for d in hit
        )
        + "</div>"
        for kind, title in ALERTS.items()
        for hit in [[d for d in days if kind in d.risks]]
        if hit
    )
    body += (
        "<h2>Week ahead</h2><div class='card weather'>"
        + (
            "<p>WindQuest isn't answering right now.</p>"
            if outlook.windquest is False
            else ""
        )
        + (
            "<p>The wave buoy isn't answering right now.</p>"
            if outlook.cefas is False
            else ""
        )
        + (
            "<div class='table'><table class='week'><tr><th>Day</th><th>Wind</th>"
            "<th>Gust</th>"
            + (
                f"<th>At {outlook.hub_height} m</th>"
                if hub and outlook.hub_height
                else "<th>At hub</th>"
                if hub
                else ""
            )
            + ("<th>Cefas</th>" if cefas else "")
            + (f"<th>{'WindQuest' if cefas else 'Waves'}</th>" if waves else "")
            + "</tr>"
            + "".join(
                f"<tr><td>{d.day:%a %d}</td><td>"
                + (
                    f"<span class='level {d.level}'>{d.wind:.1f}</span>"
                    if d.wind is not None
                    else ""
                )
                + "</td><td>"
                + (f"{d.gust:.1f}" if d.gust is not None else "")
                + "</td>"
                + (
                    "<td>"
                    + (
                        f"{d.hub_speed:.1f} / {d.hub_gust:.1f}"
                        if d.hub_speed is not None and d.hub_gust is not None
                        else f"{d.hub_speed:.1f}"
                        if d.hub_speed is not None
                        else ""
                    )
                    + "</td>"
                    if hub
                    else ""
                )
                + "".join(
                    f"<td><span class='level {x.level}'>{x.height:.{places}f}"
                    "</span></td>"
                    if x is not None
                    else "<td></td>"
                    for x, places, shown in (
                        (d.cefas, 2, cefas),
                        (d.waves, 1, waves),
                    )
                    if shown
                )
                + "</tr>"
                for d in days
            )
            + "</table></div>"
            + f"<p class='muted'>The highest each day from {outlook.start:02d}:00 "
            f"to {outlook.end:02d}:00, today from now on. Wind in m/s, waves in "
            "metres."
            + (" At hub height: wind / gust." if hub else "")
            + (
                " Cefas is the buoy's forecast; WindQuest is the forecast for "
                "your site."
                if cefas and waves
                else ""
            )
            + "</p>"
            if days
            else "<p>No forecast for the week right now.</p>"
            if outlook.windquest is not False and outlook.cefas is not False
            else ""
        )
        + "</div>"
    )
    return body + (KEY if "level " in body else "")
