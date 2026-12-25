"""Read back S01 variants and challenge the edit boundary."""
import json
import pytest

from accomp.render import read_midi
from lesson8_edit import EDIT, LEFT, RIGHT, demo, failed_checks, release_early


def test_three_exports_and_two_injected_faults(tmp_path, capsys):
    output = tmp_path / "take1"
    demo(output)
    assert "PASS 5/5" in capsys.readouterr().out
    assert json.loads((output / "edit.json").read_text()) == EDIT
    a, b, c = [read_midi(output / f"{name}.mid")["parts"] for name in "ABC"]
    assert failed_checks(a, a) == {"silence"}
    assert failed_checks(a, b) == {"before"}
    assert failed_checks(a, c) == set()
    assert sorted(n for n in c["piano"] if n[0] == 1920) == [
        (1920, 3360, pitch, 1, 52) for pitch in (48, 53, 57)
    ]
    with pytest.raises(FileExistsError):
        demo(output)


def test_reject_crossing_note_and_a_hidden_reattack():
    held = (LEFT - 10, RIGHT + 10, 48)
    with pytest.raises(ValueError, match="both boundaries"):
        release_early({"piano": [held]}, EDIT)
    split = [(LEFT - 10, LEFT, 48), (RIGHT, RIGHT + 10, 48)]
    assert failed_checks({"piano": [held]}, {"piano": split}) == {"after"}


def test_new_attacks_are_out_of_scope():
    with pytest.raises(ValueError, match="new attack"):
        release_early({"piano": [(LEFT, RIGHT, 48)]}, EDIT)


def test_locked_notes_keep_channel_velocity_and_multiplicity():
    note = (1920, RIGHT, 41, 2, 56)
    old = {"piano": [], "cello": [note]}
    for changed in [[note, note], [(*note[:3], 1, 56)], [(*note[:4], 57)]]:
        assert failed_checks(old, {**old, "cello": changed}) == {"locked"}


def test_reject_other_targets_extra_keys_and_float_ticks():
    for change in [{"part": "cello"}, {"extra": 1}, {"start_tick": 3360.0}]:
        with pytest.raises(ValueError):
            release_early({"piano": []}, {**EDIT, **change})
