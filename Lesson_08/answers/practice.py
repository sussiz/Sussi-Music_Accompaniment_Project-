"""Reference solution. Run python answers/practice.py at the ZIP root. Pure Python only."""
from copy import deepcopy
import json
from pathlib import Path


def bar_evidence(events, bar_length):
    """Return four counts of sung ticks. Assume valid, monophonic, in-bounds triples.

    Each event is [absolute_start, duration, pitch]. Do not alter the input.
    Try a loop over bars, then a loop over the events that may overlap that bar.
    """
    totals = []
    for bar in range(4):
        left = bar * bar_length
        right = left + bar_length
        count = 0
        for start, duration, pitch in events:
            stop = start + duration
            count += max(0, min(stop, right) - max(start, left))
        totals.append(count)
    return totals


def check():
    # Each expected answer was specified independently of the implementation.
    cases = [
        ([], 1920, [0, 0, 0, 0]),
        ([[4800,1920,60]], 1920, [0, 0, 960, 960]),
        ([[1440,480,62]], 1920, [480, 0, 0, 0]),
        ([[1920,480,62]], 1920, [0, 480, 0, 0]),
        ([[0,480,60],[960,960,60]], 1440, [960,480,0,0]),
        ([[0,5760,62]], 1440, [1440,1440,1440,1440]),
    ]
    root = Path(__file__).resolve().parent
    if root.name == "answers":
        root = root.parent
    example = root / "after" / "examples" / "pdsa_3790_m001.json"
    row = json.loads(example.read_bytes())
    cases.append((row["input"]["melody"], 1920, [1920]*4))
    for i, (events, length, expected) in enumerate(cases, start=1):
        old = deepcopy(events)
        got = bar_evidence(events, length)
        assert events == old, "Do not mutate the original events"
        assert got == expected, f"case {i} expected {expected}, got {got}"
        assert sum(got) == sum(d for _, d, _ in events)
        print(f"case {i} OK", got)
    print(f"PASS {len(cases)} timing cases")


if __name__ == "__main__":
    check()
