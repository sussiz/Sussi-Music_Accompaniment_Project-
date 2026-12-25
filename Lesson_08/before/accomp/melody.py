"""The reviewed melody: the input every planner receives (Q67, Q72).

Notes are stored with explicit onsets *inside the bar*, so internal rests
survive (page 30 warns that the compact pitch/duration form loses them).
"""

from .timing import BAR_TICKS, bar_start


class Note:
    """One sung note."""

    def __init__(self, id, bar, offset, duration, pitch):
        self.id = id
        self.bar = bar
        self.offset = offset        # ticks from the bar's downbeat
        self.duration = duration    # ticks
        self.pitch = pitch          # MIDI number
        # absolute ticks, worked out once here
        self.start = bar_start(bar) + offset
        self.stop = self.start + duration


class Request:
    """Everything known at prediction time. Plans never copy this back."""

    def __init__(self, id, key, bpm, n_bars, notes, lyrics=None, constraints=None,
                 ensemble=None):
        self.id = id
        self.key = key
        self.bpm = bpm
        self.n_bars = n_bars
        self.notes = notes
        # A list default like lyrics=[] would be shared between every Request,
        # so we use None and make a fresh list here instead.
        if lyrics is None:
            lyrics = []                  # each item: {"text", "note_ids"}
        if constraints is None:
            constraints = []             # see validate.py
        if ensemble is None:
            ensemble = ["piano", "cello"]
        self.lyrics = lyrics
        self.constraints = constraints
        self.ensemble = ensemble
        self.total_ticks = n_bars * BAR_TICKS

    def notes_in_bar(self, bar):
        result = []
        for n in self.notes:
            if n.bar == bar:
                result.append(n)
        return result

    def note(self, note_id):
        for n in self.notes:
            if n.id == note_id:
                return n
        raise KeyError("No note with id '" + note_id + "'")

    def check(self):
        """Sanity-check the melody itself before planning."""
        for n in self.notes:
            if n.duration <= 0:
                raise ValueError(n.id + ": nonpositive duration")
            if n.offset + n.duration > BAR_TICKS:
                raise ValueError(n.id + ": crosses its bar line (ties not supported yet)")
            if n.bar < 1 or n.bar > self.n_bars:
                raise ValueError(f"{n.id}: bar {n.bar} outside 1..{self.n_bars}")

        ordered = sorted(self.notes, key=lambda n: n.start)
        for i in range(len(ordered) - 1):
            a = ordered[i]
            b = ordered[i + 1]
            if b.start < a.stop:
                raise ValueError(f"{a.id} and {b.id} overlap in a single vocal line")


def make_bar(bar, events, first_id):
    """Helper for back-to-back notes.

    events is a list of (pitch, duration) pairs, starting on the downbeat.
    Note ids are numbered from first_id.
    """
    notes = []
    offset = 0
    number = first_id
    for pitch, duration in events:
        notes.append(Note("n" + str(number), bar, offset, duration, pitch))
        offset = offset + duration
        number = number + 1
    return notes


def s01():
    """S01: the four-bar teaching phrase. C major, 4/4, 100 bpm."""
    q = 480  # one quarter note
    notes = []
    notes += make_bar(1, [(64, q), (67, q), (69, q), (67, q)], first_id=1)  # Let the dawn in
    notes += make_bar(2, [(69, 2 * q), (65, q)], first_id=5)                # stay here (+rest)
    notes += make_bar(3, [(62, q), (67, q), (71, 2 * q)], first_id=7)       # sing with me
    notes += make_bar(4, [(72, 3 * q)], first_id=10)                        # now (+rest)

    words = ["Let", "the", "dawn", "in", "stay", "here", "sing", "with", "me", "now"]
    lyrics = []
    for i in range(len(words)):
        lyrics.append({"text": words[i], "note_ids": ["n" + str(i + 1)]})

    return Request(id="S01", key="C", bpm=100, n_bars=4, notes=notes, lyrics=lyrics)
