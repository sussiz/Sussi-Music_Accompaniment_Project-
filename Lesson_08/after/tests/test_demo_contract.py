"""Independent checks against the supplied lesson, not pattern expansion as oracle."""
import json
from pathlib import Path
import subprocess
import sys

from mido import Message, MetaMessage, MidiFile

from accomp.midi_input import load_melody
from accomp.render import read_midi

ROOT = Path(__file__).resolve().parents[1]


def test_cli_breath_and_sustained_bass(tmp_path):
    subprocess.run([sys.executable, str(ROOT / "s01.py")], cwd=tmp_path, check=True)
    a, b = [read_midi(tmp_path / f"{name}.mid")["parts"] for name in ("A", "B")]
    assert a["guide"] == b["guide"] and len(a["guide"]) == 10
    assert a["cello"] == b["cello"]
    assert (1920, 3840, 41, 2, 56) in b["cello"]
    assert [n[:3] for n in a["piano"] if 1920 <= n[0] < 3840] == [
        (1920, 3840, 48), (1920, 3840, 53), (1920, 3840, 57)]
    assert [n[:3] for n in b["piano"] if 1920 <= n[0] < 3840] == [
        (1920, 2400, 48), (2400, 2880, 53), (2880, 3360, 57)]
    assert not any(t < 3840 and end > 3360 for t, end, *_ in b["piano"])
    pa, pb = [json.loads((tmp_path / f"{name}.json").read_text()) for name in ("A", "B")]
    assert pa["bars"][1]["piano"] == "block"
    pa["bars"][1]["piano"] = "broken"
    assert pa == pb


def test_file_import_scales_ticks_and_preserves_leading_rest(tmp_path):
    path = tmp_path / "one.mid"
    m = MidiFile(type=0, ticks_per_beat=960)
    track = m.add_track()
    track.append(MetaMessage("set_tempo", tempo=600000))
    track.append(Message("note_on", note=60, velocity=64, time=480))
    track.append(Message("note_on", note=60, velocity=0, time=960))
    m.save(path)
    request = load_melody(str(path), "one")
    assert request.bpm == 100
    assert [(n.start, n.stop, n.pitch) for n in request.notes] == [(240, 720, 60)]
    subprocess.run([sys.executable, str(ROOT / "run.py"), str(path)], cwd=tmp_path, check=True)
    guide = read_midi(tmp_path / "one_rule.mid")["parts"]["guide"]
    assert [n[:3] for n in guide] == [(240, 720, 60)]
