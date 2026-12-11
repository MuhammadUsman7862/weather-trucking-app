"""Classify one weather sample, then apply the load-weight rules."""

from __future__ import annotations

from .models import Level, RiskResult, WeatherSample
from .thresholds import (
    LOAD_RULE_NO_TRAVEL_LB,
    LOAD_RULE_NO_TRAVEL_WIND,
    LOAD_RULE_SEVERE_LB,
    LOAD_RULE_SEVERE_WIND,
    RAIN_IN_HR,
    SNOW_IN_HR,
    WIND_MPH,
    band,
)

GUST_WARNING_MPH = 55.0


def evaluate(wind_mph: float, rain_in_hr: float, snow_in_hr: float, load_lb: int):
    """The rules without explanation text: (level, wind, rain, snow, load_rule).

    Fast path for bulk use (the heatmap classifies tens of thousands of
    values); ``classify`` wraps it and adds reasons.
    """
    mph = round(wind_mph, 1)  # round first to strip float noise
    wind = band(mph, WIND_MPH)
    rain = band(round(rain_in_hr, 2), RAIN_IN_HR)
    snow = band(round(snow_in_hr, 2), SNOW_IN_HR)
    level = max(wind, rain, snow)
    load_rule = None

    lo, hi = LOAD_RULE_NO_TRAVEL_WIND
    if lo <= mph < hi and load_lb > LOAD_RULE_NO_TRAVEL_LB:
        level = Level.NO_TRAVEL
        load_rule = "45-54mph_gt_30000lb"
    else:
        lo, hi = LOAD_RULE_SEVERE_WIND
        if lo <= mph < hi and load_lb > LOAD_RULE_SEVERE_LB:
            level = max(level, Level.SEVERE)
            load_rule = "35-44mph_gt_40000lb"
    return level, wind, rain, snow, load_rule


def risk_level(wind_mph: float, rain_in_hr: float, snow_in_hr: float, load_lb: int) -> Level:
    return evaluate(wind_mph, rain_in_hr, snow_in_hr, load_lb)[0]


def classify(sample: WeatherSample, load_lb: int) -> RiskResult:
    """Worst of wind, rain and snow, then raised (never lowered) by load rules."""
    level, wind, rain, snow, load_rule = evaluate(
        sample.wind_mph, sample.rain_in_hr, sample.snow_in_hr, load_lb
    )
    mph = round(sample.wind_mph, 1)
    rain_rate = round(sample.rain_in_hr, 2)
    snow_rate = round(sample.snow_in_hr, 2)
    reasons: list[str] = []

    if wind > Level.LOW:
        reasons.append(f"Wind {mph:g} mph is {wind.api_name.replace('_', ' ')}")
    if rain > Level.LOW:
        reasons.append(f"Rain {rain_rate:g} in/hr is {rain.api_name.replace('_', ' ')}")
    if snow > Level.LOW:
        reasons.append(f"Snow {snow_rate:g} in/hr is {snow.api_name.replace('_', ' ')}")
    if load_rule == "45-54mph_gt_30000lb":
        reasons.append(f"Load {load_lb:,} lb over 30,000 lb in 45-54 mph wind: No Travel")
    elif load_rule == "35-44mph_gt_40000lb":
        reasons.append(f"Load {load_lb:,} lb over 40,000 lb in 35-44 mph wind: at least Severe")
    if sample.gust_mph is not None and sample.gust_mph >= GUST_WARNING_MPH:
        reasons.append(f"Gusts to {sample.gust_mph:.0f} mph (not classified, sustained wind only)")
    if not reasons:
        reasons.append("Below every hazard threshold")

    return RiskResult(level, wind, rain, snow, load_rule, tuple(reasons))
