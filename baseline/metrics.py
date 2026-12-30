"""Compare predicted chords with the printed ones. There is often more than one good chord,
so these numbers measure agreement with one arranger, not musical quality."""
import random
from collections import defaultdict

HOME = {"C", "G7"}


def split_root(chord):
    size = 2 if chord[1:2] in ("b", "#") else 1
    return chord[:size]


def phrase_counts(want, got):
    """Tick counts for one phrase. got=None means an unreadable answer: it scores zero."""
    total = sum(d for _, d, _ in want)
    c = dict(total=total, exact=0, root=0, rare_total=sum(d for _, d, n in want if n not in HOME), rare=0,
             want_changes=len(want) - 1, got_changes=0, hit_changes=0, valid=int(got is not None), phrases=1)
    if got is None:
        return c
    for s, d, name in want:
        for s2, d2, name2 in got:
            shared = min(s + d, s2 + d2) - max(s, s2)
            if shared > 0:
                c["exact"] += shared * (name == name2)
                c["root"] += shared * (split_root(name) == split_root(name2))
                c["rare"] += shared * (name == name2 and name not in HOME)
    times, times2 = {s for s, _, _ in want[1:]}, {s for s, _, _ in got[1:]}
    c["got_changes"], c["hit_changes"] = len(times2), len(times & times2)
    return c


def summary(counts):
    t = defaultdict(int)
    for c in counts:
        for k, v in c.items():
            t[k] += v
    pct = lambda a, b: 100 * a / b if b else 0.0
    return {"exact": pct(t["exact"], t["total"]), "root": pct(t["root"], t["total"]),
            "not_C_or_G7": pct(t["rare"], t["rare_total"]),
            "change_f1": pct(2 * t["hit_changes"], t["want_changes"] + t["got_changes"]),
            "valid": pct(t["valid"], t["phrases"])}


def by_song(rows, answers):
    songs = defaultdict(list)
    for r, a in zip(rows, answers, strict=True):
        songs[r["song_id"]].append(phrase_counts(r["target"]["chords"], a))
    return songs


def interval(rows, a, b=None, key="exact", times=2000, seed=0):
    """95% range from redrawing whole songs. With b, the range of the difference a - b."""
    A, B = by_song(rows, a), by_song(rows, b) if b else None
    ids, rng, values = sorted(A), random.Random(seed), []
    for _ in range(times):
        pick = rng.choices(ids, k=len(ids))
        v = summary(c for i in pick for c in A[i])[key]
        values.append(v - summary(c for i in pick for c in B[i])[key] if b else v)
    values.sort()
    return values[int(0.025 * times)], values[int(0.975 * times)]
