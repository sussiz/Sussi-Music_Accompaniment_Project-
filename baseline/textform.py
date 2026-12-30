"""Turn a phrase into short text for Qwen, and turn Qwen's answer back into timed chords.

    Meter 3/4                 Each line is one bar.
    1| 0 E4 4, 4 G4 8         start, pitch, length. The unit is a 16th note, so a quarter is 4.
    2| 0 ~G4 12               ~ means the note is still held from the bar before.
    Chords:
    1| 0 C                    start, chord. Every bar restates its chord.
    2| 0 C, 8 G7

Every readable answer fills all four bars without gaps, because lengths are never written.
"""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "processed" / "pdsa"
RUNS = ROOT / "data" / "runs"
UNIT = 120
NOTES = ["C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"]
ROOTS = ["C", "Db", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"]
CHORDS = {root + quality for root in ROOTS for quality in ("", "m", "7", "dim")}


class BadAnswer(ValueError):
    pass


def load(split):
    if split == "test":
        raise ValueError("The test set stays closed until the final model is chosen")
    with open(DATA / f"{split}.jsonl", encoding="utf-8") as f:
        return [json.loads(line) for line in f]


def bar_ticks(meter):
    beats, unit = map(int, meter.split("/"))
    return 4 * 480 * beats // unit


def number(ticks):
    return f"{ticks / UNIT:.2f}".rstrip("0").rstrip(".")


def prompt(x):
    bar = bar_ticks(x["meter"])
    lines = [f"Meter {x['meter']}"]
    for b in range(4):
        left, right, parts = b * bar, (b + 1) * bar, []
        for start, length, pitch in x["melody"]:
            a, z = max(start, left), min(start + length, right)
            if a < z:
                held = "~" if start < left else ""
                parts.append(f"{number(a - left)} {held}{NOTES[pitch % 12]}{pitch // 12 - 1} {number(z - a)}")
        lines.append(f"{b + 1}| " + (", ".join(parts) or "-"))
    return "\n".join(lines) + "\nChords:\n"


def answer(chords, meter):
    bar = bar_ticks(meter)
    lines = []
    for b in range(4):
        left, right = b * bar, (b + 1) * bar
        parts = [f"{number(max(s, left) - left)} {c}" for s, d, c in chords if s < right and s + d > left]
        lines.append(f"{b + 1}| " + ", ".join(parts))
    return "\n".join(lines)


def parse(text, meter):
    """Read exactly four bars. Raise BadAnswer rather than guess."""
    bar = bar_ticks(meter)
    lines = [line.strip() for line in text.strip().splitlines() if line.strip()][:4]
    if len(lines) != 4:
        raise BadAnswer("expected four bars")
    points = []
    for b, line in enumerate(lines):
        match = re.fullmatch(rf"{b + 1}\|\s*(.+)", line)
        if not match:
            raise BadAnswer(f"bar {b + 1} is missing")
        for k, part in enumerate(match.group(1).split(",")):
            item = re.fullmatch(r"\s*(\d+(?:\.\d+)?) ([A-G][#b]?(?:m|7|dim)?)\s*", part)
            if not item or item.group(2) not in CHORDS:
                raise BadAnswer(f"cannot read {part.strip()!r}")
            offset = 20 * round(float(item.group(1)) * UNIT / 20)
            if k == 0 and offset != 0:
                raise BadAnswer(f"bar {b + 1} must start with a chord")
            if offset >= bar or (points and b * bar + offset <= points[-1][0]):
                raise BadAnswer("chord starts out of order")
            points.append((b * bar + offset, item.group(2)))
    return from_points(points, 4 * bar)


def from_points(points, total):
    """[(tick, chord)] -> [[start, length, chord]], joining repeats."""
    kept = [p for i, p in enumerate(points) if i == 0 or p[1] != points[i - 1][1]]
    stops = [p[0] for p in kept[1:]] + [total]
    return [[s, e - s, c] for (s, c), e in zip(kept, stops)]
