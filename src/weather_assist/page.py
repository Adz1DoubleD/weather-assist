"""The work weather as part of a web page, so every site shows it the same way.

weather_html() gives the cards for one day; STYLE is the CSS only these cards
need. The host page supplies the rest of its look (.card, .note, .muted, tables,
headings and buttons) and these colours as CSS variables: --good, --warn,
--danger, --muted and --line."""

import base64
import html
from typing import TYPE_CHECKING

from weather_assist import FOG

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
                else (
                    "The buoy's forecast doesn't reach "
                    + ("tomorrow" if tomorrow or report.day == 1 else "that day")
                    + " yet. WindQuest's waves are under Wind."
                    if wind is not None and wind.waves
                    else "No wave forecast for "
                    + ("tomorrow" if tomorrow or report.day == 1 else "that day")
                    + " yet."
                )
                if (tomorrow or report.day) and not sea.forecast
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
        waves = (
            {w.time: w for w in wind.waves} if sea is None or not sea.forecast else {}
        )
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
