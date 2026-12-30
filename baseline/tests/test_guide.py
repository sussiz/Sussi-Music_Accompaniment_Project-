"""The guided mode must allow every valid answer shape and nothing else. No model needed."""
import sys
from pathlib import Path

import pytest

pytest.importorskip("mlx_lm")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import textform as T  # noqa: E402
from qwen import Guide  # noqa: E402


@pytest.mark.parametrize("meter,good", [
    ("4/4", "1| 0 C\n2| 0 C, 8 G7\n3| 0 Bbm\n4| 0 F#dim, 4 D, 12 G7"),
    ("3/4", "1| 0 C, 8 G7\n2| 0 C\n3| 0 F\n4| 0 C"),
    ("6/8", "1| 0 C, 6 G7\n2| 0 C\n3| 0 F\n4| 0 C, 10 G7")])
def test_guide_accepts_good_answers(meter, good):
    assert Guide.pattern(meter).fullmatch(good)
    assert sum(d for _, d, _ in T.parse(good, meter)) == 4 * T.bar_ticks(meter)


@pytest.mark.parametrize("bad", ["1| 0 C5", "1| 4 C", "1| 0 C, 8 G7, 4 F", "1| 0 C, 16 G7", "1| 0 Cmaj", "2| 0 C"])
def test_guide_blocks_bad_starts(bad):
    assert not Guide.pattern("4/4").fullmatch(bad, partial=True)
