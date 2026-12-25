"""Every number here was worked out by hand in Lesson 7.

If one of these fails after you change code, the lesson tells you which
page explains the expected value.
"""

import copy
import json

import pytest

from accomp import harmony, timing
from accomp.melody import s01
from accomp.patterns import expand, piano_broken
from accomp.planners import rule_planner
from accomp.render import read_midi, verify, write_midi
from accomp.validate import PlanError, parse, sounds_during, validate


@pytest.fixture
def req():
    r = s01()
    r.check()
    return r


@pytest.fixture
def plan_b(req):
    return rule_planner(req, overrides={2: {"piano": "broken"}})


# ---- Q70: seconds -> ticks ----

def test_dawn_quantizes_30ms_early():
    raw = timing.seconds_to_tick(1.23, 100)
    assert raw == 984
    assert timing.quantize(raw) == 960
    assert timing.bar_and_offset(timing.quantize(timing.seconds_to_tick(3.60, 100))) == (2, 960)


def test_rubato_interpolation():
    assert timing.beat_tick(6.9, 6.5, 7.3, 5280) == 5520
    assert timing.beat_tick(6.5, 6.5, 7.3, 5280) == 5280
    assert timing.beat_tick(7.3, 6.5, 7.3, 5280) == 5760


# ---- Q73-74: chord scores ----

@pytest.mark.parametrize("bar,expected", [
    (1, {"C": 1440, "F": 480, "G": 960, "Am": 960}),
    (2, {"C": 0, "F": 1440, "G": 0, "Am": 960}),
    (3, {"C": 480, "F": 0, "G": 1920, "Am": 0}),
    (4, {"C": 1440, "F": 1440, "G": 0, "Am": 1440}),
])
def test_chord_scores_page10(req, bar, expected):
    notes = req.notes_in_bar(bar)
    scores = {}
    for chord in harmony.ORDER:
        scores[chord] = harmony.score(notes, chord)
    assert scores == expected


def test_rule_chooses_C_F_G_C(req):
    chords = []
    for row in rule_planner(req)["bars"]:
        chords.append(row["chord"])
    assert chords == ["C", "F", "G", "C"]


def test_coverage_ignores_rests(req):
    assert harmony.coverage(req.notes_in_bar(1), "C") == 0.75
    assert harmony.coverage(req.notes_in_bar(2), "F") == 1.0


def test_silent_bar_is_an_error():
    with pytest.raises(ValueError):
        harmony.choose([])


# ---- Q80: pattern expansion ----

def test_broken_bar2_page16():
    assert piano_broken(2, "F") == [(1920, 2400, 48), (2400, 2880, 53), (2880, 3360, 57)]


def test_note_counts_page29(req, plan_b):
    edited = copy.deepcopy(plan_b)
    edited["bars"][1]["piano"] = "rest"
    for plan, piano_count in [(rule_planner(req), 12), (plan_b, 12), (edited, 9)]:
        parts = expand(plan)
        assert len(parts["piano"]) == piano_count
        assert len(parts["cello"]) == 4


# ---- Q78: validator, first failing check ----

def repeat_bar_2(plan):
    plan["bars"][2]["bar"] = 2              # 1,2,2,4


def string_bar(plan):
    plan["bars"][1]["bar"] = "2"


def bool_bar(plan):
    plan["bars"][0]["bar"] = True           # True == 1 trap


def unknown_cello_pattern(plan):
    plan["bars"][0]["cello"] = "pluck"


def everyone_rests(plan):
    plan["bars"][1]["piano"] = "rest"
    plan["bars"][1]["cello"] = "rest"


def drop_last_bar(plan):
    plan["bars"].pop()                      # only 3 bars


@pytest.mark.parametrize("mutate,check", [
    (repeat_bar_2, "order"),
    (string_bar, "shape"),
    (bool_bar, "shape"),
    (unknown_cello_pattern, "vocabulary"),
    (everyone_rests, "ensemble"),
    (drop_last_bar, "order"),
])
def test_validator_catches(req, plan_b, mutate, check):
    plan = copy.deepcopy(plan_b)
    mutate(plan)
    with pytest.raises(PlanError) as e:
        validate(plan, req)
    assert e.value.check == check


def test_duplicate_keys_rejected():
    with pytest.raises(PlanError) as e:
        parse('{"bars": [], "bars": []}')
    assert e.value.check == "parse"


def test_truncated_json_rejected():
    with pytest.raises(PlanError) as e:
        parse('{"bars": [{"bar": 1')
    assert e.value.check == "parse"


# ---- Q72, Q78-79: singer constraints ----

def test_sounds_during_half_open():
    assert not sounds_during([(2880, 3360, 57)], 3360, 3840)
    assert sounds_during([(1920, 3840, 57)], 3360, 3840)


def test_beat4_silence_A_fails_B_passes(req, plan_b):
    req.constraints = [{"part": "piano", "rule": "silence", "bar": 2, "from_beat": 4}]
    with pytest.raises(PlanError):
        validate(rule_planner(req), req)        # A holds the block chord through beat 4
    validate(plan_b, req)                       # B releases at 3360


def test_no_attack_vs_silence_differ(req):
    """Version A has no NEW attack on beat 4 but still SOUNDS there (page 14)."""
    req.constraints = [{"part": "piano", "rule": "no_attack", "bar": 2, "from_beat": 4}]
    validate(rule_planner(req), req)


def test_repair_trace_page15(req, plan_b):
    req.constraints = [{"part": "piano", "rule": "silence", "bar": 2, "from_beat": 1, "to_beat": 5}]
    with pytest.raises(PlanError) as e:
        validate(plan_b, req)
    assert e.value.details["observed_attacks"] == [1920, 2400, 2880]
    fixed = copy.deepcopy(plan_b)
    fixed["bars"][1]["piano"] = "rest"
    parts = validate(fixed, req)
    assert (1920, 3840, 41) in parts["cello"]  # F2 still held


def test_lyric_anchor_window(req):
    req.constraints = [{"part": "piano", "rule": "no_attack", "anchor": "n10", "length_ticks": 480}]
    with pytest.raises(PlanError):
        validate(rule_planner(req), req)        # block chord attacks at 5760


# ---- Q81-82: MIDI round trip ----

def test_round_trip(tmp_path, req, plan_b):
    path = str(tmp_path / "B.mid")
    parts = validate(plan_b, req)
    write_midi(path, req, parts)
    verify(path, req, parts)

    # independent check straight from page 18
    piano = read_midi(path)["parts"]["piano"]
    hits = []
    for start, stop, pitch, channel, velocity in piano:
        if 1920 <= start < 3840:
            hits.append((start, pitch))
    assert hits == [(1920, 48), (2400, 53), (2880, 57)]
    for end in read_midi(path)["ends"].values():
        assert end == 7680


def test_reattack_same_pitch_at_barline(tmp_path, req):
    """C3 ends at 1920 and restarts at 1920 (C -> F). Release must come first."""
    path = str(tmp_path / "A.mid")
    parts = validate(rule_planner(req), req)
    write_midi(path, req, parts)
    c3_spans = []
    for start, stop, pitch, channel, velocity in read_midi(path)["parts"]["piano"]:
        if pitch == 48:
            c3_spans.append((start, stop))
    assert (0, 1920) in c3_spans
    assert (1920, 3840) in c3_spans
