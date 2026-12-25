"""Run the S01 pipeline.

  python s01.py                 regenerate A.mid/A.json and B.mid/B.json
  python s01.py my_plan.json    validate a hand-edited plan -> custom.mid

Nothing is written unless validation passes, so an old custom.mid can
outlive a failed run. Always read the terminal result first.
"""

import json
import sys
import time

from accomp.melody import s01
from accomp.patterns import PATTERN_VERSION
from accomp.planners import rule_planner
from accomp.render import verify, write_midi
from accomp.validate import PlanError, parse, validate


def build(name, plan, request):
    start_time = time.perf_counter()
    parts = validate(plan, request)
    write_midi(name + ".mid", request, parts)
    verify(name + ".mid", request, parts)
    elapsed_ms = (time.perf_counter() - start_time) * 1000

    counts = {"guide": len(request.notes)}
    for part in parts:
        counts[part] = len(parts[part])

    chord_names = []
    for row in plan["bars"]:
        chord_names.append(row["chord"])
    chords = " ".join(chord_names)

    print(f"{name}.mid  OK  chords: {chords}  notes: {counts}  ({elapsed_ms:.1f} ms)")


def main(argv):
    request = s01()
    request.check()

    # A plan file was given: check it and render it as custom.mid
    if len(argv) > 1:
        filename = argv[1]
        try:
            with open(filename) as f:
                plan = parse(f.read())
            build("custom", plan, request)
        except PlanError as e:
            print(f"REJECTED {filename}: {e}")
            print(json.dumps(e.details))
            return 1
        return 0

    # No plan file: regenerate the two lesson versions
    versions = {
        "A": rule_planner(request),                                      # block everywhere
        "B": rule_planner(request, overrides={2: {"piano": "broken"}}),  # breath after "here"
    }
    for name in versions:
        plan = versions[name]
        with open(name + ".json", "w") as f:          # the plan, exactly as validated
            json.dump(plan, f, indent=2)
        meta = {"request_id": request.id, "planner": "rule",
                "pattern_version": PATTERN_VERSION}
        with open(name + ".meta.json", "w") as f:     # provenance lives beside it
            json.dump(meta, f, indent=2)
        build(name, plan, request)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
