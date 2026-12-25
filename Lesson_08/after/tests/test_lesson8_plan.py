from copy import deepcopy
import json

import pytest
from lesson8_plan import EXAMPLES, bar_ticks, bridge, checked_plan, intervals


def example(name):
    return json.loads((EXAMPLES / f"{name}.json").read_bytes())


def test_meter_and_tie():
    assert [bar_ticks(m,480) for m in ("4/4","3/4","6/8")] == [1920,1440,1440]
    assert intervals([[4800,1920,60]],7680,"melody") == [(4800,6720,60)]


def test_segments_survive_without_fabricated_labels():
    row = example("pdsa_3790_m001")
    before = deepcopy(row)
    plan, _, spans = checked_plan(row["input"], row["target"], "chords")
    assert plan["schema"] == "harmony.v2" and spans[-1][:2] == (6720,7680)
    assert "piano" not in plan and "cello" not in plan
    assert bridge(row)[0] == ["mid-bar boundary", "symbol", "cross-bar note"]
    assert row == before


def test_vertical_piano_chord_is_legal():
    row = example("os_lc6989204_0011")
    plan, _, notes = checked_plan(row["input"], row["target"], "piano")
    assert plan["schema"] == "piano.v2" and len(notes) == 88
    assert notes[0][0] == notes[1][0] == 0
    assert bridge(row)[1] is None
    with pytest.raises(ValueError, match="matching task"):
        checked_plan(row["input"], row["target"], "chords")


def test_only_three_training_examples_fit_the_bridge():
    passed = [p.stem for p in EXAMPLES.glob("*.json") if bridge(example(p.stem))[1]]
    assert sorted(passed) == ["pdsa_3847_m018","pdsa_4119_m002","pdsa_4119_m006"]
    assert bridge(example("pdsa_4148_m010"))[0] == ["cross-bar note"]


@pytest.mark.parametrize("bad", [
    [[0,100,"C"], [101,99,"G"]],       # gap
    [[0,100,"C"], [99,101,"G"]],       # overlap
    [[0,199,"C"]],                     # short tail
    [[0,201,"C"]],                     # overshoot
    [[0,0,"C"], [0,200,"G"]],          # zero duration
    [[False,200,"C"]],                 # booleans are not ticks
    [[0,200,""]],                      # missing symbol
])
def test_corrupt_chords_are_rejected(bad):
    with pytest.raises(ValueError):
        intervals(bad,200,"chords")
