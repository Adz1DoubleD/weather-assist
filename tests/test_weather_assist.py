import asyncio

import pytest
from freezegun import freeze_time

import weather_assist as wq

FROZEN = "2026-10-22 18:00:00"


def wqf(times, speeds, gusts, dirs, lightning):
    return {
        "ValidTime": ",".join(times),
        "WindSpeed_ms": ",".join(str(s) for s in speeds),
        "GustSpeed_ms": ",".join(str(g) for g in gusts),
        "WindDirection": ",".join(dirs),
        "LightningRisk": ",".join(lightning),
    }


def loc(name, forecast, main="0"):
    return {
        "Location": {"Name": name, "MainLocation": main},
        "WindQuestForecast": forecast,
    }


def tide(valid_utc, height, kind):
    return {"Tides": {"ValidDate": valid_utc, "Height": str(height), "EventType": kind}}


def payload(forecasts, tides=None):
    return {
        "MetaData": [{"Tides": {"TidalID": "0102", "LocationName": "Ramsgate"}}],
        "Forecast": forecasts,
        "TidalForecast": tides or [],
    }


def hours_today(*hh):
    return [f"2026-10-22 {h:02d}:00" for h in hh]


@pytest.fixture(autouse=True)
def fresh_limits(monkeypatch):
    monkeypatch.setattr(wq, "LIMITS", dict(wq.LIMITS))
    monkeypatch.setattr(wq, "FOG", list(wq.FOG))
    wq.SHARED.clear()


@pytest.fixture
def set_payload(monkeypatch):
    monkeypatch.setattr(wq.SETTINGS, "windquest_api_key", "k")
    monkeypatch.setattr(wq.SETTINGS, "windquest_api_token", "t")

    def _set(data):
        async def fake_fetch(*a, **k):
            return data

        monkeypatch.setattr(wq, "fetch", fake_fetch)

    return _set


def clock(items):
    return [f"{x.time:%H:%M}" for x in items]


async def test_wind_today_skips_past_hours_and_stops_at_hours(set_payload):
    times = hours_today(17, 18, 19, 20, 21, 22, 23)
    f = wqf(times, [10] * 7, [12] * 7, ["SW"] * 7, ["Green"] * 7)
    set_payload(payload([loc("Site 1", f)]))
    with freeze_time(FROZEN):
        forecast = await wq._get_forecast(hours=3)

    assert forecast.available and forecast.location == "Site 1"
    assert clock(forecast.hours) == ["19:00", "20:00", "21:00"]
    assert forecast.hours[0] == wq.WindHour(
        forecast.hours[0].time, 10.0, 12.0, "SW", "green"
    )
    assert forecast.hours[0].time.tzinfo is not None


@pytest.mark.parametrize(
    ("speed", "level"), [(11.9, "green"), (12, "yellow"), (15, "yellow"), (15.1, "red")]
)
async def test_wind_levels_follow_the_limits(set_payload, speed, level):
    f = wqf(hours_today(19), [speed], [speed], ["SW"], ["Green"])
    set_payload(payload([loc("Site 1", f)]))
    with freeze_time(FROZEN):
        forecast = await wq._get_forecast()

    assert forecast.hours[0].level == level


async def test_the_limits_come_from_the_windquest_account(set_payload):
    f = wqf(hours_today(19), [10], [12], ["SW"], ["Green"])
    f["SignificantWaveHeight"] = "1.0"
    f["Visibility"] = "0.4"
    data = payload([loc("Site 1", f)])
    data["MetaData"][0]["WeatherWarningLimits"] = {
        "WindLimitsAmber": "9",
        "WindLimitsRed": "11",
        "SigWaveLimitsAmber": "0.5",
        "SigWaveLimitsRed": "0.9",
        "VisibilityLimitsAmber": None,
        "VisibilityLimitsRed": "0.5",
    }
    set_payload(data)
    with freeze_time(FROZEN):
        forecast = await wq._get_forecast()

    assert wq.LIMITS == {"wind": (9.0, 11.0), "wave": (0.5, 0.9)}
    assert wq.FOG == [1.0, 0.5]
    assert forecast.hours[0].level == "yellow"
    assert forecast.waves[0].level == "red"
    assert forecast.fog[0].level == "red"

    wq.SHARED.clear()
    set_payload(payload([loc("Site 1", f)]))
    with freeze_time(FROZEN):
        await wq._get_forecast()

    assert wq.LIMITS == wq.DEFAULT_LIMITS
    assert wq.FOG == [1.0, 0.2]


async def test_wind_tomorrow_is_three_hourly_from_six(set_payload):
    times = [f"2026-10-23 {h:02d}:00" for h in (5, 6, 7, 8, 9, 12, 15)]
    f = wqf(times, [10] * 7, [12] * 7, ["SW"] * 7, ["Green"] * 7)
    set_payload(payload([loc("Site 1", f)]))
    with freeze_time(FROZEN):
        forecast = await wq._get_forecast(day=1)

    assert clock(forecast.hours) == ["06:00", "09:00", "12:00", "15:00"]


async def test_no_lightning_when_all_green(set_payload):
    f = wqf(hours_today(19, 20), [10, 10], [12, 12], ["SW", "SW"], ["Green", "Green"])
    set_payload(payload([loc("Site 1", f)]))
    with freeze_time(FROZEN):
        forecast = await wq._get_forecast()

    assert forecast.lightning == []


async def test_lightning_runs_keep_their_peak_level(set_payload):
    times = hours_today(19, 20, 21, 22, 23) + ["2026-10-23 00:00"]
    f = wqf(
        times,
        [10] * 6,
        [12] * 6,
        ["SW"] * 6,
        ["Yellow", "Amber", "Green", "Red", "Red", "Green"],
    )
    set_payload(payload([loc("Site 1", f)]))
    with freeze_time(FROZEN):
        forecast = await wq._get_forecast()

    assert [
        (f"{x.start:%H:%M}", f"{x.end:%H:%M}", x.level) for x in forecast.lightning
    ] == [
        ("19:00", "20:00", "amber"),
        ("22:00", "23:00", "red"),
    ]


async def test_a_lightning_run_open_at_the_last_hour_is_kept(set_payload):
    f = wqf(
        hours_today(19, 20, 21),
        [10] * 3,
        [12] * 3,
        ["SW"] * 3,
        ["Green", "Yellow", "Yellow"],
    )
    set_payload(payload([loc("Site 1", f)]))
    with freeze_time(FROZEN):
        forecast = await wq._get_forecast(hours=3)

    assert [(f"{x.start:%H:%M}", f"{x.end:%H:%M}") for x in forecast.lightning] == [
        ("20:00", "21:00")
    ]


async def test_today_has_the_next_high_and_low_water_in_order(set_payload):
    f = wqf(hours_today(19), [10], [12], ["SW"], ["Green"])
    tides = [
        tide("2026-10-22 13:57:00", "1.47", "LowWater"),
        tide("2026-10-22 20:05:00", "4.14", "HighWater"),
        tide("2026-10-23 02:30:00", "1.62", "LowWater"),
    ]
    set_payload(payload([loc("Site 1", f)], tides))
    with freeze_time(FROZEN):
        forecast = await wq._get_forecast()

    assert [(f"{t.time:%H:%M}", t.kind, t.height) for t in forecast.tides] == [
        ("21:05", "High", 4.1),
        ("03:30", "Low", 1.6),
    ]


async def test_tomorrow_has_that_days_tides_only(set_payload):
    f = wqf(["2026-10-23 06:00"], [10], [12], ["SW"], ["Green"])
    tides = [
        tide("2026-10-22 20:05:00", "4.14", "HighWater"),
        tide("2026-10-23 07:15:00", "4.01", "HighWater"),
        tide("2026-10-23 13:57:00", "1.47", "LowWater"),
    ]
    set_payload(payload([loc("Site 1", f)], tides))
    with freeze_time(FROZEN):
        forecast = await wq._get_forecast(day=1)

    assert clock(forecast.tides) == ["08:15", "14:57"]


async def test_a_named_location_wins_then_the_main_one(set_payload):
    f = wqf(hours_today(19), [10], [12], ["SW"], ["Green"])
    set_payload(payload([loc("Main Site", f, main="1"), loc("Site 1", f)]))
    with freeze_time(FROZEN):
        named = await wq._get_forecast(location="Site 1")
        missing = await wq._get_forecast(location="DOESNOTEXIST")

    assert named.location == "Site 1"
    assert missing.location == "Main Site"


@pytest.mark.parametrize("data", [{"error": True}, payload([])])
async def test_wind_is_unavailable_when_windquest_fails(set_payload, data):
    set_payload(data)
    with freeze_time(FROZEN):
        forecast = await wq._get_forecast()

    assert forecast == wq.Forecast(available=False, location="")


@pytest.mark.parametrize(
    "buoy, key, token, enabled",
    [
        (None, None, None, False),
        ("BUOY1", None, None, True),
        (None, "k", None, False),
        (None, "k", "t", True),
    ],
)
def test_weather_enabled_only_when_configured(monkeypatch, buoy, key, token, enabled):
    monkeypatch.setattr(wq.SETTINGS, "cefas_buoy", buoy)
    monkeypatch.setattr(wq.SETTINGS, "windquest_api_key", key)
    monkeypatch.setattr(wq.SETTINGS, "windquest_api_token", token)

    assert wq.is_enabled() is enabled


async def test_nothing_is_fetched_for_what_is_not_set_up(monkeypatch):
    async def must_not_fetch(*a, **k):
        raise AssertionError("nothing is set up, must not fetch")

    for name in ("cefas_buoy", "windquest_api_key", "windquest_api_token"):
        monkeypatch.setattr(wq.SETTINGS, name, None)
    monkeypatch.setattr(wq, "fetch", must_not_fetch)

    assert await wq.get_weather() == wq.Weather(None, None)


BUOY = {
    "value": [
        {
            "timestamp": "2026-10-22T17:30:00Z",
            "isForecast": False,
            "results": [
                {"identifier": "Hm0", "value": "0.5"},
                {"identifier": "W_PDIR", "value": "225"},
            ],
        },
        {
            "timestamp": "2026-10-22T20:00:00Z",
            "isForecast": True,
            "results": [{"identifier": "Hm0", "value": "1.4"}],
        },
        {
            "timestamp": "2026-10-23T06:00:00Z",
            "isForecast": True,
            "results": [{"identifier": "Hm0", "value": "0.9"}],
        },
        {
            "timestamp": "2026-10-23T07:00:00Z",
            "isForecast": True,
            "results": [{"identifier": "Hm0", "value": "1.0"}],
        },
    ]
}


@pytest.fixture
def buoy(monkeypatch):
    monkeypatch.setattr(wq.SETTINGS, "cefas_buoy", "BUOY1")
    monkeypatch.setattr(wq.SETTINGS, "timezone", "UTC")
    urls = []

    async def fake_fetch(url, **k):
        urls.append(url)
        return BUOY

    async def fake_bytes(*a, **k):
        return b"png"

    monkeypatch.setattr(wq, "fetch", fake_fetch)
    monkeypatch.setattr(wq, "_fetch_bytes", fake_bytes)
    return urls


async def test_the_sea_has_the_latest_reading_and_the_forecast(buoy):
    with freeze_time(FROZEN):
        sea = await wq._get_sea()

    assert "BUOY1" in buoy[0]
    assert sea.available and sea.chart == b"png"
    assert (
        f"{sea.now.time:%H:%M}",
        sea.now.height,
        sea.now.heading,
        sea.now.level,
    ) == (
        "17:30",
        0.5,
        "SW",
        "green",
    )
    assert [
        (f"{x.time:%H:%M}", x.height, x.heading, x.level) for x in sea.forecast
    ] == [
        ("20:00", 1.4, None, "yellow"),
        ("06:00", 0.9, None, "green"),
        ("07:00", 1.0, None, "green"),
    ]


async def test_tomorrows_sea_is_three_hourly_with_no_reading_and_no_chart(buoy):
    with freeze_time(FROZEN):
        sea = await wq._get_sea(day=1, chart=False)

    assert sea.now is None and sea.chart is None
    assert clock(sea.forecast) == ["06:00"]


async def test_the_sea_is_unavailable_when_cefas_fails(monkeypatch):
    monkeypatch.setattr(wq.SETTINGS, "cefas_buoy", "BUOY1")

    async def failing(*a, **k):
        return {"error": True, "status": 500}

    monkeypatch.setattr(wq, "fetch", failing)

    assert await wq._get_sea(chart=False) == wq.Sea(available=False)


async def test_get_weather_brings_both_together(monkeypatch, buoy):
    monkeypatch.setattr(wq.SETTINGS, "windquest_api_key", "k")
    monkeypatch.setattr(wq.SETTINGS, "windquest_api_token", "t")
    wind = payload([loc("Site 1", wqf(hours_today(19), [10], [12], ["SW"], ["Green"]))])

    async def either(url, **k):
        return BUOY if "cefas" in url else wind

    monkeypatch.setattr(wq, "fetch", either)
    with freeze_time(FROZEN):
        weather = await wq.get_weather(chart=False)

    assert weather.day == 0
    assert weather.sea is not None and weather.sea.now is not None
    assert weather.forecast is not None and clock(weather.forecast.hours) == ["19:00"]


def test_setup_reads_prefixed_environment_variables_then_options(monkeypatch):
    for name in ("cefas_buoy", "windquest_api_key", "windquest_location", "timezone"):
        monkeypatch.setattr(wq.SETTINGS, name, None)
    monkeypatch.setenv("MYAPP_CEFAS_BUOY", " B1 ")
    monkeypatch.setenv("MYAPP_WINDQUEST_API_KEY", "key")
    monkeypatch.setenv("WINDQUEST_LOCATION", "ignored without the prefix")

    wq.setup("MYAPP_", timezone="UTC")

    assert wq.SETTINGS.cefas_buoy == "B1"
    assert wq.SETTINGS.windquest_api_key == "key"
    assert wq.SETTINGS.windquest_location is None
    assert wq.SETTINGS.timezone == "UTC"
    assert wq.is_enabled()
    assert wq.cefas_page_url() == "https://wavenet.cefas.co.uk/details/B1/INT"


def test_setup_refuses_unknown_settings():
    with pytest.raises(TypeError, match="Unknown weather settings"):
        wq.setup(colour="blue")


def test_nothing_is_enabled_without_settings(monkeypatch):
    monkeypatch.setattr(wq.SETTINGS, "cefas_buoy", None)
    monkeypatch.setattr(wq.SETTINGS, "windquest_api_key", None)

    assert not wq.is_enabled()
    assert wq.cefas_page_url() is None


async def test_get_tides_gives_every_high_and_low_in_local_time(set_payload):
    set_payload(
        payload(
            [],
            [
                tide("2026-10-22 20:05:00", "4.14", "HighWater"),
                tide("2026-10-22 13:57:00", "1.47", "LowWater"),
                tide("bad date", "1", "LowWater"),
            ],
        )
    )

    tides = await wq.get_tides()

    assert [(f"{t.time:%Y-%m-%d %H:%M}", t.kind, t.height) for t in tides] == [
        ("2026-10-22 14:57", "Low", 1.47),
        ("2026-10-22 21:05", "High", 4.14),
    ]
    assert tides[0].time.tzinfo is not None
    assert {t.station for t in tides} == {"Ramsgate"}


async def test_get_tides_is_empty_without_windquest(monkeypatch, set_payload):
    set_payload({"error": True, "status": 500})
    assert await wq.get_tides() == []

    monkeypatch.setattr(wq.SETTINGS, "windquest_api_key", None)
    assert await wq.get_tides() == []


def with_levels(forecast, levels, surges):
    return {
        **forecast,
        "StillWaterLevel": ",".join(levels),
        "SeaSurge": ",".join(surges),
    }


async def test_each_tide_carries_the_surge_at_that_hour(set_payload):
    f = with_levels(
        wqf(hours_today(19, 20, 21, 22), [10] * 4, [12] * 4, ["SW"] * 4, ["Green"] * 4),
        ["", "1.2", "1.9", "2.4"],
        ["", "0.31", "0.52", "0.61"],
    )
    tides = [
        tide("2026-10-22 19:05:00", "4.14", "HighWater"),
        tide("2026-10-23 05:30:00", "1.62", "LowWater"),
    ]
    set_payload(payload([loc("Site 1", f)], tides))
    with freeze_time(FROZEN):
        forecast = await wq._get_forecast()

    assert [(f"{t.time:%H:%M}", t.kind, t.surge) for t in forecast.tides] == [
        ("20:05", "High", 0.3),
        ("06:30", "Low", None),
    ]


async def test_get_water_levels_gives_each_place_and_its_hours(set_payload):
    f = with_levels(
        wqf(hours_today(19, 20, 21), [10] * 3, [12] * 3, ["SW"] * 3, ["Green"] * 3),
        ["", "-1.174", "0.257"],
        ["", "-0.074", "0.6"],
    )
    place = loc("L11", f)
    place["Location"]["Coordinates"] = {"Latitude": "51.6571", "Longitude": "1.55511"}
    set_payload(payload([place, loc("No position", f)]))

    points = await wq.get_water_levels()

    assert [(p.name, p.latitude, p.longitude) for p in points] == [
        ("L11", 51.6571, 1.55511)
    ]
    assert [(f"{x.time:%H:%M}", x.level, x.surge) for x in points[0].levels] == [
        ("20:00", -1.174, -0.074),
        ("21:00", 0.257, 0.6),
    ]
    assert points[0].levels[0].time.tzinfo is not None


async def test_no_water_levels_without_windquest(monkeypatch, set_payload):
    set_payload({"error": True})
    assert await wq.get_water_levels() == []

    monkeypatch.setattr(wq.SETTINGS, "windquest_api_key", None)
    assert await wq.get_water_levels() == []


async def test_each_hour_has_hub_wind_and_waves_run_an_hour_longer(set_payload):
    f = wqf(hours_today(19, 20, 21), [10] * 3, [12] * 3, ["SW"] * 3, ["Green"] * 3)
    f["WindSpeedHeight_ms"] = "13.04,14.0,15.0"
    f["GustSpeedHeight_ms"] = "17.96,19.0,20.0"
    f["SignificantWaveHeight"] = "0.7,1.6,1.2"
    data = payload([loc("Site 1", f)])
    data["MetaData"][0]["WindHeight"] = "90"
    set_payload(data)
    with freeze_time(FROZEN):
        forecast = await wq._get_forecast(hours=2)

    assert forecast.hub_height == 90
    assert [(h.hub_speed, h.hub_gust) for h in forecast.hours] == [
        (13.0, 18.0),
        (14.0, 19.0),
    ]
    assert [
        (f"{w.time:%H:%M}", w.height, w.heading, w.level) for w in forecast.waves
    ] == [
        ("19:00", 0.7, None, "green"),
        ("20:00", 1.6, None, "red"),
        ("21:00", 1.2, None, "yellow"),
    ]


async def test_without_the_extra_figures_the_hours_are_as_before(set_payload):
    f = wqf(hours_today(19), [10], [12], ["SW"], ["Green"])
    data = payload([loc("Site 1", f)])
    data["MetaData"][0]["WindHeight"] = "90"
    set_payload(data)
    with freeze_time(FROZEN):
        forecast = await wq._get_forecast()

    assert forecast.hours[0] == wq.WindHour(
        forecast.hours[0].time, 10.0, 12.0, "SW", "green"
    )
    assert forecast.hub_height is None and forecast.waves == []
    assert forecast.sunrise is None and forecast.turbine_icing == forecast.fog == []


async def test_icing_and_fog_come_in_runs_like_lightning(set_payload):
    f = wqf(hours_today(19, 20, 21, 22), [10] * 4, [12] * 4, ["SW"] * 4, ["Green"] * 4)
    f["TurbineIcingRisk"] = "Yellow,Amber,Green,Green"
    f["GroundIcingRisk"] = "Green,Green,Green,Red"
    f["Visibility"] = "24,0.8,0.1,5"
    set_payload(payload([loc("Site 1", f)]))
    with freeze_time(FROZEN):
        forecast = await wq._get_forecast()

    def spans(runs):
        return [(f"{x.start:%H:%M}", f"{x.end:%H:%M}", x.level) for x in runs]

    assert spans(forecast.turbine_icing) == [("19:00", "20:00", "amber")]
    assert spans(forecast.ground_icing) == [("22:00", "22:00", "red")]
    assert spans(forecast.fog) == [("20:00", "21:00", "red")]
    assert forecast.lightning == []


@pytest.mark.parametrize(
    ("day", "sunrise", "sunset"),
    [(0, "07:40", "17:50"), (1, "07:42", "17:48"), (2, "07:44", "17:46")],
)
async def test_sunrise_and_sunset_are_for_the_day_shown(
    set_payload, day, sunrise, sunset
):
    times = ["2026-10-22 00:00", *hours_today(19), "2026-10-23 06:00"]
    f = wqf(times, [10] * 3, [12] * 3, ["SW"] * 3, ["Green"] * 3)
    f["DaySummaries"] = {
        "SunRise": "07:40,07:42,07:44",
        "SunSet": "17:50,17:48,17:46",
    }
    set_payload(payload([loc("Site 1", f)]))
    with freeze_time(FROZEN):
        forecast = await wq._get_forecast(day=day)

    assert (forecast.sunrise, forecast.sunset) == (sunrise, sunset)


async def test_a_later_day_has_its_own_hours_tides_and_waves(monkeypatch, buoy):
    monkeypatch.setattr(wq.SETTINGS, "windquest_api_key", "k")
    monkeypatch.setattr(wq.SETTINGS, "windquest_api_token", "t")
    times = [f"2026-10-{d} {h:02d}:00" for d in (23, 25) for h in (6, 9)]
    f = wqf(times, [10, 11, 12, 13], [12] * 4, ["SW"] * 4, ["Green"] * 4)
    tides = [
        tide("2026-10-23 07:15:00", "4.01", "HighWater"),
        tide("2026-10-25 09:40:00", "4.20", "HighWater"),
    ]
    wind = payload([loc("Site 1", f)], tides)
    later = {
        "value": [
            *BUOY["value"],
            {
                "timestamp": "2026-10-25T09:00:00Z",
                "isForecast": True,
                "results": [{"identifier": "Hm0", "value": "1.6"}],
            },
        ]
    }

    async def either(url, **k):
        return later if "cefas" in url else wind

    monkeypatch.setattr(wq, "fetch", either)
    with freeze_time(FROZEN):
        weather = await wq.get_weather(day=3, chart=False)

    assert weather.day == 3
    assert [h.speed for h in weather.forecast.hours] == [12, 13]
    assert clock(weather.forecast.tides) == ["09:40"]
    assert [(x.height, x.level) for x in weather.sea.forecast] == [(1.6, "red")]


@pytest.mark.parametrize(
    "problem,reported",
    [(TimeoutError(), False), (ValueError("our bug"), True)],
    ids=["service-slow", "our-bug"],
)
async def test_a_slow_service_is_a_warning_not_a_sentry_error(
    monkeypatch, caplog, problem, reported
):
    import aiohttp

    sent = []

    class Broken:
        def __init__(self, *args, **kwargs):
            raise problem

    monkeypatch.setattr(aiohttp, "ClientSession", Broken)
    monkeypatch.setattr(wq.http.sentry_sdk, "capture_exception", sent.append)

    found = await wq.fetch("https://wavenet.cefas.co.uk/x")
    raw = await wq._fetch_bytes("https://wavenet.cefas.co.uk/x")

    assert found["error"] is True and raw is None
    assert bool(sent) is reported
    assert ("wavenet.cefas.co.uk didn't answer" in caplog.text) is not reported


async def test_one_bad_hour_is_skipped_not_the_whole_forecast(set_payload):
    hours = hours_today(19, 20, 21)
    set_payload(
        payload(
            [
                {"Location": {"Name": "Broken"}},
                loc(
                    "Site", wqf(hours, [5, "", 7], [8, 9, None], ["N", "E"], ["x"]), "1"
                ),
            ]
        )
    )
    with freeze_time(FROZEN):
        forecast = await wq._get_forecast()

    assert forecast.location == "Site"
    assert [(h.time.hour, h.speed, h.direction) for h in forecast.hours] == [
        (19, 5.0, "N")
    ]


async def test_a_buoy_row_without_a_time_or_direction_is_handled(monkeypatch, buoy):
    rows = [
        {"results": [{"identifier": "Hm0", "value": "0.5"}], "isForecast": True},
        {
            "timestamp": "2026-10-22T20:00:00Z",
            "isForecast": True,
            "results": [
                {"identifier": "Hm0", "value": "0.7"},
                {"identifier": "W_PDIR", "value": "NaN"},
            ],
        },
        "junk",
    ]

    async def fake_fetch(url, **k):
        return {"value": rows, "status": 200}

    monkeypatch.setattr(wq, "fetch", fake_fetch)
    with freeze_time(FROZEN):
        sea = await wq._get_sea()

    assert [(x.time.hour, x.height, x.heading) for x in sea.forecast] == [
        (20, 0.7, None)
    ]


async def test_windquest_is_fetched_once_for_tides_and_water_levels(set_payload):
    calls = []

    async def counted(*a, **k):
        calls.append(1)
        return payload([], [tide("2026-10-22 20:00:00", 4.1, "HighWater")])

    set_payload(None)
    wq.fetch = counted
    tides, levels = await asyncio.gather(wq.get_tides(), wq.get_water_levels())

    assert len(calls) == 1
    assert [t.height for t in tides] == [4.1] and levels == []


async def test_a_failed_windquest_reply_is_not_kept(set_payload):
    set_payload({"error": True})
    assert await wq.get_tides() == []
    set_payload(payload([], [tide("2026-10-22 20:00:00", 4.1, "HighWater")]))
    assert [t.height for t in await wq.get_tides()] == [4.1]


async def test_windquest_hours_are_read_in_windquests_time_zone(
    monkeypatch, set_payload
):
    monkeypatch.setattr(wq.SETTINGS, "timezone", "UTC")
    f = wqf(hours_today(20), [5], [8], ["N"], ["Green"])
    f["StillWaterLevel"] = "1.5"
    f["SeaSurge"] = "0.1"
    data = payload([loc("Site", f, "1")])
    data["MetaData"][0]["Timezone"] = "Europe/London"
    data["Forecast"][0]["Location"]["Coordinates"] = {"Latitude": 1, "Longitude": 2}
    set_payload(data)
    with freeze_time(FROZEN):
        forecast = await wq._get_forecast()
        points = await wq.get_water_levels()

    assert clock(forecast.hours) == ["19:00"]
    assert clock(points[0].levels) == ["19:00"]
