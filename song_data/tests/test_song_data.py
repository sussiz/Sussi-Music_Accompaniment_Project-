"""Run from the project root: python -m pytest song_data -q"""
import json
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "song_data"))
import build  # noqa: E402
from musicxml import read_song, to_ticks  # noqa: E402

DATA = ROOT / "data" / "processed" / "pdsa"
XML = ROOT / "data" / "raw" / "pdsa" / "xml"
needs_data = pytest.mark.skipif(not (DATA / "train.jsonl").exists(), reason="run download.py and build.py first")


def note(pitch, duration, tie=()):
    body = "<rest/>" if pitch is None else f"<pitch><step>{pitch[0]}</step><octave>{pitch[1]}</octave></pitch>"
    return f"<note>{body}<duration>{duration}</duration>{''.join(f'<tie type={t!r}/>' for t in tie)}</note>"


def chord(step, kind="major", extra=""):
    return f"<harmony><root><root-step>{step}</root-step></root><kind>{kind}</kind>{extra}</harmony>"


def write(tmp_path, *bars, fifths=0, beats=4):
    head = (f"<attributes><divisions>256</divisions><key><fifths>{fifths}</fifths></key>"
            f"<time><beats>{beats}</beats><beat-type>4</beat-type></time></attributes>")
    body = "".join(f"<measure>{head if i == 0 else ''}{b}</measure>" for i, b in enumerate(bars))
    path = tmp_path / "x.xml"
    path.write_text(f"<score-partwise><part>{body}</part></score-partwise>")
    return path


def test_tie_across_bar_is_one_note(tmp_path):
    song = read_song(write(tmp_path, chord("C") + note("C4", 1024, ["start"]), note("C4", 1024, ["stop"])))
    assert [(n["start"], n["stop"], n["pitch"]) for n in song["notes"]] == [(0, 3840, 60)]


def test_same_pitch_without_tie_stays_two_notes(tmp_path):
    assert len(read_song(write(tmp_path, note("C4", 1024), note("C4", 1024)))["notes"]) == 2


def test_pickup_sits_at_end_of_its_bar(tmp_path):
    song = read_song(write(tmp_path, note("G4", 256), chord("C") + note("C4", 1024), note("C4", 1024)))
    assert (song["notes"][0]["start"], song["notes"][1]["start"]) == (1440, 1920)


def test_bar_of_wrong_length_is_rejected(tmp_path):
    with pytest.raises(ValueError, match="longer"):
        read_song(write(tmp_path, note("C4", 1024), beats=3))
    with pytest.raises(ValueError, match="shorter"):
        read_song(write(tmp_path, note("C4", 1024), note("C4", 512), note("C4", 1024)))


def test_triplet_rounding_is_repaired():
    assert [to_ticks(x, 256) for x in (85, 171, 256)] == [160, 320, 480]


@pytest.mark.parametrize("fifths,shift", [(0, 0), (1, 5), (-1, -5), (2, -2), (-3, -3), (-6, 6), (3, 3)])
def test_key_shift(fifths, shift):
    assert build.key_shift(fifths) == shift
    assert (7 * fifths + shift) % 12 == 0


def test_flat_five_minor_counts_as_diminished():
    c = {"kind": "minor-seventh", "degrees": [(5, -1, "alter")]}
    assert build.simple_quality(c) == "dim"
    assert build.simple_quality({**c, "degrees": []}) == "m"


def test_endings_and_chord_merge(tmp_path):
    first = '<barline><ending number="1" type="start"/></barline>'
    second = '<barline><ending number="2" type="start"/></barline>'
    bar = note("C4", 512) + note("D4", 512)
    song = read_song(write(tmp_path, chord("C") + bar, chord("C", "major-sixth") + bar, bar,
                           first + bar, second + bar, bar))
    reasons = build.Counter()
    assert build.phrase(song, 0, reasons)["target"]["chords"] == [[0, 7680, "C"]]
    assert build.phrase(song, 1, reasons) is None
    assert "endings" in next(iter(reasons))


def fake_song(fifths, pitches, last_root):
    notes = [{"start": 480 * i, "stop": 480 * (i + 1), "pitch": p} for i, p in enumerate(pitches)]
    return {"title": "x", "bars": [{"fifths": fifths}], "notes": notes,
            "chords": [{"root": last_root, "kind": "major", "degrees": []}]}


def test_wrong_key_is_corrected_only_with_both_clues():
    f_major = [65, 67, 69, 70, 72, 70, 69, 65]
    assert build.fix_key(fake_song(2, f_major, 5))["used"] == -1       # labelled D, really F
    assert build.fix_key(fake_song(2, f_major, 4)) is None             # last chord disagrees
    assert build.fix_key(fake_song(-1, f_major, 5)) is None            # already right


@needs_data
def test_matches_all_lesson_8_examples():
    """Independent answer key: six phrases extracted by someone else from the same files."""
    files = {f["id"]: f["filename"] for f in json.loads((XML.parent / "manifest.json").read_text())["files"]}
    examples = sorted((ROOT / "Lesson_08" / "after" / "examples").glob("pdsa_*.json"))
    assert len(examples) == 6
    for path in examples:
        want = json.loads(path.read_text())
        song = read_song(XML / files[int(want["score_id"].split("_")[1])])
        got = []
        for k in range(len(song["bars"]) - 3):
            row = build.phrase(song, k, build.Counter())
            if row:
                back = [[s, d, p - row["meta"]["shift"]] for s, d, p in row["input"]["melody"]]
                got.append((back, row["meta"]["chords_full"]))
        assert (want["input"]["melody"], want["target"]["chords"]) in got, path.name


@needs_data
def test_rows_pass_the_lesson_8_checker():
    code = ("import json,sys; from lesson8_plan import checked_plan\n"
            "n = 0\n"
            "for f in sys.argv[1:]:\n"
            "    for line in open(f, encoding='utf-8'):\n"
            "        r = json.loads(line); checked_plan(r['input'], r['target'], 'chords'); n += 1\n"
            "print(n)")
    files = [str(DATA / f"{s}.jsonl") for s in ("train", "validation", "test")]
    done = subprocess.run([sys.executable, "-B", "-c", code, *files], cwd=ROOT / "Lesson_08" / "after",
                          capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    assert int(done.stdout) == sum(len(open(f, encoding="utf-8").readlines()) for f in files)


@needs_data
def test_splits_do_not_leak():
    where, tunes, ids = defaultdict(set), defaultdict(set), []
    for split in ("train", "validation", "test"):
        for line in open(DATA / f"{split}.jsonl", encoding="utf-8"):
            r = json.loads(line)
            assert r["split"] == split and r["license"] == "CC0-1.0"
            assert split == "train" or not r["meta"]["overlap"]
            assert set(r["input"]) == {"meter", "ppq", "melody"}      # no title, no song id
            where[r["group"]].add(split)
            tunes[build.tune(r)].add(split)
            ids.append(r["id"])
    assert len(ids) == len(set(ids))
    assert all(len(s) == 1 for s in where.values())
    assert not [t for t, s in tunes.items() if "train" in s and len(s) > 1]
