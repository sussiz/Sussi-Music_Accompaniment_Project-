# Baseline: raw Qwen3-0.6B

How well does Qwen choose chords for a melody **before any training**? Nothing here changes the model.

```bash
.venv/bin/pip install -r baseline/requirements.txt            # Apple silicon Mac
.venv/bin/python baseline/qwen.py examples --guided           # also: instructions, and without --guided
.venv/bin/python baseline/compare_prompts.py                 # tries the prompts in baseline/prompts
.venv/bin/python baseline/evaluate.py
.venv/bin/python baseline/listening.py path/to/soundfont.sf2  # blind test in data/runs/listening
.venv/bin/python -m pytest baseline -q
```

## Results, 30 December 2026

194 validation phrases from 34 songs. Scores are % of time matching the printed chords.

| Method | Same chord (95% range) | Same root | When not C or G7 | Change timing F1 | Usable answers |
|---|---|---|---|---|---|
| Statistical model | **51.7** (46.4-57.2) | 56.0 | 26.6 | 40.2 | 100 |
| Lesson 8 rule | 34.1 (29.1-39.5) | 46.8 | 13.4 | 45.7 | 100 |
| Always C | 32.6 (28.5-36.8) | 35.1 | 0.0 | 0.0 | 100 |
| Qwen, examples, guided | 15.5 (13.6-17.7) | 23.5 | 6.0 | 42.8 | 100 |
| Qwen, instructions, guided | 8.0 (5.6-10.4) | 31.0 | 2.3 | 51.0 | 100 |
| Qwen, examples | 7.3 (5.4-9.4) | 10.4 | 2.3 | 28.4 | 36.1 |
| Qwen, instructions | 0.2 (0.0-0.7) | 0.8 | 0.2 | 2.9 | 3.1 |

An unreadable answer scores zero. Ranges come from redrawing whole songs.

## Better prompts, 30 December 2026

Seven setups were compared on 100 phrases from 50 **training** songs. Only the winner was then scored on validation.

| Prompt (guided) | New typical examples | No examples | First examples |
|---|---|---|---|
| `original.txt` | 17.8 | 8.4 | 19.7 |
| `yours.txt` | 19.8 | 6.1 | |
| `concrete.txt` | 20.5 | **25.9** | |

On the same phrases, always C scores 39.1 and the Lesson 8 rule 38.0.

| Validation | Same chord (95% range) | Same root | When not C or G7 | Change timing F1 | Usable answers |
|---|---|---|---|---|---|
| `concrete.txt`, no examples, guided | **22.9** (19.6-26.5) | 30.9 | 2.8 | 42.0 | 100 |
| `concrete.txt`, no examples | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |

The winner gains 4.8 to 10.2 points over the first baseline, but stays below always C by 6.3 to 13.4.
It does worse than the first baseline where the printed chord is not C or G7 (2.8 against 6.0).
Unguided, it mostly skips bar 1 and writes notes such as `C5` instead of chords.

## Choices

| Choice | Reason |
|---|---|
| Qwen3-0.6B | Apache 2.0, runs on an 8 GB Mac, cheap to serve later |
| Notes as text (`0 E4 4`), one line per bar | Shorter and more natural for a language model than tick numbers |
| Four fixed examples from training songs | Picked by a fixed shuffle, so nobody chose helpful ones |
| Guided mode | Separates "cannot follow the format" from "cannot choose chords" |
| Greedy answers, thinking off | One repeatable answer per phrase |
| Statistical model | A strong, tiny opponent. It learns from the training songs. Raw Qwen does not |
| Test set locked in code | It is for the final model only |

## Limits

- One model size, three wordings and two sets of examples were tried. Others may score differently.
- The printed chords are one good answer, not the only one. Use the listening test as well.
