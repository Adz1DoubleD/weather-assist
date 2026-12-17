"""The work weather as plain data."""

from dataclasses import dataclass, field
from datetime import datetime


@dataclass
class SeaReading:
    """One wave reading or forecast hour. height is the significant wave height in
    metres; level is "green", "yellow" or "red" against the wave limits."""

    time: datetime
    height: float
    heading: str | None
    level: str


@dataclass
class Sea:
    """The CEFAS buoy: its latest reading (today only) and the forecast hours.
    available is False when CEFAS didn't answer."""

    available: bool
    now: SeaReading | None = None
    forecast: list[SeaReading] = field(default_factory=list)
    chart: bytes | None = None


@dataclass
class WindHour:
    """One forecast hour. Speeds are in m/s; level is "green", "yellow" or "red"
    against the wind limits. hub_speed and hub_gust are at the hub height on your
    WindQuest account, or None when WindQuest doesn't give them."""

    time: datetime
    speed: float
    gust: float
    direction: str
    level: str
    hub_speed: float | None = None
    hub_gust: float | None = None


@dataclass
class Lightning:
    """A run of hours with a risk, such as lightning or icing, at its highest
    level: "yellow", "amber" or "red". For fog, "yellow" is visibility under 1 km
    and "red" under the visibility limit on your WindQuest account."""

    start: datetime
    end: datetime
    level: str


@dataclass
class Tide:
    """A high or low water. kind is "High" or "Low"; height is in metres above
    Chart Datum; station is the tide station it's for, such as "Ramsgate".
    surge is the forecast storm surge at the wind location around that time, in
    metres (None when it isn't known)."""

    time: datetime
    kind: str
    height: float
    station: str = ""
    surge: float | None = None


@dataclass
class WaterLevel:
    """The forecast water level for one hour, in metres above mean sea level:
    the tide plus the surge, with the surge also on its own."""

    time: datetime
    level: float
    surge: float


@dataclass
class WaterPoint:
    """A WindQuest location with its hourly water levels."""

    name: str
    latitude: float
    longitude: float
    levels: list[WaterLevel] = field(default_factory=list)


@dataclass
class Forecast:
    """WindQuest for one location: wind by hour, lightning, icing and fog risk,
    the tides, the hub height in metres and that day's sunrise and sunset (like
    "07:54"). waves is WindQuest's wave forecast for the same hours plus one more,
    so it covers the CEFAS forecast hours too. available is False when WindQuest
    didn't answer."""

    available: bool
    location: str = ""
    hours: list[WindHour] = field(default_factory=list)
    lightning: list[Lightning] = field(default_factory=list)
    tides: list[Tide] = field(default_factory=list)
    turbine_icing: list[Lightning] = field(default_factory=list)
    ground_icing: list[Lightning] = field(default_factory=list)
    fog: list[Lightning] = field(default_factory=list)
    hub_height: int | None = None
    sunrise: str | None = None
    sunset: str | None = None
    waves: list[SeaReading] = field(default_factory=list)


@dataclass
class Weather:
    """One day's work weather. day is how many days from today, and tomorrow is
    whether that's 1. sea is None when no buoy is set up and forecast is None
    when WindQuest isn't."""

    tomorrow: bool
    sea: Sea | None
    forecast: Forecast | None
    day: int = 0
