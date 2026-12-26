from datetime import UTC, datetime

import pytest
from freezegun import freeze_time

import weather_assist as wa


def at(hour, minute=0):
    return datetime(2026, 12, 14, hour, minute)


def report(**changes):
    sea = wa.Sea(
        available=True,
        now=wa.SeaReading(at(9, 30), 1.234, "SW", "yellow"),
        forecast=[wa.SeaReading(at(12), 0.8, "W", "green")],
        chart=b"png",
    )
    forecast = wa.Forecast(
        available=True,
        location="Site",
        hours=[wa.WindHour(at(12), 9.5, 12.25, "S<W>", "red")],
        lightning=[wa.Lightning(at(13), at(15), "amber")],
        tides=[
            wa.Tide(at(6, 5), "High", 4.21, "Ramsgate", 0.3),
            wa.Tide(at(12, 20), "Low", 0.9, "Ramsgate", 0.1),
        ],
    )
    values = {"tomorrow": False, "sea": sea, "forecast": forecast, **changes}
    return wa.Weather(**values)


def test_the_page_shows_every_part():
    page = wa.weather_html(report(), cefas_url="https://cefas.test/?a=1&b=2")

    assert (
        "<div class='card note alert yellow'><b>Lightning risk</b><br>Amber: 13:00–15:00</div>"
        in page
    )
    assert "<b>Now</b> <span class='level yellow'>1.23 m</span> SW · " in page
    assert "href='https://cefas.test/?a=1&amp;b=2'" in page
    assert (
        "<td>12:00</td><td><span class='level green'>0.80 m</span></td><td>W</td>"
        in page
    )
    assert "src='data:image/png;base64,cG5n'" in page
    assert "9.5 m/s</span></td><td>12.2 m/s</td><td>S&lt;W&gt;</td>" in page
    assert "<h2>Tides · Ramsgate</h2>" in page
    assert "4.2 m <span class='muted'>· surge +0.3 m</span>" in page
    assert "0.9 m</li>" in page
    assert page.endswith("<span class='level red'>Over the limit</span></p>")


def test_nothing_set_up_shows_nothing_and_outages_are_explained():
    assert wa.weather_html(report(sea=None, forecast=None)) == ""

    page = wa.weather_html(
        report(
            sea=wa.Sea(available=False),
            forecast=wa.Forecast(available=False),
        ),
        tomorrow=True,
    )

    assert "The wave buoy isn't answering right now." in page
    assert "WindQuest isn't answering right now." in page
    assert "class='key'" not in page and "Lightning" not in page


@pytest.mark.parametrize(
    ("day", "message"),
    [
        (1, "No wave forecast for tomorrow yet."),
        (4, "No wave forecast for that day yet."),
    ],
)
def test_a_later_day_without_buoy_figures_says_so(day, message):
    page = wa.weather_html(
        report(
            tomorrow=day == 1,
            day=day,
            sea=wa.Sea(available=True),
            forecast=None,
        )
    )

    assert message in page


def test_past_the_buoys_forecast_the_sea_state_is_windquests():
    page = wa.weather_html(
        report(
            day=5,
            sea=wa.Sea(available=True),
            forecast=wa.Forecast(
                available=True,
                hours=[wa.WindHour(at(9), 9.5, 12.25, "S", "green")],
                waves=[wa.SeaReading(at(9), 1.3, None, "yellow")],
            ),
        ),
        cefas_url="https://cefas.test/",
    )

    assert (
        "<tr><th>Time</th><th>Waves</th></tr><tr><td>09:00</td>"
        "<td><span class='level yellow'>1.3 m</span></td></tr>" in page
    )
    assert "The buoy's forecast doesn't reach this far yet." in page
    assert "Cefas buoy" not in page and "View on Cefas" not in page


def test_the_buoy_and_its_chart_are_for_today_only():
    today = wa.weather_html(report(), cefas_url="https://cefas.test/")
    later = wa.weather_html(
        report(day=2, tomorrow=False), cefas_url="https://cefas.test/"
    )

    assert today.index("<h2>Sea state</h2>") < today.index("<h2>Cefas buoy</h2>")
    assert "View on Cefas" in today and "data:image/png" in today
    assert "<h2>Cefas buoy</h2>" not in later and "data:image/png" not in later
    assert "<span class='level green'>0.80 m</span>" in later


def test_red_lightning_makes_the_alert_red_and_the_style_covers_it():
    page = wa.weather_html(
        report(
            forecast=wa.Forecast(
                available=True, lightning=[wa.Lightning(at(13), at(13), "red")]
            )
        )
    )

    assert "alert red'><b>Lightning risk</b><br>Red: 13:00</div>" in page
    for rule in (".level.red::before", ".alert.red", ".weather img", ".key"):
        assert rule in wa.STYLE


def test_icing_and_fog_get_their_own_alerts():
    page = wa.weather_html(
        report(
            forecast=wa.Forecast(
                available=True,
                turbine_icing=[wa.Lightning(at(6), at(8), "yellow")],
                ground_icing=[wa.Lightning(at(7), at(7), "red")],
                fog=[
                    wa.Lightning(at(9), at(10), "yellow"),
                    wa.Lightning(at(11), at(11), "red"),
                ],
            )
        )
    )

    assert "alert yellow'><b>Turbine icing risk</b><br>Yellow: 06:00–08:00" in page
    assert "alert red'><b>Ground icing risk</b><br>Red: 07:00</div>" in page
    assert (
        "alert red'><b>Poor visibility</b><br>Under 1 km: 09:00–10:00"
        "<br>Under 200 m: 11:00</div>" in page
    )
    assert "Lightning risk" not in page


def test_hub_wind_daylight_and_waves_without_a_buoy():
    hour = wa.WindHour(at(12), 9.5, 12.25, "SW", "green", 11.0, 15.5)
    page = wa.weather_html(
        report(
            sea=None,
            forecast=wa.Forecast(
                available=True,
                hours=[hour],
                waves=[wa.SeaReading(at(12), 1.2, None, "yellow")],
                hub_height=90,
                sunrise="07:54",
                sunset="15:45",
            ),
        )
    )

    assert "<p class='muted'>Daylight 07:54–15:45</p>" in page
    assert "<th>Gust</th><th>At 90 m</th><th>From</th>" in page
    assert "<td>11.0 / 15.5 m/s</td><td>SW</td>" in page
    assert (
        "<h2>Sea state</h2><div class='card weather'><div class='table'><table>"
        "<tr><th>Time</th><th>Waves</th></tr><tr><td>12:00</td>"
        "<td><span class='level yellow'>1.2 m</span></td></tr>" in page
    )
    assert "Cefas" not in page
    assert "At hub height: wind / gust." in page


def test_with_a_buoy_the_wind_table_leaves_waves_to_the_sea_card():
    hour = wa.WindHour(at(12), 9.5, 12.25, "SW", "green")
    page = wa.weather_html(
        report(
            forecast=wa.Forecast(
                available=True,
                hours=[hour],
                waves=[wa.SeaReading(at(12), 1.2, None, "yellow")],
            )
        )
    )

    assert "<th>Gust</th><th>From</th>" in page
    assert "Daylight" not in page and "At hub" not in page


def test_the_sea_card_puts_windquest_waves_beside_cefas():
    sea = wa.Sea(
        available=True,
        forecast=[
            wa.SeaReading(at(12), 2.04, "W", "red"),
            wa.SeaReading(at(15), 2.43, "W", "red"),
        ],
    )
    page = wa.weather_html(
        report(
            sea=sea,
            forecast=wa.Forecast(
                available=True, waves=[wa.SeaReading(at(12), 1.4, None, "red")]
            ),
        )
    )

    assert "<th>Time</th><th>WindQuest</th><th>Cefas</th><th>From</th>" in page
    assert (
        "<td>12:00</td><td><span class='level red'>1.4 m</span></td>"
        "<td><span class='level red'>2.04 m</span></td><td>W</td>" in page
    )
    assert (
        "<td>15:00</td><td></td><td><span class='level red'>2.43 m</span></td>"
        "<td>W</td>" in page
    )
    assert "WindQuest is the forecast for your site; Cefas is the buoy's." in page


def test_the_buoys_latest_reading_fills_the_hour_before_its_forecast():
    sea = wa.Sea(
        available=True,
        now=wa.SeaReading(at(13, 30), 1.1, "S", "yellow"),
        forecast=[wa.SeaReading(at(15), 1.14, "S", "yellow")],
    )
    page = wa.weather_html(
        report(
            sea=sea,
            forecast=wa.Forecast(
                available=True,
                waves=[
                    wa.SeaReading(at(14), 0.9, None, "green"),
                    wa.SeaReading(at(15), 0.9, None, "green"),
                ],
            ),
        )
    )

    assert (
        "<td>14:00</td><td><span class='level green'>0.9 m</span></td>"
        "<td><span class='level yellow'>1.10 m</span></td><td>S</td>" in page
    )
    assert "Cefas is the buoy's, and at 14:00 its latest reading." in page


@pytest.mark.parametrize(
    ("asked", "day"),
    [
        (None, 0),
        ("", 0),
        ("tomorrow", 1),
        ("1", 1),
        ("6", 6),
        ("7", 0),
        ("x", 0),
        ("\u00b2", 0),
    ],
)
def test_day_from_reads_the_days_buttons_link_to(asked, day):
    assert wa.day_from(asked) == day


def test_each_day_this_week_gets_a_button_and_a_title(monkeypatch):
    monkeypatch.setattr(wa.SETTINGS, "timezone", "UTC")
    with freeze_time("2026-12-17 10:00:00"):
        buttons = wa.day_buttons(3, "/weather?where=work")
        plain = wa.day_buttons(0, "/weather")
        titles = [wa.day_title(d) for d in (0, 1, 3)]

    assert buttons.startswith(
        "<nav class='chips' aria-label='Day'>"
        "<a class='chip' href='/weather?where=work'>Today</a>"
        "<a class='chip' href='/weather?where=work&amp;day=tomorrow'>Tomorrow</a>"
        "<a class='chip' href='/weather?where=work&amp;day=2'>Sat</a>"
        "<a class='chip on' href='/weather?where=work&amp;day=3' "
        "aria-current=page>Sun</a>"
    )
    assert buttons.endswith(">Wed</a></nav>")
    assert "<a class='chip on' href='/weather' aria-current=page>Today</a>" in plain
    assert "href='/weather?day=tomorrow'" in plain
    assert titles == ["today", "tomorrow", "on Sunday"]


def test_the_tile_counts_the_alerts_still_to_come_today(monkeypatch):
    def utc(hour):
        return at(hour).replace(tzinfo=UTC)

    monkeypatch.setattr(wa.SETTINGS, "timezone", "UTC")
    monkeypatch.setitem(
        wa.LATEST,
        "today",
        wa.Forecast(
            available=True,
            lightning=[wa.Lightning(utc(13), utc(15), "amber")],
            fog=[wa.Lightning(utc(6), utc(8), "yellow")],
            ground_icing=[wa.Lightning(utc(18), utc(19), "red")],
        ),
    )
    with freeze_time("2026-12-14 14:20:00"):
        tile = wa.weather_tile()
    with freeze_time("2026-12-15 09:00:00"):
        tomorrow = wa.weather_tile("/w")

    assert tile == {
        "title": "Weather Assist",
        "sub": "Sea state, wind and tides",
        "href": "/weather-assist",
        "note": "2 alerts",
    }
    assert (tomorrow["href"], tomorrow["note"]) == ("/w", "")


def test_without_windquest_waves_the_sea_card_is_as_before():
    page = wa.weather_html(report())

    assert "<th>Time</th><th>Waves</th><th>From</th>" in page
    assert "<th>WindQuest</th>" not in page
