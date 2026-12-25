"""Lesson 8. Apply one precise edit to the supplied S01 version A.

Run python lesson8_edit.py NEW_DIRECTORY. The check concerns written note
events only. It cannot measure pedal resonance or an acoustic release tail.
"""
import argparse
from collections import Counter
import json
from pathlib import Path

from accomp.melody import s01
from accomp.planners import rule_planner
from accomp.render import read_midi, verify, write_midi
from accomp.validate import parse, validate

LEFT, RIGHT = 3360, 3840
EDIT = {
    "request_id": "S01", "op": "release_early", "part": "piano",
    "start_tick": LEFT, "end_tick": RIGHT,
}


def release_early(parts, edit):
    """Use validated S01 parts. Only a held piano note may be shortened."""
    if edit != EDIT or any(type(edit[k]) is not type(v) for k, v in EDIT.items()):
        raise ValueError("Expected the exact S01 piano edit with integer ticks")
    piano = []
    for start, stop, pitch in parts["piano"]:
        if start < RIGHT and stop > LEFT:  # overlaps [LEFT, RIGHT)
            if start >= LEFT:
                raise ValueError("Removing a new attack requires a different edit")
            if stop > RIGHT:
                raise ValueError("Note crosses both boundaries. Do not reattack it.")
            stop = LEFT
        piano.append((start, stop, pitch))
    return {**parts, "piano": piano}


def failed_checks(original, candidate):
    """Compare read-back parts independently of the code that edited them."""
    def before(notes):
        # Clip the end of a held note so an allowed early release can pass.
        return Counter((s, min(e, LEFT), *attrs) for s, e, *attrs in notes if s < LEFT)

    def after(notes):
        # Keep the real onset. Clipping it could hide a new attack at RIGHT.
        return Counter(note for note in notes if note[1] > RIGHT)

    old, new = original["piano"], candidate["piano"]
    checks = {
        "no_attack": not any(LEFT <= s < RIGHT for s, *_ in new),
        "silence": not any(s < RIGHT and e > LEFT for s, e, *_ in new),
        "before": before(old) == before(new),
        "after": after(old) == after(new),
        "locked": original.keys() == candidate.keys() and all(
            Counter(original[k]) == Counter(candidate[k]) for k in original if k != "piano"
        ),
    }
    return {name for name, passed in checks.items() if not passed}


def demo(directory):
    request = s01()
    request.check()
    a = validate(rule_planner(request), request)
    b = validate(rule_planner(request, overrides={2: {"piano": "broken"}}), request)
    command = json.dumps(EDIT, indent=2) + "\n"
    c = release_early(a, parse(command))

    directory.mkdir(parents=True, exist_ok=False)
    (directory / "edit.json").write_text(command, encoding="utf-8")
    exports = {}
    for name, parts in (("A", a), ("B", b), ("C", c)):
        path = directory / f"{name}.mid"
        write_midi(path, request, parts)
        verify(path, request, parts)
        exports[name] = read_midi(path)["parts"]

    original, broken, edited = (exports[name] for name in "ABC")
    # Inject two faults into copies in memory. Keep all three MIDI files intact.
    late = edited["piano"].copy()
    i = next(i for i, note in enumerate(late) if note[1] == LEFT)
    s, e, *attrs = late[i]
    late[i] = (s, e + 1, *attrs)
    cases = [
        ("A", original, {"silence"}),
        ("B", broken, {"before"}),
        ("C", edited, set()),
        ("Late release", {**edited, "piano": late}, {"silence"}),
        ("Missing cello note", {**edited, "cello": edited["cello"][1:]}, {"locked"}),
    ]
    for label, candidate, expected in cases:
        failed = failed_checks(original, candidate)
        if failed != expected:
            raise AssertionError(f"{label} unexpected result {failed}")
        print(label, "failed checks =", sorted(failed))
    print("PASS 5/5 cases matched expectations")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="New output directory")
    demo(parser.parse_args().directory)
