"""Steps 3-4. Read one Song Anthology MusicXML file into plain Python data.

Clock: 480 ticks per quarter note, half-open notes, the same as Lesson 8.
Only structured <harmony> elements become chord labels. The second, jazzier set
is printed as text above the staff. It is kept in `modern` but never used as a label.
"""
import re
import xml.etree.ElementTree as ET
from fractions import Fraction

PPQ = 480
SNAP = 20           # divides every 16th, 32nd and triplet used here
STEP = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}
SUFFIX = {
    "major": "", "minor": "m", "dominant": "7", "minor-seventh": "m7", "diminished": "dim",
    "augmented": "aug", "dominant-ninth": "9", "major-sixth": "6", "minor-sixth": "m6",
    "major-seventh": "maj7", "major-minor": "mMaj7", "dominant-13th": "13",
    "half-diminished": "m7b5", "minor-11th": "m11", "suspended-fourth": "sus4",
}
# The chord font stores symbols as unrelated characters.
FONT = str.maketrans({"¨": "b", "€": "b", "&": "#", "º": "dim"})


def spell(step, alter):
    return step + ("#" * alter if alter > 0 else "b" * -alter)


def to_ticks(value, divisions):
    """Convert to 480 PPQ. Repair the +-1 rounding the exporter applies to triplets."""
    exact = Fraction(value * PPQ, divisions)
    snapped = SNAP * round(exact / SNAP)
    return snapped if abs(snapped - exact) <= 4 else round(exact)


def read_chord(element):
    step, alter = element.findtext("root/root-step"), int(element.findtext("root/root-alter") or 0)
    kind = element.findtext("kind")
    if kind not in SUFFIX:
        raise ValueError(f"Unknown chord kind {kind}")
    degrees = [(int(d.findtext("degree-value")), int(d.findtext("degree-alter")), d.findtext("degree-type"))
               for d in element.findall("degree")]
    label = spell(step, alter) + SUFFIX[kind]
    changes = {(v, a, t) for v, a, t in degrees}
    if {(4, 0, "add"), (3, 0, "subtract")} <= changes:
        label += "sus4"
        changes -= {(4, 0, "add"), (3, 0, "subtract")}
    label += "".join(("#" if a > 0 else "b" if a < 0 else t) + str(v) for v, a, t in sorted(changes))
    if element.find("bass") is not None:
        label += "/" + spell(element.findtext("bass/bass-step"), int(element.findtext("bass/bass-alter") or 0))
    return {"root": (STEP[step] + alter) % 12, "kind": kind, "degrees": degrees, "label": label}


def read_song(path):
    root = ET.parse(path).getroot()
    part = root.find("part")          # Two songs add a counter-melody part. The chords sit in part 1.
    divisions = meter = fifths = None
    bars, notes, chords, modern, log = [], [], [], [], []
    start = 0
    open_tie = None

    measures = part.findall("measure")
    for index, measure in enumerate(measures):
        changes = measure.find("attributes")
        if changes is not None:
            divisions = int(changes.findtext("divisions") or divisions or 0)
            if changes.find("time") is not None:
                meter = f"{changes.findtext('time/beats')}/{changes.findtext('time/beat-type')}"
            if changes.find("key") is not None:
                fifths = int(changes.findtext("key/fifths"))
        beats, unit = map(int, meter.split("/"))
        full = 4 * PPQ * beats // unit

        # First pass: how much of the bar is written?
        cursor = written = 0
        for e in measure:
            if e.tag in ("note", "forward") and e.find("grace") is None and e.find("chord") is None:
                cursor += int(e.findtext("duration"))
            elif e.tag == "backup":
                cursor -= int(e.findtext("duration"))
            written = max(written, cursor)
        written = to_ticks(written, divisions)
        if written > full:
            raise ValueError(f"bar {index + 1} is longer than {meter}")
        if written < full and index not in (0, len(measures) - 1):
            raise ValueError(f"bar {index + 1} is shorter than {meter}")
        # A pickup sits at the END of its bar. A short last bar keeps its start.
        shift = full - written if index == 0 else 0

        endings = [e.get("number") for e in measure.findall("barline/ending") if e.get("type") == "start"]
        bars.append({"start": start, "length": full, "meter": meter, "fifths": fifths,
                     "written": written, "later_ending": any(n and n.strip()[0] != "1" for n in endings)})

        cursor = 0
        for e in measure:
            at = start + shift + to_ticks(cursor, divisions)
            if e.tag == "backup":
                cursor -= int(e.findtext("duration"))
            elif e.tag == "forward":
                cursor += int(e.findtext("duration"))
            elif e.tag == "harmony":
                chords.append({"start": at, **read_chord(e)})
            elif e.tag == "direction":
                offset = int(e.findtext("offset") or 0)
                for w in e.iter("words"):
                    if w.get("font-family") == "Opus Chords Std" and (w.text or "").strip():
                        modern.append([start + shift + to_ticks(cursor + offset, divisions),
                                       w.text.strip().translate(FONT)])
            elif e.tag == "note":
                if e.find("grace") is not None:
                    log.append(f"bar {index + 1}: grace note ignored")
                    continue
                if e.find("chord") is not None:
                    raise ValueError(f"bar {index + 1}: more than one melody note at once")
                cursor += int(e.findtext("duration"))
                stop = start + shift + to_ticks(cursor, divisions)
                if e.find("pitch") is None:
                    open_tie = None
                    continue
                pitch = (12 * (int(e.findtext("pitch/octave")) + 1) + STEP[e.findtext("pitch/step")]
                         + int(e.findtext("pitch/alter") or 0))
                ties = {t.get("type") for t in e.findall("tie")}
                if "stop" in ties and open_tie and open_tie["pitch"] == pitch and open_tie["stop"] == at:
                    open_tie["stop"] = stop           # one sung note, not two
                    note = open_tie
                else:
                    if "stop" in ties:
                        log.append(f"bar {index + 1}: tie has no matching start")
                    lyric = e.find("lyric")
                    note = {"start": at, "stop": stop, "pitch": pitch,
                            "lyric": lyric.findtext("text") if lyric is not None else None}
                    if stop <= at:
                        raise ValueError(f"bar {index + 1}: empty note")
                    notes.append(note)
                open_tie = note if "start" in ties else None
        start += full

    notes.sort(key=lambda n: n["start"])
    for a, b in zip(notes, notes[1:]):
        if b["start"] < a["stop"]:
            raise ValueError(f"melody overlaps at tick {b['start']}")
    chords.sort(key=lambda c: c["start"])
    title = " ".join((root.findtext("work/work-title") or path.stem).split())
    return {"title": title, "file": path.name, "bars": bars, "notes": notes, "chords": chords,
            "modern": sorted(modern), "total": start, "log": log}


def normal_title(name):
    return re.sub(r"[^a-z0-9]", "", re.sub(r"\(.*?\)", "", name.lower()))
