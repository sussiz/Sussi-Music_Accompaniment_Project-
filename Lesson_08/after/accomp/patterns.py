"""Patterns: how a voicing unfolds in time inside one bar (Q75, Q80).

Each function returns a list of (start, stop, pitch) tuples in absolute ticks.
Bump PATTERN_VERSION whenever a pattern's sound changes, and save it
with every plan: an old plan must still mean what the singer heard.
"""

from .harmony import CELLO_ROOT, VOICING
from .timing import BAR_TICKS, PPQ, bar_start

PATTERN_VERSION = "1"


def piano_block(bar, chord):
    """All three notes together, held for the whole bar."""
    start = bar_start(bar)
    notes = []
    for pitch in VOICING[chord]:
        notes.append((start, start + BAR_TICKS, pitch))
    return notes


def piano_broken(bar, chord):
    """Low, middle, high for one beat each, then a beat of silence."""
    start = bar_start(bar)
    notes = []
    beat = 0
    for pitch in VOICING[chord]:
        note_start = start + beat * PPQ
        note_stop = start + (beat + 1) * PPQ
        notes.append((note_start, note_stop, pitch))
        beat = beat + 1
    return notes


def cello_root(bar, chord):
    """The chord's root, held for the whole bar."""
    start = bar_start(bar)
    return [(start, start + BAR_TICKS, CELLO_ROOT[chord])]


def rest(bar, chord):
    return []


# For each part: pattern name -> the function that plays it
PATTERNS = {
    "piano": {"block": piano_block, "broken": piano_broken, "rest": rest},
    "cello": {"root": cello_root, "rest": rest},
}


def expand(plan):
    """Plan -> note lists per part. Assumes the plan already validated."""
    parts = {}
    for part in PATTERNS:
        parts[part] = []

    for row in plan["bars"]:
        for part in PATTERNS:
            pattern_name = row[part]
            pattern_function = PATTERNS[part][pattern_name]
            parts[part] += pattern_function(row["bar"], row["chord"])
    return parts
