from datetime import date, datetime
from zoneinfo import ZoneInfo

import pytest
from freezegun import freeze_time

import weather_assist as wa
from weather_assist import outlook as wo

UK = ZoneInfo("Europe/London")


def at(day, hour):
    return datetime(2026, 12, day, hour, tzinfo=UK)


@pytest.fixture
def sources(monkeypatch):
    monkeypatch.setattr(wa.SETTINGS, "windquest_api_key", "k")
    monkeypatch.setattr(wa.SETTINGS, "windquest_api_token", "t")
    monkeypatch.setattr(wa.SETTINGS, "cefas_buoy", "B")
    monkeypatch.setattr(wa.SETTINGS, "timezone", "Europe/London")
    asked = {}

    def _set(forecast, sea):
        async def fake_forecast(hours):
            asked["forecast"] = hours
            return forecast

        async def fake_sea(hours, chart=True):
            asked["sea"] = (hours, chart)
            return sea

        monkeypatch.setattr(wo, "_get_forecast", fake_forecast)
        monkeypatch.setattr(wo, "_get_sea", fake_sea)

    _set.asked = asked
    return _set


@pytest.mark.asyncio
async def test_each_day_has_its_highest_figures_in_working_hours(sources):
    forecast = wa.Forecast(
        available=True,
        hours=[
            wa.WindHour(at(17, 10), 9.0, 12.0, "S", "green", 11.0, 14.0),
            wa.WindHour(at(17, 14), 13.0, 16.0, "S", "yellow", 15.0, 19.0),
            wa.WindHour(at(17, 22), 20.0, 25.0, "S", "red", 24.0, 30.0),
            wa.WindHour(at(19, 6), 8.0, 10.0, "W", "green"),
        ],
        lightning=[wa.Lightning(at(17, 20), at(18, 7), "amber")],
        fog=[
            wa.Lightning(at(19, 6), at(19, 7), "yellow"),
            wa.Lightning(at(19, 9), at(19, 9), "red"),
        ],
        hub_height=90,
        waves=[
            wa.SeaReading(at(17, 12), 1.2, None, "yellow"),
            wa.SeaReading(at(17, 13), 0.9, None, "green"),
        ],
    )
    sea = wa.Sea(
        available=True,
        forecast=[
            wa.SeaReading(at(17, 11), 1.8, "S", "red"),
            wa.SeaReading(at(18, 9), 0.7, "W", "green"),
        ],
    )
    sources(forecast, sea)
    with freeze_time("2026-12-17 09:30:00"):
        outlook = await wa.get_outlook()

    assert sources.asked == {"forecast": 168, "sea": (168, False)}
    assert (outlook.hub_height, outlook.windquest, outlook.cefas) == (90, True, True)
    assert [d.day for d in outlook.days] == [
        date(2026, 12, 17),
        date(2026, 12, 18),
        date(2026, 12, 19),
    ]
    today, tomorrow, saturday = outlook.days
    assert (today.wind, today.gust, today.level) == (13.0, 16.0, "yellow")
    assert (today.hub_speed, today.hub_gust) == (15.0, 19.0)
    assert (today.waves.height, today.cefas.height) == (1.2, 1.8)
    assert today.risks == {}
    assert tomorrow.wind is None and tomorrow.cefas.height == 0.7
    assert tomorrow.risks == {"lightning": "amber"}
    assert saturday.risks == {"fog": "red"}
    assert saturday.hub_speed is None and saturday.waves is None


@pytest.mark.asyncio
async def test_nothing_set_up_or_answering(sources, monkeypatch):
    sources(wa.Forecast(available=False), wa.Sea(available=False))
    outlook = await wa.get_outlook()
    assert (outlook.days, outlook.windquest, outlook.cefas) == ([], False, False)

    monkeypatch.setattr(wa.SETTINGS, "windquest_api_key", None)
    monkeypatch.setattr(wa.SETTINGS, "cefas_buoy", None)
    outlook = await wa.get_outlook()
    assert (outlook.windquest, outlook.cefas) == (None, None)
    assert wa.outlook_html(outlook) == ""


def test_the_week_page_has_alerts_by_day_and_a_row_a_day():
    outlook = wa.Outlook(
        [
            wa.OutlookDay(
                date(2026, 12, 17),
                13.0,
                16.0,
                "yellow",
                15.0,
                19.0,
                wa.SeaReading(at(17, 12), 1.2, None, "yellow"),
                wa.SeaReading(at(17, 11), 1.84, "S", "red"),
            ),
            wa.OutlookDay(
                date(2026, 12, 19),
                8.0,
                10.0,
                "green",
                risks={"lightning": "amber", "fog": "red"},
            ),
            wa.OutlookDay(date(2026, 12, 20), risks={"fog": "yellow"}),
        ],
        hub_height=90,
        windquest=True,
        cefas=True,
    )
    page = wa.outlook_html(outlook)

    assert "alert yellow'><b>Lightning risk</b><br>Sat 19: Amber</div>" in page
    assert (
        "alert red'><b>Poor visibility</b><br>Sat 19: Under 200 m"
        "<br>Sun 20: Under 1 km</div>" in page
    )
    assert (
        "<tr><th>Day</th><th>Wind</th><th>Gust</th><th>At 90 m</th>"
        "<th>Cefas</th><th>WindQuest</th></tr>" in page
    )
    assert (
        "<tr><td>Thu 17</td><td><span class='level yellow'>13.0</span></td>"
        "<td>16.0</td><td>15.0 / 19.0</td>"
        "<td><span class='level red'>1.84</span></td>"
        "<td><span class='level yellow'>1.2</span></td></tr>" in page
    )
    assert (
        "<tr><td>Sun 20</td><td></td><td></td><td></td><td></td><td></td></tr>" in page
    )
    assert "from 06:00 to 18:00, today from now on." in page
    assert page.endswith("Over the limit</span></p>")


def test_the_week_page_explains_outages():
    page = wa.outlook_html(wa.Outlook([], windquest=False, cefas=None))

    assert "WindQuest isn't answering right now." in page
    assert "<table>" not in page and "No forecast" not in page

    page = wa.outlook_html(wa.Outlook([], windquest=True, cefas=None))
    assert "No forecast for the week right now." in page
