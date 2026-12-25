"""Lesson 8. Check four-bar labels in memory. Never rewrite the source or infer missing labels."""
from collections import Counter
from copy import deepcopy
import json
from pathlib import Path
import re
import sys
from zipfile import ZipFile

from accomp.harmony import ORDER
from accomp.melody import Note, Request
from accomp.validate import validate

EXAMPLES = Path(__file__).resolve().parent / "examples"


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def bar_ticks(meter, ppq):
    require(type(ppq) is int and ppq > 0, "positive integer PPQ required")
    require(isinstance(meter, str) and re.fullmatch(r"[1-9]\d*/[1-9]\d*", meter), "bad meter")
    n, d = map(int, meter.split("/"))
    ticks, remainder = divmod(4 * ppq * n, d)
    require(not remainder and d & (d-1) == 0, "unrepresentable meter")
    return ticks


def intervals(rows, total, kind):
    """External start + duration -> internal half-open [start, stop)."""
    require(kind in ("melody", "piano", "chords"), "unknown event type")
    require(isinstance(rows, list) and rows, f"{kind} needs events")
    result = []
    last_stop = 0
    for i, event in enumerate(rows):
        where = f"{kind}[{i}]"
        require(isinstance(event, list) and len(event) == 3, f"{where} expected a triple")
        start, duration, value = event
        require(type(start) is int and type(duration) is int, f"{where} integer ticks required")
        stop = start + duration
        require(0 <= start < stop <= total, f"{where} out of bounds")
        if kind == "chords":
            require(isinstance(value, str) and value.strip(), f"{where} missing symbol")
            require(start == last_stop, f"{where} expected start {last_stop}, got {start}")
        else:
            require(type(value) is int and 0 <= value <= 127, f"{where} bad pitch")
            if kind == "melody":
                require(start >= last_stop, f"{where} melody overlaps or is out of order")
        result.append((start, stop, value))
        last_stop = stop
    if kind == "chords":
        require(last_stop == total, f"chords end at {last_stop}, expected {total}")
    return result


def checked_plan(x, answer, task):
    """The caller supplies the clock and task. The answer contains a single target."""
    require(isinstance(x, dict) and set(x) == {"meter", "ppq", "melody"}, "input fields")
    bar = bar_ticks(x["meter"], x["ppq"])
    total = 4 * bar
    melody = intervals(x["melody"], total, "melody")
    require(task in ("chords", "piano"), "unknown task")
    require(isinstance(answer, dict) and set(answer) == {task}, "one matching task required")
    events = intervals(answer[task], total, task)
    result = {"schema": "harmony.v2" if task == "chords" else "piano.v2",
              "meter": x["meter"], "ppq": x["ppq"], "total_ticks": total,
              task: deepcopy(answer[task])}
    return result, melody, events


def task_for(row):
    """For offline evaluation only. Never put source IDs into the model prompt."""
    prefix = row["score_id"].split("_", 1)[0]
    require(prefix in ("pdsa", "os"), "unknown source")
    return {"pdsa": "chords", "os": "piano"}[prefix]


def bridge(row):
    """Conservative v1 reference check. Only use the lab template where it fits."""
    plan, melody, chords = checked_plan(row["input"], row["target"], task_for(row))
    if plan["schema"] != "harmony.v2":
        return ["piano labels only"], None
    bar = plan["total_ticks"] // 4
    reasons = []
    if (plan["meter"], plan["ppq"]) != ("4/4", 480):
        reasons.append("clock")
    if any(s % bar for s,e,c in chords):
        reasons.append("mid-bar boundary")
    if any(c not in ORDER for s,e,c in chords):
        reasons.append("symbol")
    if any(s // bar != (e-1) // bar for s,e,p in melody):
        reasons.append("cross-bar note")
    if reasons:
        return reasons, None
    # Only this optional demonstration assigns the classroom patterns, key and tempo.
    notes = [Note(str(i), s//bar+1, s%bar, e-s, p) for i,(s,e,p) in enumerate(melody)]
    request = Request(row["id"], "C", 100, 4, notes)
    request.check()
    bars = []
    for b in range(4):
        symbol = next(c for s,e,c in chords if s <= b*bar < e)
        bars.append({"bar": b+1, "chord": symbol, "piano": "block", "cello": "root"})
    v1 = {"bars": bars}
    validate(v1, request)
    return [], v1


def report(source, folder):
    counts = Counter()
    ids = set()
    for row in source:
        plan, _, _ = checked_plan(row["input"], row["target"], task_for(row))
        kind = plan["schema"]
        counts[kind] += 1
        reasons, old = bridge(row)
        if kind == "harmony.v2" and plan["meter"] == "4/4":
            counts["4/4 chords"] += 1
            if "mid-bar boundary" not in reasons:
                counts["on grid"] += 1
                if "symbol" not in reasons:
                    counts["v1 symbols on grid"] += 1
        if old:
            counts["v1 bridge"] += 1
            ids.add(row["score_id"])
        if folder:
            print(row["id"], kind, plan["total_ticks"], ", ".join(reasons) or "v1 bridge OK")
    print(dict(counts), "bridge score IDs", len(ids))


if __name__ == "__main__":
    if len(sys.argv) == 1:
        report((json.loads(p.read_bytes()) for p in sorted(EXAMPLES.glob("*.json"))), True)
    elif len(sys.argv) == 2:
        with ZipFile(sys.argv[1]) as z:
            def training_rows():
                for name in ("pdsa", "openscore"):
                    with z.open(f"Melody_Accompaniment_v1/{name}/train.jsonl") as f:
                        for line in f:
                            yield json.loads(line)
            report(training_rows(), False)
    else:
        raise SystemExit("python lesson8_plan.py [Melody_Accompaniment_v1.zip]")
