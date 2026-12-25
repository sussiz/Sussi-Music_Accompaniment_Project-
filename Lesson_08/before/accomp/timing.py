"""Clock constants and seconds <-> ticks conversion (Lesson 7, Q70).

Convention used everywhere in this project:
  * 480 ticks per quarter note (PPQ), 4/4 time -> 1,920 ticks per bar
  * bars are numbered from 1; offsets inside a bar start at 0
  * every note is a half-open interval [start, stop) in absolute ticks
"""

PPQ = 480
BEATS_PER_BAR = 4
BAR_TICKS = PPQ * BEATS_PER_BAR      # 1920
SIXTEENTH = PPQ // 4                 # 120


def bar_start(bar):
    """Absolute tick where a (1-based) bar begins."""
    if bar < 1:
        raise ValueError("Bars are numbered from 1, got " + str(bar))
    return (bar - 1) * BAR_TICKS


def seconds_to_tick(seconds, bpm):
    """Fixed-tempo conversion. 1.23 s at 100 bpm -> 984 ticks."""
    seconds_per_beat = 60.0 / bpm
    beats = seconds / seconds_per_beat
    return round(beats * PPQ)


def tick_to_seconds(tick, bpm):
    seconds_per_beat = 60.0 / bpm
    beats = tick / PPQ
    return beats * seconds_per_beat


def quantize(tick, grid=SIXTEENTH):
    """Snap to the nearest grid point. 984 -> 960 on a sixteenth grid.

    Keep the raw tick too, so you can still hear what moved.
    """
    return grid * round(tick / grid)


def bar_and_offset(tick):
    """2880 -> (2, 960): bar 2, beat 3."""
    bar = 1 + tick // BAR_TICKS
    offset = tick % BAR_TICKS
    return bar, offset


def beat_tick(t, left_s, right_s, left_tick):
    """Rubato: linear interpolation between two tapped beats (Q70 follow-up)."""
    if right_s <= left_s:
        raise ValueError("Check the beat timestamps")
    if t < left_s or t > right_s:
        raise ValueError("Check the beat timestamps")
    fraction = (t - left_s) / (right_s - left_s)
    return left_tick + round(PPQ * fraction)
