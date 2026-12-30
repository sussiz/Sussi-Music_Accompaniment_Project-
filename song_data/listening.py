"""Step 10. Export ten phrases to check by ear: flute melody, piano chords, original key.

  python song_data/listening.py [SOUNDFONT.sf2]

Uses training and validation phrases only. The test set stays unheard until the end.
Without a soundfont it writes MIDI only. WAV also needs the fluidsynth program.
"""
import hashlib
import json
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from mido import Message, MetaMessage, MidiFile, MidiTrack, bpm2tempo

from build import NAMES, OUT

SHAPE = {"": (0, 4, 7), "m": (0, 3, 7), "7": (0, 4, 7, 10), "dim": (0, 3, 6)}


def split_label(label):
    name = next(n for n in sorted(NAMES, key=len, reverse=True) if label.startswith(n))
    return NAMES.index(name), label[len(name):]


def track(name, channel, program, velocity, notes, end):
    t = MidiTrack([MetaMessage("track_name", name=name), Message("program_change", channel=channel, program=program)])
    events = sorted([(s, 1, p) for s, _, p in notes] + [(s + d, 0, p) for s, d, p in notes])
    now = 0
    for tick, on, pitch in events:
        t.append(Message("note_on" if on else "note_off", channel=channel, note=pitch,
                         velocity=velocity if on else 0, time=tick - now))
        now = tick
    t.append(MetaMessage("end_of_track", time=end - now))
    return t


def export(row, path):
    shift = row["meta"]["shift"]
    beats, unit = map(int, row["input"]["meter"].split("/"))
    end = 4 * 4 * 480 * beats // unit
    melody = [[s, d, p - shift] for s, d, p in row["input"]["melody"]]
    piano = []
    for s, d, label in row["target"]["chords"]:
        root, quality = split_label(label)
        base = 48 + (root - shift) % 12
        piano += [[s, d, base - 12]] + [[s, d, base + step] for step in SHAPE[quality]]
    mid = MidiFile(type=1, ticks_per_beat=480)
    mid.tracks.append(MidiTrack([MetaMessage("set_tempo", tempo=bpm2tempo(96)),
                                 MetaMessage("time_signature", numerator=beats, denominator=unit),
                                 MetaMessage("end_of_track", time=end)]))
    mid.tracks.append(track("melody", 0, 73, 100, melody, end))
    mid.tracks.append(track("piano", 1, 0, 60, piano, end))
    mid.save(path)


def main(soundfont=None):
    rows = [json.loads(line) for name in ("train", "validation") for line in open(OUT / f"{name}.jsonl", encoding="utf-8")]
    titles = {}
    for line in open(OUT / "songs.jsonl", encoding="utf-8"):
        song = json.loads(line)
        titles[song["song_id"]] = song["title"]
    rows.sort(key=lambda r: hashlib.sha256(("listen" + r["id"]).encode()).hexdigest())
    fixed = [r for r in rows if r["meta"]["key_corrected"]]
    plain = [r for r in rows if not r["meta"]["key_corrected"]]
    chosen = []
    for r in fixed[:2] + plain:                       # two corrected keys, then a random mix
        if len(chosen) < 10 and r["song_id"] not in {c["song_id"] for c in chosen}:
            chosen.append(r)
    folder = OUT / "listening"
    folder.mkdir(exist_ok=True)
    sheet = ["# Listening check", "", "Mark each phrase. A wrong chord, a late chord or a bad key is a data bug.", "",
             "| # | Song | Meter | Chords (in C / A minor) | Sounds right? Notes |", "|---|---|---|---|---|"]
    for n, r in enumerate(chosen, 1):
        export(r, folder / f"{n:02d}.mid")
        chords = " ".join(c for _, _, c in r["target"]["chords"])
        note = " (key corrected)" if r["meta"]["key_corrected"] else ""
        sheet.append(f"| {n:02d} | {titles[r['song_id']]}, bar {r['meta']['bar']}{note} | {r['input']['meter']} | {chords} | |")
    (folder / "SHEET.md").write_text("\n".join(sheet) + "\n", encoding="utf-8")
    if soundfont:
        def render(n):
            subprocess.run(["fluidsynth", "-ni", "-q", "-g", "0.8", "-F", str(folder / f"{n:02d}.wav"), soundfont,
                            str(folder / f"{n:02d}.mid")], check=True, capture_output=True)
        with ThreadPoolExecutor(4) as pool:
            list(pool.map(render, range(1, len(chosen) + 1)))
    print("\n".join(sheet))


if __name__ == "__main__":
    main(*sys.argv[1:2])
