"""Try several prompts on raw Qwen. Pick the winner on TRAINING songs, then score only that one on validation.

  python baseline/compare_prompts.py
"""
import hashlib
import json
from collections import Counter
from pathlib import Path

from huggingface_hub import snapshot_download
from mlx_lm import load as load_model

from metrics import by_song, interval, summary
from qwen import MODEL, REVISION, ask, examples
from simple import always_c, lesson_rule
from textform import RUNS, load

FOLDER = Path(__file__).parent / "prompts"
PROMPTS = ["original", "yours", "concrete"]


def shuffled(rows, salt):
    return sorted(rows, key=lambda r: hashlib.sha256((salt + r["id"]).encode()).hexdigest())


def typical_examples():
    """Four training phrases with 3 to 5 chords, like most of the book. Still picked by a fixed shuffle."""
    pool = shuffled([r for r in load("train") if not r["meta"]["overlap"] and 3 <= len(r["target"]["chords"]) <= 5], "typical")
    chosen = []
    for meter in ("4/4", "3/4", "2/4", "4/4"):
        used = {c["song_id"] for c in chosen}
        chosen.append(next(r for r in pool if r["input"]["meter"] == meter and r["song_id"] not in used))
    return chosen


def tryout_rows(banned, songs=50, each=2):
    taken, rows = Counter(), []
    for r in shuffled([r for r in load("train") if not r["meta"]["overlap"]], "tryout"):
        if r["song_id"] in banned or taken[r["song_id"]] >= each or (r["song_id"] not in taken and len(taken) >= songs):
            continue
        taken[r["song_id"]] += 1
        rows.append(r)
    return rows


def show(name, rows, answers):
    s = summary(c for song in by_song(rows, answers).values() for c in song)
    low, high = interval(rows, answers)
    ok = [a for a in answers if a]
    size = sum(map(len, ok)) / max(1, len(ok))
    print(f"{name:42} {s['exact']:5.1f} ({low:4.1f}-{high:4.1f}) {s['root']:6.1f} {s['not_C_or_G7']:6.1f} "
          f"{s['change_f1']:6.1f} {s['valid']:6.1f} {size:6.1f}", flush=True)
    return s["exact"]


def main():
    old, new = examples(), typical_examples()
    rows = tryout_rows({s["song_id"] for s in old + new})
    model, tokenizer = load_model(snapshot_download(MODEL, revision=REVISION))
    folder = RUNS / "prompts"
    folder.mkdir(parents=True, exist_ok=True)
    print(f"TRYOUT: {len(rows)} phrases from {len({r['song_id'] for r in rows})} training songs, guided answers")
    head = f"{'':42} exact (95% range)    root  rare  chgF1  valid chords/phrase"
    print(head)
    show("always C", rows, [always_c(r["input"]) for r in rows])
    show("Lesson 8 rule", rows, [lesson_rule(r["input"]) for r in rows])
    setups = [(p, "typical examples", new) for p in PROMPTS] + [("original", "old examples", old)]
    setups += [(p, "no examples", []) for p in PROMPTS]
    scores, saved = {}, {}
    for name, kind, shots in setups:
        task = (FOLDER / f"{name}.txt").read_text(encoding="utf-8").strip()
        texts, answers, _ = ask(model, tokenizer, rows, shots, True, task)
        scores[name, kind] = show(f"{name}, {kind}", rows, answers)
        saved[f"{name}, {kind}"] = {"answers": answers, "texts": texts}
        copies = sum(a == s["target"]["chords"] for a in answers for s in shots)
        print(f"   distinct answers {len(set(map(json.dumps, answers)))}, copies of an example {copies}")
    (folder / "tryout.json").write_text(json.dumps({"ids": [r["id"] for r in rows], "runs": saved,
                                                    "typical": [s["id"] for s in new]}))
    name, kind = max(scores, key=scores.get)
    print(f"\nWINNER ON TRAINING SONGS: {name}, {kind}\n\nVALIDATION\n{head}")
    rows = load("validation")
    shots = {"typical examples": new, "old examples": old, "no examples": []}[kind]
    task = (FOLDER / f"{name}.txt").read_text(encoding="utf-8").strip()
    before = json.loads((RUNS / "qwen examples guided.json").read_text())["answers"]
    show("first baseline (original, old, guided)", rows, before)
    for guided in (True, False):
        texts, answers, errors = ask(model, tokenizer, rows, shots, guided, task)
        mode = "guided" if guided else "unguided"
        show(f"{name}, {kind}, {mode}", rows, answers)
        if guided:
            low, high = interval(rows, answers, before)
            print(f"   gain over the first baseline, 95% range {low:+.1f} to {high:+.1f}")
        (RUNS / f"qwen best prompt{' guided' if guided else ''}.json").write_text(json.dumps(
            {"model": MODEL, "revision": REVISION, "prompt": name, "kind": kind, "ids": [r["id"] for r in rows],
             "answers": answers, "texts": texts, "errors": errors, "examples": [s["id"] for s in shots]}))


if __name__ == "__main__":
    main()
