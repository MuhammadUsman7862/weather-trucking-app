"""The brief's risk tables, as data.

Each table lists (lower_edge, level, includes_lower_edge) from the top band
down. A value belongs to the first band whose edge it reaches.

Boundary decisions (see the design doc, section d):
* Wind bands are half-open [a, b): 25 mph is Moderate, 34.9 mph is Moderate.
* Rain and snow edges shared by two bands in the brief (0.25, 0.50, 1.0, 2.0)
  go to the higher band.
* No Travel for rain and snow is strictly greater than 1.00 in/hr and
  3.0 in/hr, so exactly 1.00 and 3.0 stay Severe.
"""

from __future__ import annotations

from .models import Level

# (edge, level, inclusive): value >= edge (inclusive) or value > edge.
WIND_MPH = (
    (55.0, Level.NO_TRAVEL, True),
    (45.0, Level.SEVERE, True),
    (35.0, Level.HIGH, True),
    (25.0, Level.MODERATE, True),
)
RAIN_IN_HR = (
    (1.00, Level.NO_TRAVEL, False),
    (0.50, Level.SEVERE, True),
    (0.25, Level.HIGH, True),
    (0.10, Level.MODERATE, True),
)
SNOW_IN_HR = (
    (3.0, Level.NO_TRAVEL, False),
    (2.0, Level.SEVERE, True),
    (1.0, Level.HIGH, True),
    (0.5, Level.MODERATE, True),
)

# Load rules (load = cargo weight entered by the user, in lb).
LOAD_RULE_NO_TRAVEL_WIND = (45.0, 55.0)  # [45, 55) mph
LOAD_RULE_NO_TRAVEL_LB = 30_000  # strictly greater than
LOAD_RULE_SEVERE_WIND = (35.0, 45.0)  # [35, 45) mph
LOAD_RULE_SEVERE_LB = 40_000  # strictly greater than

# Score used for the distance-weighted average risk.
LEVEL_SCORE = {
    Level.LOW: 0,
    Level.MODERATE: 1,
    Level.HIGH: 2,
    Level.SEVERE: 3,
    Level.NO_TRAVEL: 4,
}


def band(value: float, table) -> Level:
    for edge, level, inclusive in table:
        if value > edge or (inclusive and value == edge):
            return level
    return Level.LOW
