# Changelog

## [3.0.1](https://github.com/Adz1DoubleD/weather-assist/compare/v3.0.0...v3.0.1) (2026-12-26)


### Dependencies

* **deps-dev:** Bump the python group across 1 directory with 2 updates ([#16](https://github.com/Adz1DoubleD/weather-assist/issues/16)) ([2208568](https://github.com/Adz1DoubleD/weather-assist/commit/22085684b38c80da4c4765f3ab0e6314ca619cae))

## [3.0.0](https://github.com/Adz1DoubleD/weather-assist/compare/v2.2.2...v3.0.0) (2026-12-26)


### ⚠ BREAKING CHANGES

* the tomorrow argument and the Weather.tomorrow field are gone; pass day=1 and read weather.day instead.

### Features

* day replaces the tomorrow option, and WindQuest hours follow WindQuest's time zone ([#19](https://github.com/Adz1DoubleD/weather-assist/issues/19)) ([2c9d035](https://github.com/Adz1DoubleD/weather-assist/commit/2c9d03569852a333c33f6250a16d6dafc742428f)), refs [#15](https://github.com/Adz1DoubleD/weather-assist/issues/15)

## [2.2.2](https://github.com/Adz1DoubleD/weather-assist/compare/v2.2.1...v2.2.2) (2026-12-26)


### Bug Fixes

* one bad value no longer loses the forecast, and the weather loads faster ([#17](https://github.com/Adz1DoubleD/weather-assist/issues/17)) ([98b9b34](https://github.com/Adz1DoubleD/weather-assist/commit/98b9b344e9a41980b15a6995e2a87b5ad19ff7e1))

## [2.2.1](https://github.com/Adz1DoubleD/weather-assist/compare/v2.2.0...v2.2.1) (2026-12-18)


### Bug Fixes

* CEFAS or WindQuest being slow or down is a log warning, not a Sentry error ([#10](https://github.com/Adz1DoubleD/weather-assist/issues/10)) ([88f4ddf](https://github.com/Adz1DoubleD/weather-assist/commit/88f4ddf5cff1f7f9657f51f5544bb9bdc9c8c83e)), refs [#6](https://github.com/Adz1DoubleD/weather-assist/issues/6)

## [2.2.0](https://github.com/Adz1DoubleD/weather-assist/compare/v2.1.0...v2.2.0) (2026-12-17)


### Features

* hub-height wind, WindQuest waves, icing and fog alerts, and daylight ([#7](https://github.com/Adz1DoubleD/weather-assist/issues/7)) ([c39ccda](https://github.com/Adz1DoubleD/weather-assist/commit/c39ccdad129519e7be7911b39d1603d5c9034b62))
* the weather for any day this week ([#8](https://github.com/Adz1DoubleD/weather-assist/issues/8)) ([6730128](https://github.com/Adz1DoubleD/weather-assist/commit/6730128cfb3324a77f8ec8a5ff41eecb27ec7072))

## [2.1.0](https://github.com/Adz1DoubleD/weather-assist/compare/v2.0.0...v2.1.0) (2026-12-14)


### Features

* shared work-weather page layout (weather_html and STYLE) ([#3](https://github.com/Adz1DoubleD/weather-assist/issues/3)) ([f246fb1](https://github.com/Adz1DoubleD/weather-assist/commit/f246fb1449a22b7b83e28d8c8429051ebb9ecaea))

## [2.0.0](https://github.com/Adz1DoubleD/weather-assist/compare/v1.0.0...v2.0.0) (2026-12-10)


### ⚠ BREAKING CHANGES

* get_weather() returns a Weather object, not text.

### Features

* weather as plain data, with tides, surge and water levels ([#2](https://github.com/Adz1DoubleD/weather-assist/issues/2)) ([2da41a3](https://github.com/Adz1DoubleD/weather-assist/commit/2da41a3b8a03053da3e12d408dfa1297a07788c4))

## Changelog
