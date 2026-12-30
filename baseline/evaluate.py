"""Score every method on the same validation songs.

  python baseline/evaluate.py            simple baselines, plus any saved Qwen answers in data/runs
"""
import hashlib
import json

from metrics import by_song, interval, summary
from simple import ChordTable, always_c, lesson_rule
from textform import RUNS, load


def table_weight(rows):
    """Choose the statistical model's one setting on a slice of TRAINING songs, not on validation."""
    inner = lambda r: hashlib.sha256(("tune" + r["song_id"]).encode()).digest()[0] < 51
    fit, check = [r for r in rows if not inner(r)], [r for r in rows if inner(r) and not r["meta"]["overlap"]]
    score = {}
    for w in (0.1, 0.2, 0.3, 0.4, 0.5, 0.7, 1.0):
        model = ChordTable(fit, w)
        answers = [model(r["input"]) for r in check]
        score[w] = summary(c for s in by_song(check, answers).values() for c in s)["exact"]
    return max(score, key=score.get), score


def line(name, rows, answers):
    s = summary(c for song in by_song(rows, answers).values() for c in song)
    low, high = interval(rows, answers)
    return (f"{name:22} {s['exact']:6.1f} ({low:4.1f}-{high:4.1f}) {s['root']:7.1f} {s['not_C_or_G7']:9.1f} "
            f"{s['change_f1']:9.1f} {s['valid']:7.1f}")


def main():
    train, rows = load("train"), load("validation")
    path = RUNS / "simple.json"
    if path.exists():
        answers = json.loads(path.read_text())
    else:
        weight, tried = table_weight(train)
        print("statistical model weight", weight, {k: round(v, 1) for k, v in tried.items()})
        table = ChordTable(train, weight)
        answers = {"always C": [always_c(r["input"]) for r in rows],
                   "Lesson 8 rule": [lesson_rule(r["input"]) for r in rows],
                   "statistical model": [table(r["input"]) for r in rows]}
        RUNS.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(answers))
    for p in sorted(RUNS.glob("qwen*.json")):
        saved = json.loads(p.read_text())
        if [i for i in saved["ids"]] != [r["id"] for r in rows]:
            raise ValueError(f"{p.name} was made from different phrases")
        answers[p.stem] = saved["answers"]
    head = f"{'':22} {'exact % (95% range)':>19} {'root %':>7} {'not C/G7':>9} {'change F1':>9} {'valid':>7}"
    print(f"{len(rows)} phrases, {len({r['song_id'] for r in rows})} validation songs\n{head}")
    for name, a in answers.items():
        print(line(name, rows, a))
    keep = [i for i, r in enumerate(rows) if r["input"]["meter"] == "4/4"]
    print("\n4/4 only\n" + head)
    for name, a in answers.items():
        print(line(name, [rows[i] for i in keep], [a[i] for i in keep]))
    print("\nGain over the statistical model, exact % (95% range)")
    for name, a in answers.items():
        if name.startswith("qwen"):
            low, high = interval(rows, a, answers["statistical model"])
            print(f"{name:22} {low:+.1f} to {high:+.1f}")


if __name__ == "__main__":
    main()
