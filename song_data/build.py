"""Steps 5-9. Turn the raw songs into training rows. Needs only the Python standard library.

  python song_data/download.py
  python song_data/build.py

Order matters: songs are split BEFORE phrases are cut, so no song crosses a split.
"""
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path

from musicxml import normal_title, read_song

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw" / "pdsa"
OUT = ROOT / "data" / "processed" / "pdsa"
SEED = "pdsa-split-1"
BARS = 4
MIN_NOTES = 4                     # fewer sung notes say too little about harmony
NGRAM, SAME_TUNE = 10, 0.30       # duplicate detection, see group_songs
NAMES = ["C", "Db", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"]
SCALE = {0, 2, 4, 5, 7, 9, 11}

FAMILY = {
    "major": "", "major-sixth": "", "major-seventh": "", "suspended-fourth": "", "augmented": "",
    "minor": "m", "minor-seventh": "m", "minor-sixth": "m", "major-minor": "m", "minor-11th": "m",
    "dominant": "7", "dominant-ninth": "7", "dominant-13th": "7",
    "diminished": "dim", "half-diminished": "dim",
}


def simple_quality(chord):
    """Four families: major, minor, dominant seventh, diminished. The full label is kept elsewhere."""
    family = FAMILY[chord["kind"]]
    if family == "m" and any((v, a) == (5, -1) for v, a, _ in chord["degrees"]):
        return "dim"              # a minor chord with a flat fifth is a diminished triad
    return family


def key_shift(fifths):
    """Semitones that move this key signature to C major / A minor, by the shorter route."""
    return (-7 * fifths + 5) % 12 - 5


def in_scale(song, fifths):
    """Share of sung time inside the scale of one key signature."""
    good = total = 0
    for n in song["notes"]:
        length = n["stop"] - n["start"]
        total += length
        good += length * ((n["pitch"] + key_shift(fifths)) % 12 in SCALE)
    return good / total


def fix_key(song):
    """Some files carry a wrong key signature. Correct it only when two clues agree:
    the last chord is another key's home chord, and that key holds far more of the melody."""
    written = {b["fifths"] for b in song["bars"]}
    if len(written) > 1:
        return None                                    # a real key change, leave it alone
    old = written.pop()
    share = {f: in_scale(song, f) for f in range(-6, 6)}
    last = song["chords"][-1]
    homes = [f for f in share
             if ((last["root"] + key_shift(f)) % 12, simple_quality(last)) in {(0, ""), (9, "m")}]
    if not homes:
        return None
    new = max(homes, key=share.get)
    if share[new] - share[old] < 0.15:
        return None
    for b in song["bars"]:
        b["fifths"] = new
    return {"title": song["title"], "written": old, "used": new,
            "in_scale_before": round(share[old], 2), "in_scale_after": round(share[new], 2)}


def group_songs(songs):
    """Put versions of one tune in one group. Pitch steps ignore the key."""
    parent = {i: i for i in songs}

    def find(i):
        while parent[i] != i:
            i = parent[i]
        return i

    grams, where = {}, defaultdict(set)
    for i, song in songs.items():
        p = [n["pitch"] for n in song["notes"]]
        steps = [b - a for a, b in zip(p, p[1:])]
        grams[i] = {tuple(steps[k:k + NGRAM]) for k in range(len(steps) - NGRAM + 1)}
        for g in grams[i]:
            where[g].add(i)
    shared = Counter((a, b) for ids in where.values() for a in ids for b in ids if a < b)
    pairs = []
    for (a, b), count in shared.items():
        ratio = count / min(len(grams[a]), len(grams[b]))
        if ratio >= SAME_TUNE:
            pairs.append((a, b, round(ratio, 2)))
    titles = defaultdict(list)
    for i, song in songs.items():
        titles[normal_title(song["title"])].append(i)
    pairs += [(ids[0], other, "title") for ids in titles.values() for other in ids[1:]]
    for a, b, _ in pairs:
        parent[find(b)] = find(a)
    return {i: find(i) for i in songs}, sorted(pairs, key=str)


def split_songs(songs, groups):
    """80/10/10 by tune group, balanced between 4/4 and other meters, repeatable from SEED."""
    members = defaultdict(list)
    for i, g in groups.items():
        members[g].append(i)
    result = {}
    for four_four in (True, False):
        ids = [g for g in members if (songs[g]["bars"][0]["meter"] == "4/4") == four_four]
        ids.sort(key=lambda g: hashlib.sha256(f"{SEED}:{g}".encode()).hexdigest())
        total = sum(len(members[g]) for g in ids)
        done = 0
        for g in ids:
            name = "test" if done < 0.1 * total else "validation" if done < 0.2 * total else "train"
            done += len(members[g])
            for i in members[g]:
                result[i] = name
    return result


def phrase(song, k, reasons):
    """Four bars starting at bar k, or None with the reason counted."""
    bars = song["bars"][k:k + BARS]
    if len({b["meter"] for b in bars}) > 1:
        return reasons.update(["meter changes inside"])
    if len({b["fifths"] for b in bars}) > 1:
        return reasons.update(["key changes inside"])
    if any(b["later_ending"] for b in bars[1:]):
        return reasons.update(["first and second endings are not consecutive music"])
    left = bars[0]["start"]
    right = left + BARS * bars[0]["length"]
    shift = key_shift(bars[0]["fifths"])

    notes = [n for n in song["notes"] if n["start"] < right and n["stop"] > left]
    if len(notes) < MIN_NOTES:
        return reasons.update(["too few sung notes"])
    melody = [[max(n["start"], left) - left, min(n["stop"], right) - max(n["start"], left), n["pitch"] + shift]
              for n in notes]

    earlier = [c for c in song["chords"] if c["start"] <= left]
    if not earlier:
        return reasons.update(["no chord written yet (pickup bar)"])
    active = [{**earlier[-1], "start": left}] + [c for c in song["chords"] if left < c["start"] < right]
    # If two chords share a tick, the later one in the file wins.
    active = [c for c, after in zip(active, active[1:] + [None]) if not after or after["start"] > c["start"]]
    stops = [c["start"] for c in active[1:]] + [right]
    chords, full = [], []
    for c, stop in zip(active, stops):
        full.append([c["start"] - left, stop - c["start"], c["label"]])
        name = NAMES[(c["root"] + shift) % 12] + simple_quality(c)
        if chords and chords[-1][2] == name:
            chords[-1][1] += stop - c["start"]     # C to C6 is no change in the simple labels
        else:
            chords.append([c["start"] - left, stop - c["start"], name])
    return {
        "input": {"meter": bars[0]["meter"], "ppq": 480, "melody": melody},
        "target": {"chords": chords},
        "meta": {
            "bar": k + 1, "shift": shift, "key_fifths": bars[0]["fifths"], "chords_full": full,
            "lyrics": [n["lyric"] if n["start"] >= left else None for n in notes],
            "held_in": notes[0]["start"] < left, "held_out": notes[-1]["stop"] > right,
        },
    }


def tune(row):
    return json.dumps(row["input"], separators=(",", ":"))


def build():
    manifest = json.loads((RAW / "manifest.json").read_text(encoding="utf-8"))
    songs, excluded, notes_log = {}, [], []
    for f in manifest["files"]:
        try:
            songs[f["id"]] = read_song(RAW / "xml" / f["filename"])
            notes_log += [f"{f['filename']}: {line}" for line in songs[f["id"]]["log"]]
        except ValueError as error:
            excluded.append({"file": f["filename"], "reason": str(error)})

    key_fixes = {i: fix for i, song in songs.items() if (fix := fix_key(song))}
    groups, pairs = group_songs(songs)
    splits = split_songs(songs, groups)
    rows, reasons = {"train": [], "validation": [], "test": []}, Counter()
    for i, song in songs.items():
        first = 1 if song["bars"][0]["written"] < song["bars"][0]["length"] else 0
        seen = set()
        step = 2 if splits[i] == "train" else BARS
        for k in range(first, len(song["bars"]) - BARS + 1, step):
            row = phrase(song, k, reasons)
            if row is None:
                continue
            pair = tune(row) + json.dumps(row["target"])
            if pair in seen:
                reasons["repeat of a phrase in the same song"] += 1
                continue
            seen.add(pair)
            overlap = (k - first) % BARS != 0
            row = {"id": f"pdsa_{i}_b{k + 1:03d}", "song_id": f"pdsa_{i}", "group": f"pdsa_{groups[i]}",
                   "split": splits[i], "source": "Public Domain Song Anthology", "license": "CC0-1.0", **row}
            row["meta"]["overlap"] = overlap
            row["meta"]["key_corrected"] = i in key_fixes
            rows[splits[i]].append(row)

    # The same tune can hide in two different songs. Training gives way to the held-out sets.
    held = {tune(r) for r in rows["validation"] + rows["test"]}
    clean = [r for r in rows["train"] if tune(r) not in held]
    reasons["training phrase also found in validation or test"] = len(rows["train"]) - len(clean)
    rows["train"] = clean

    OUT.mkdir(parents=True, exist_ok=True)
    for name, items in rows.items():
        with open(OUT / f"{name}.jsonl", "w", encoding="utf-8") as f:
            for r in items:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
    with open(OUT / "songs.jsonl", "w", encoding="utf-8") as f:
        for i, song in songs.items():       # full songs with both chord sets, for later work
            f.write(json.dumps({"song_id": f"pdsa_{i}", "split": splits[i], **song}, ensure_ascii=False) + "\n")

    report = {
        "source": manifest["source"], "license": "CC0-1.0", "songs_found": len(manifest["files"]),
        "songs_used": len(songs), "songs_excluded": excluded, "reader_notes": notes_log,
        "same_tune_pairs": [[songs[a]["title"], songs[b]["title"], why] for a, b, why in pairs],
        "phrases_skipped": dict(reasons.most_common()),
        "key_corrections": list(key_fixes.values()),
        "splits": {},
    }
    for name, items in rows.items():
        labels, tempo = Counter(), Counter()
        for r in items:
            for s, d, c in r["target"]["chords"]:
                labels[c] += d
        total = sum(labels.values())
        report["splits"][name] = {
            "songs": len({r["song_id"] for r in items}), "phrases": len(items),
            "phrases_without_overlap": sum(not r["meta"]["overlap"] for r in items),
            "phrases_4_4": sum(r["input"]["meter"] == "4/4" for r in items),
            "meters": dict(Counter(r["input"]["meter"] for r in items).most_common()),
            "distinct_chords": len(labels),
            "chord_time_pct": {k: round(100 * v / total, 1) for k, v in labels.most_common(12)},
            "chords_per_phrase": round(sum(len(r["target"]["chords"]) for r in items) / len(items), 2),
        }
    (OUT / "report.json").write_text(json.dumps(report, indent=1, ensure_ascii=False), encoding="utf-8")
    return report


if __name__ == "__main__":
    print(json.dumps(build(), indent=1, ensure_ascii=False))
