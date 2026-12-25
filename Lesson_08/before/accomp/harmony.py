"""Chord vocabulary, voicings and the rule-based chooser (Q73-Q75)."""

# Tie-break order is a lab convention. Swap C and Am and listen to the ending.
ORDER = ["C", "F", "G", "Am"]

# Piano voicings, low to high, kept inside MIDI 47..60 (page 11).
VOICING = {
    "C":  [48, 52, 55],   # C3 E3 G3
    "F":  [48, 53, 57],   # C3 F3 A3  (only 3 semitones of motion from C)
    "G":  [47, 50, 55],   # B2 D3 G3
    "Am": [48, 52, 57],   # C3 E3 A3
}

# Cello roots, inside MIDI 36..47.
CELLO_ROOT = {"C": 36, "F": 41, "G": 43, "Am": 45}

RANGES = {"piano": (47, 60), "cello": (36, 47), "guide": (0, 127)}


def pitch_classes(chord):
    """The chord's notes with the octave removed (0 = C, 1 = C#, ... 11 = B)."""
    classes = []
    for pitch in VOICING[chord]:
        classes.append(pitch % 12)
    return classes


def score(notes, chord):
    """Sung ticks whose pitch class belongs to the triad.

    Ticks, not note counts: a held vowel should outweigh two passing notes.
    """
    classes = pitch_classes(chord)
    total = 0
    for n in notes:
        if n.pitch % 12 in classes:
            total = total + n.duration
    return total


def choose(notes):
    """Highest score wins. On a tie, the chord that comes first in ORDER wins."""
    if len(notes) == 0:
        raise ValueError("No sung notes to score")  # silent bar: pick a policy

    best_chord = ORDER[0]
    best_score = score(notes, best_chord)
    for chord in ORDER:
        s = score(notes, chord)
        if s > best_score:   # strictly greater, so earlier chords win ties
            best_chord = chord
            best_score = s
    return best_chord


def coverage(notes, chord):
    """Fraction of *sung* ticks supported. Returns None for a silent bar."""
    sung = 0
    for n in notes:
        sung = sung + n.duration
    if sung == 0:
        return None
    return score(notes, chord) / sung
