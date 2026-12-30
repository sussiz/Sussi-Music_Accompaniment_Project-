"""Export the same validation phrases with each method's chords, to compare by ear.

  python baseline/listening.py [SOUNDFONT.sf2]
"""
import copy
import hashlib
import json
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

from textform import ROOT, RUNS, load

sys.path.insert(0, str(ROOT / "song_data"))
from listening import export  # noqa: E402

METHODS = ["printed", "Lesson 8 rule", "statistical model", "qwen examples guided"]


def main(soundfont=None):
    rows = load("validation")
    answers = json.loads((RUNS / "simple.json").read_text())
    answers["qwen examples guided"] = json.loads((RUNS / "qwen examples guided.json").read_text())["answers"]
    answers["printed"] = [r["target"]["chords"] for r in rows]
    # A fixed shuffle picks five songs, so nobody chose flattering ones.
    order = sorted(range(len(rows)), key=lambda i: hashlib.sha256(("hear" + rows[i]["id"]).encode()).hexdigest())
    chosen = []
    for i in order:
        if rows[i]["input"]["meter"] == "4/4" and rows[i]["song_id"] not in {rows[k]["song_id"] for k in chosen}:
            chosen.append(i)
    folder = RUNS / "listening"
    folder.mkdir(parents=True, exist_ok=True)
    files, key = [], ["# Which method is which", ""]
    for n, i in enumerate(chosen[:5], 1):
        # Letters are shuffled per phrase, so you can judge before looking.
        mixed = sorted(METHODS, key=lambda m: hashlib.sha256(f"{rows[i]['id']}{m}".encode()).hexdigest())
        for letter, method in zip("ABCD", mixed):
            row = copy.deepcopy(rows[i])
            row["target"]["chords"] = answers[method][i]
            path = folder / f"{n}{letter}.mid"
            export(row, path)
            files.append(path)
            key.append(f"- {n}{letter}: {method}: {' '.join(c for _, _, c in answers[method][i])}")
    (folder / "KEY.md").write_text("\n".join(key) + "\n", encoding="utf-8")
    sheet = ["# Blind listening", "", "Four versions of each phrase. Rate each from 1 (wrong) to 5 (lovely), then open KEY.md.", "",
             "| Phrase | A | B | C | D | Best, and why |", "|---|---|---|---|---|---|"]
    sheet += [f"| {n} | | | | | |" for n in range(1, 6)]
    if not (folder / "SHEET.md").exists():        # never erase ratings
        (folder / "SHEET.md").write_text("\n".join(sheet) + "\n", encoding="utf-8")
    if soundfont:
        def render(path):
            subprocess.run(["fluidsynth", "-ni", "-q", "-g", "0.8", "-F", str(path.with_suffix(".wav")), soundfont,
                            str(path)], check=True, capture_output=True)
        with ThreadPoolExecutor(2) as pool:
            list(pool.map(render, files))
    print("\n".join(key))


if __name__ == "__main__":
    main(*sys.argv[1:2])
