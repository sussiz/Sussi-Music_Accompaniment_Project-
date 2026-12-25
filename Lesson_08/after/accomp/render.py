"""Write and read back a type-1 MIDI file (Q71, Q81, Q82).

Layout:
  track 0  conductor : tempo + time signature
  track 1  guide     : channel 0, flute  (GM 74 -> program 73)
  track 2  piano     : channel 1, piano  (GM 1  -> program 0)
  track 3  cello     : channel 2, cello  (GM 43 -> program 42)
All tracks end at the same tick, so the final rest survives.
"""

from mido import Message, MetaMessage, MidiFile, MidiTrack, bpm2tempo

from .timing import PPQ

PARTS = {  # name: (channel, zero-based program, velocity)
    "guide": (0, 73, 64),
    "piano": (1, 0, 52),
    "cello": (2, 42, 56),
}


def note_events(notes):
    """(start, stop, pitch) -> sorted (tick, is_attack, pitch).

    At the same tick, releases (False) sort before attacks (True), so a
    re-struck C3 at a chord change isn't cut off by its own old release.
    """
    events = []
    for start, stop, pitch in notes:
        events.append((start, True, pitch))
        events.append((stop, False, pitch))
    events.sort()
    return events


def guide_notes(request):
    """The sung melody as (start, stop, pitch) tuples."""
    notes = []
    for n in request.notes:
        notes.append((n.start, n.stop, n.pitch))
    return notes


def all_parts(request, parts):
    """The guide melody plus the accompaniment parts, in one dict."""
    result = {"guide": guide_notes(request)}
    for name in parts:
        result[name] = parts[name]
    return result


def write_midi(path, request, parts):
    mid = MidiFile(type=1, ticks_per_beat=PPQ)
    end = request.total_ticks

    conductor = MidiTrack()
    conductor.append(MetaMessage("track_name", name="conductor", time=0))
    conductor.append(MetaMessage("set_tempo", tempo=bpm2tempo(request.bpm), time=0))
    conductor.append(MetaMessage("time_signature", numerator=4, denominator=4, time=0))
    conductor.append(MetaMessage("end_of_track", time=end))
    mid.tracks.append(conductor)

    everything = all_parts(request, parts)
    for name in PARTS:
        channel, program, velocity = PARTS[name]
        track = MidiTrack()
        track.append(MetaMessage("track_name", name=name, time=0))
        track.append(Message("program_change", channel=channel, program=program, time=0))

        previous = 0  # the clock resets for every track
        for tick, attack, pitch in note_events(everything[name]):
            # MIDI stores the time since the previous message, not the absolute tick
            delta = tick - previous
            if attack:
                msg = Message("note_on", channel=channel, note=pitch,
                              velocity=velocity, time=delta)
            else:
                msg = Message("note_off", channel=channel, note=pitch,
                              velocity=0, time=delta)
            track.append(msg)
            previous = tick

        track.append(MetaMessage("end_of_track", time=end - previous))
        mid.tracks.append(track)

    mid.save(path)


def read_midi(path):
    """Reconstruct notes per named track. Independent of write_midi's logic.

    Returns {"ppq", "tempo", "parts": {name: [(start, stop, pitch, channel, vel)]},
             "ends": {name: tick}}.
    """
    mid = MidiFile(path)
    names = [track.name for track in mid.tracks]
    if mid.type != 1 or names != ["conductor", *PARTS]:
        raise ValueError(f"Unexpected type or track layout: {mid.type}, {names}")
    meter_seen = False
    out = {"ppq": mid.ticks_per_beat, "tempo": None, "parts": {}, "ends": {}}

    for track in mid.tracks:
        tick = 0
        active = {}   # (channel, pitch) -> (start tick, velocity) for notes still sounding
        notes = []
        program_seen = False
        for msg in track:
            tick = tick + msg.time          # add EVERY delta before filtering
            if msg.type == "set_tempo":
                if track.name != "conductor" or tick or out["tempo"] is not None:
                    raise ValueError("Expected one conductor tempo at tick 0")
                out["tempo"] = msg.tempo
            if msg.type == "time_signature":
                if (track.name != "conductor" or tick or meter_seen or
                        (msg.numerator, msg.denominator) != (4, 4)):
                    raise ValueError("Expected one 4/4 signature at conductor tick 0")
                meter_seen = True
            if msg.type == "program_change":
                if (track.name not in PARTS or tick or program_seen or
                        (msg.channel, msg.program) != PARTS[track.name][:2]):
                    raise ValueError(f"Unexpected program change on {track.name}")
                program_seen = True
            if msg.type != "note_on" and msg.type != "note_off":
                continue

            if not program_seen:
                raise ValueError(f"Note before program selection on {track.name}")
            key = (msg.channel, msg.note)
            if msg.type == "note_on" and msg.velocity > 0:
                if key in active:
                    raise ValueError(f"{track.name}: overlapping starts for {key} at {tick}")
                active[key] = (tick, msg.velocity)
            else:
                # note_off, or note_on with velocity 0, both mean "release"
                if key not in active:
                    raise ValueError(f"{track.name}: unmatched release {key} at {tick}")
                start, vel = active.pop(key)
                notes.append((start, tick, msg.note, msg.channel, vel))

        if track.name in PARTS and not program_seen:
            raise ValueError(f"Missing program on {track.name}")
        if len(active) > 0:
            raise ValueError(f"{track.name}: notes never released {sorted(active)}")
        notes.sort()
        out["parts"][track.name] = notes
        out["ends"][track.name] = tick
    if not meter_seen:
        raise ValueError("Missing 4/4 signature")
    return out


def verify(path, request, parts):
    """Round trip: does the file contain exactly the events we planned?"""
    got = read_midi(path)
    if got["ppq"] != PPQ:
        raise AssertionError(f"PPQ {got['ppq']} != {PPQ}")
    expected_tempo = bpm2tempo(request.bpm)
    if got["tempo"] != expected_tempo:
        raise AssertionError(f"tempo {got['tempo']} != {expected_tempo}")

    expected = all_parts(request, parts)
    for name in PARTS:
        channel, program, velocity = PARTS[name]
        want = []
        for start, stop, pitch in expected[name]:
            want.append((start, stop, pitch, channel, velocity))
        want.sort()
        have = got["parts"].get(name)
        if have != want:
            raise AssertionError(f"{name}: file differs from plan\n want {want}\n have {have}")

    for name in got["ends"]:
        tick = got["ends"][name]
        if tick != request.total_ticks:
            raise AssertionError(f"{name} ends at {tick}, expected {request.total_ticks}")
