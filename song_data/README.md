# Song data

Turns the [Public Domain Song Anthology](https://doi.org/10.18130/V3/C4RD06) (CC0 1.0, David Berger and
Chuck Israels) into melody-to-chord training phrases. Data is written to `data/`, which git ignores.

```bash
python3.12 -m venv .venv
.venv/bin/pip install -r song_data/requirements.txt
.venv/bin/python song_data/download.py     # about 20 MB, checked against the publisher's checksums
.venv/bin/python song_data/build.py        # about a second
.venv/bin/python -m pytest song_data -q
.venv/bin/python song_data/listening.py path/to/soundfont.sf2
```

## One row

`input` holds meter, 480 ticks per quarter note and melody as `[start, length, pitch]`.
`target` holds chords as `[start, length, name]`. Only these two fields may reach the model.
`meta` is for checking: original key shift, full chord labels, lyrics, notes held over a phrase edge.

## Decisions

| Decision | Reason |
|---|---|
| Use the structured chords (lower printed row) | The upper row is a second, jazzier harmonization. Mixing them gives one melody two answers. It is kept in `songs.jsonl`. |
| Four families: major, minor, dominant 7th, diminished | Dominant sevenths carry the pull home. Augmented and sus chords fold into major. Full labels stay in `meta.chords_full`. |
| Shift to C major / A minor | Small data. The model should not relearn each progression in 12 keys. |
| Correct a key signature only with two clues | The last chord must be home in the new key, and at least 15 points more of the melody must fit it. Each fix is in `report.json`. |
| Keep all meters | Dropping everything but 4/4 loses almost half the phrases. The Lesson 8 renderer still plays 4/4 only. |
| Split by tune, then cut | Phrases of one song never cross splits. The split repeats exactly from `SEED`. |
| Overlapping phrases in training only | More practice material, while validation and test count each bar once. |

## Known limits

- Early American popular song. It is not modern pop and not Mandarin pop.
- The authors describe the songs as public domain **in the United States**, to the best of their knowledge. Check other countries before launch.
- Chords only. There are no labels for piano patterns, breaths or cello.
- A phrase uses the written order of the page. Repeats are not played out.
- Key changes shown without a new key signature are not detected.

Do not look at `test.jsonl` while choosing settings.
