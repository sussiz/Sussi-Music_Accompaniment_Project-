"""Read a one-voice melody from a MIDI file into a Request (Lesson Q71)."""

import math
from mido import MidiFile, tempo2bpm

from .melody import Note, Request
from .timing import BAR_TICKS, PPQ, bar_and_offset


def load_melody(path: str, request_id: str) -> Request:
    """One note track, fixed 4/4 and at most one initial tempo (default 120)."""
    mid = MidiFile(path)
    if mid.type == 2 or mid.ticks_per_beat <= 0:
        raise ValueError("Expected synchronous MIDI with positive PPQ")
    tempo_seen = False
    melody_track = None
    scale = PPQ / mid.ticks_per_beat          # e.g. 480/960 = 0.5

    bpm = 120.0                               # MIDI's default if no tempo message
    raw_notes = []                            # (start, stop, pitch) in FILE ticks

    for track_index, track in enumerate(mid.tracks):
        tick = 0
        active = {}
        for msg in track:
            tick += msg.time
            if msg.type == "time_signature" and (msg.numerator, msg.denominator) != (4, 4):
                raise ValueError("Only 4/4 is supported")
            if msg.type == "set_tempo":
                if tempo_seen or tick != 0 or msg.tempo <= 0:
                    raise ValueError("Expected a single positive tempo at tick 0")
                tempo_seen = True
                bpm = tempo2bpm(msg.tempo)
            if msg.type not in ("note_on", "note_off"):
                continue
            if melody_track is not None and melody_track != track_index:
                raise ValueError("Select a single melody track before import")
            melody_track = track_index
            key = (msg.channel, msg.note)
            if msg.type == "note_on" and msg.velocity > 0:
                if key in active:
                    raise ValueError(f"Duplicate start {key} at {tick}")
                active[key] = tick
            else:
                if key not in active:
                    raise ValueError(f"Unmatched release {key} at {tick}")
                raw_notes.append((active.pop(key), tick, msg.note))
        if active:
            raise ValueError(f"Unreleased notes: {sorted(active)}")

    if not raw_notes:
        raise ValueError(f"{path}: no notes found")

    notes = []
    for i, (start, stop, pitch) in enumerate(sorted(raw_notes), start=1):
        # TODO 4: rescale start and stop to OUR ticks (multiply by scale, round)
        start = round(scale * start)
        stop = round(scale * stop)

        # TODO 5: compute bar (1-based) and offset from the rescaled start
        #         (you did this math in timing.py: bar_and_offset)
        bar, offset = bar_and_offset(start)

        # TODO 6: append Note(f"n{i}", bar, offset, duration, pitch)
        notes.append(Note(f"n{i}", bar, offset, stop - start, pitch))

    n_bars = math.ceil(max(n.stop for n in notes) / BAR_TICKS)
    request = Request(id=request_id, key="C", bpm=round(bpm),
                      n_bars=n_bars, notes=notes)
    request.check()                           # catches overlaps and bar-line crossings
    return request