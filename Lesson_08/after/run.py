import sys
from pathlib import Path

from accomp.midi_input import load_melody
from accomp.planners import rule_planner
from accomp.render import verify, write_midi
from accomp.validate import validate

path = Path(sys.argv[1])
request = load_melody(str(path), path.stem)
plan = rule_planner(request)
parts = validate(plan, request)
out = f"{path.stem}_rule.mid"
write_midi(out, request, parts)
verify(out, request, parts)
print(out, "OK  chords:", " ".join(r["chord"] for r in plan["bars"]))