"""Baselines without a language model. Qwen has to beat these to be worth its size."""
import math
import sys
from collections import Counter, defaultdict
from types import SimpleNamespace

from textform import CHORDS, ROOT, bar_ticks, from_points

sys.path.insert(0, str(ROOT / "Lesson_08" / "after"))
from accomp.harmony import choose  # noqa: E402


def always_c(x):
    return [[0, 4 * bar_ticks(x["meter"]), "C"]]


def lesson_rule(x):
    """Your Lesson 8 rule: the best of C, F, G, Am in each bar. A silent bar keeps the last chord."""
    bar, points = bar_ticks(x["meter"]), []
    for b in range(4):
        notes = [SimpleNamespace(pitch=p, duration=min(s + d, (b + 1) * bar) - max(s, b * bar))
                 for s, d, p in x["melody"] if s < (b + 1) * bar and s + d > b * bar]
        points.append((b * bar, choose(notes) if notes else points[-1][1] if points else "C"))
    return from_points(points, 4 * bar)


class ChordTable:
    """A small statistical model (hidden Markov). It counts which notes each chord carries and
    which chord follows which, then finds the best path through the phrase."""

    def __init__(self, rows, weight=1.0):
        self.weight = weight
        self.names = sorted(CHORDS)
        notes = {c: Counter() for c in self.names}
        move, first = defaultdict(Counter), Counter()
        change, seen = Counter(), Counter()
        for r in rows:
            frames = self.frames(r["input"])
            labels = [next(c for s, d, c in r["target"]["chords"] if s <= t < s + d) for t, _, _ in frames]
            first[labels[0]] += 1
            for i, ((_, place, held), c) in enumerate(zip(frames, labels)):
                notes[c].update(held)
                if i:
                    seen[place] += 1
                    if c != labels[i - 1]:
                        change[place] += 1
                        move[labels[i - 1]][c] += 1
        n = len(self.names)
        everything = sum(notes.values(), Counter())
        whole = sum(everything.values())
        self.note = {}
        for c in self.names:
            size = sum(notes[c].values())
            self.note[c] = [math.log((notes[c][p] + 4 * (everything[p] + 1) / (whole + 12)) / (size + 4)) for p in range(12)]
        self.first = {c: math.log((first[c] + 0.1) / (sum(first.values()) + 0.1 * n)) for c in self.names}
        self.move = {a: {b: math.log((move[a][b] + 0.1) / (sum(move[a].values()) + 0.1 * n)) for b in self.names}
                     for a in self.names}
        self.change = lambda place: (change[place] + 1) / (seen[place] + 4)

    @staticmethod
    def frames(x):
        """One frame per beat: (tick, place in the bar, {pitch class: beats sung})."""
        bar = bar_ticks(x["meter"])
        step = 240 if x["meter"].endswith("/8") else 480
        out = []
        for t in range(0, 4 * bar, step):
            held = Counter()
            for s, d, p in x["melody"]:
                shared = min(s + d, t + step) - max(s, t)
                if shared > 0:
                    held[p % 12] += shared / 480
            out.append((t, (x["meter"], t % bar), held))
        return out

    def __call__(self, x):
        frames = self.frames(x)
        fit = lambda c, held: self.weight * sum(v * self.note[c][p] for p, v in held.items())
        score = {c: self.first[c] + fit(c, frames[0][2]) for c in self.names}
        back = []
        for _, place, held in frames[1:]:
            go = self.change(place)
            stay, leave = math.log(1 - go), math.log(go)
            new, came = {}, {}
            for b in self.names:
                a = max(self.names, key=lambda a: score[a] + (stay if a == b else leave + self.move[a][b]))
                new[b] = score[a] + (stay if a == b else leave + self.move[a][b]) + fit(b, held)
                came[b] = a
            score = new
            back.append(came)
        path = [max(score, key=score.get)]
        for came in reversed(back):
            path.append(came[path[-1]])
        return from_points([(t, c) for (t, _, _), c in zip(frames, reversed(path))], 4 * bar_ticks(x["meter"]))
