"""Read a one-voice melody from a MIDI file into a Request (Lesson Q71)."""

import math
from mido import MidiFile, tempo2bpm

from .melody import Note, Request
from .timing import BAR_TICKS, PPQ, bar_and_offset


def load_melody(path: str, request_id: str) -> Request:
    mid = MidiFile(path)
    scale = PPQ / mid.ticks_per_beat          # e.g. 480/960 = 0.5

    bpm = 120.0                               # MIDI's default if no tempo message
    raw_notes = []                            # (start, stop, pitch) in FILE ticks

    for track in mid.tracks:
        tick = 0
        active = {}
        for msg in track:
            tick += msg.time
            # TODO 1: if msg is set_tempo, convert with tempo2bpm and save as bpm
            if msg.type == "set_tempo":
                bpm = tempo2bpm(msg.tempo)
            # TODO 2: on a press (note_on, velocity > 0), remember the start tick
            elif msg.type == "note_on" and msg.velocity > 0: 
                active[msg.note] = tick
            # TODO 3: on a release (note_off OR note_on with velocity 0),
            #         pop the start and append (start, tick, msg.note) to raw_notes
            elif msg.type == "note_off" or (msg.type == 'note_on' and msg.velocity == 0):
                start = active.pop(msg.note)
                raw_notes.append((start, tick, msg.note))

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