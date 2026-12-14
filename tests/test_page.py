from datetime import datetime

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
