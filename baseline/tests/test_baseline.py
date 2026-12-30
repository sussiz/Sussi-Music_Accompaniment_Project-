"""Run from the project root: python -m pytest baseline -q"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import metrics  # noqa: E402
import simple  # noqa: E402
import textform as T  # noqa: E402

needs_data = pytest.mark.skipif(not (T.DATA / "train.jsonl").exists(), reason="build song_data first")
X = {"meter": "4/4", "ppq": 480, "melody": [[0, 2400, 64], [2400, 160, 67], [5760, 960, 72]]}


def test_prompt_shows_held_notes_silence_and_triplets():
    assert T.prompt(X) == "Meter 4/4\n1| 0 E4 16\n2| 0 ~E4 4, 4 G4 1.33\n3| -\n4| 0 C5 8\nChords:\n"


def test_answer_round_trip():
    chords = [[0, 2880, "C"], [2880, 960, "G7"], [3840, 3840, "Bbm"]]
    text = T.answer(chords, "4/4")
    assert text == "1| 0 C\n2| 0 C, 8 G7\n3| 0 Bbm\n4| 0 Bbm"
    assert T.parse(text, "4/4") == chords


@pytest.mark.parametrize("bad", [
    "", "1| 0 C\n2| 0 C\n3| 0 C", "1| 0 C\n2| 0 C\n4| 0 C\n3| 0 C", "1| 0 H\n2| 0 C\n3| 0 C\n4| 0 C",
    "1| 4 C\n2| 0 C\n3| 0 C\n4| 0 C", "1| 0 C, 16 F\n2| 0 C\n3| 0 C\n4| 0 C",
    "1| 0 C, 8 F, 4 G\n2| 0 C\n3| 0 C\n4| 0 C", "1| 0 E#dim\n2| 0 C\n3| 0 C\n4| 0 C"])
def test_bad_answers_are_refused(bad):
    with pytest.raises(T.BadAnswer):
        T.parse(bad, "4/4")


@needs_data
@pytest.mark.parametrize("split", ["train", "validation"])
def test_every_label_survives_the_text_format(split):
    for r in T.load(split):
        assert T.parse(T.answer(r["target"]["chords"], r["input"]["meter"]), r["input"]["meter"]) == r["target"]["chords"], r["id"]


def test_test_split_is_locked():
    with pytest.raises(ValueError, match="closed"):
        T.load("test")


def test_scores():
    want = [[0, 1000, "C"], [1000, 1000, "Dm"]]
    s = metrics.summary([metrics.phrase_counts(want, [[0, 1000, "C"], [1000, 500, "D7"], [1500, 500, "Dm"]])])
    assert (s["exact"], s["root"], s["not_C_or_G7"], s["valid"]) == (75, 100, 50, 100)
    assert s["change_f1"] == pytest.approx(200 / 3)
    assert metrics.summary([metrics.phrase_counts(want, None)])["exact"] == 0
    assert metrics.summary([metrics.phrase_counts(want, want)])["change_f1"] == 100


def test_flat_roots_are_not_confused_with_naturals():
    assert [metrics.split_root(c) for c in ("Bb7", "Bdim", "F#m", "C")] == ["Bb", "B", "F#", "C"]


def test_lesson_rule_handles_silent_bars():
    got = simple.lesson_rule(X)
    assert sum(d for _, d, _ in got) == 7680
    assert simple.lesson_rule({**X, "melody": [[5760, 960, 65]]})[0][2] == "C"


def test_chord_table_learns_a_toy_pattern():
    rows = [{"input": {"meter": "4/4", "melody": [[0, 3840, 64], [3840, 3840, 71]]},
             "target": {"chords": [[0, 3840, "C"], [3840, 3840, "G7"]]}}] * 20
    assert simple.ChordTable(rows)(rows[0]["input"]) == rows[0]["target"]["chords"]
