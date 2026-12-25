"""Review reproductions. Remove each xfail marker when its contract is met."""

import pytest
from mido import Message, MetaMessage, MidiFile

from accomp.melody import s01
from accomp.midi_input import load_melody
from accomp.planners import rule_planner
from accomp.render import verify, write_midi
from accomp.validate import PlanError, validate


@pytest.mark.xfail(strict=True, raises=TypeError, reason="Pattern lookup leaks TypeError")
def test_model_array_is_a_structured_plan_error():
    request = s01()
    plan = rule_planner(request)
    plan["bars"][0]["piano"] = []
    with pytest.raises(PlanError) as exc:
        validate(plan, request)
    assert exc.value.check == "shape"


@pytest.mark.xfail(strict=True, raises=pytest.fail.Exception, reason="Ensemble is ignored")
def test_piano_only_request_rejects_sounding_cello():
    request = s01()
    request.ensemble = ["piano"]
    plan = rule_planner(request, cello="root")
    with pytest.raises(PlanError):
        validate(plan, request)


@pytest.mark.parametrize("case", ["meter", "unterminated_note"])
@pytest.mark.xfail(strict=True, raises=pytest.fail.Exception, reason="Bad input silently accepted")
def test_fixed_meter_import_rejects_unsupported_input(tmp_path, case):
    path = tmp_path / "input.mid"
    midi = MidiFile(type=0, ticks_per_beat=480)
    track = midi.add_track()
    if case == "meter":
        track.append(MetaMessage("time_signature", numerator=3, denominator=4))
    track.append(Message("note_on", note=60))
    track.append(Message("note_off", note=60, time=480))
    if case == "unterminated_note":
        track.append(Message("note_on", note=61))
    midi.save(path)
    with pytest.raises(ValueError):
        load_melody(str(path), "input")


@pytest.mark.parametrize("event", ["program_change", "time_signature"])
@pytest.mark.xfail(strict=True, raises=pytest.fail.Exception, reason="Read-back ignores playback metadata")
def test_verify_rejects_modified_export(tmp_path, event):
    request = s01()
    parts = validate(rule_planner(request), request)
    path = tmp_path / "export.mid"
    write_midi(path, request, parts)
    verify(path, request, parts)
    midi = MidiFile(path)
    if event == "program_change":
        track = next(t for t in midi.tracks if t.name == "piano")
        next(m for m in track if m.type == event).program = 40
    else:
        next(m for m in midi.tracks[0] if m.type == event).numerator = 3
    midi.save(path)
    with pytest.raises((AssertionError, ValueError)):
        verify(path, request, parts)
