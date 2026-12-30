"""Raw Qwen3-0.6B, exactly as published. Nothing here trains or changes the model.

  python baseline/qwen.py instructions      the task explained in words only
  python baseline/qwen.py examples          the same, plus four solved phrases from training songs
  add --guided                              Qwen may only write valid chord text, see Guide

Runs on an Apple silicon Mac through MLX. Answers go to data/runs, then: python baseline/evaluate.py
"""
import argparse
import hashlib
import json
import time
from pathlib import Path

import mlx.core as mx
import numpy as np
import regex
from huggingface_hub import snapshot_download
from mlx_lm import batch_generate, load as load_model

from textform import CHORDS, RUNS, UNIT, BadAnswer, answer, bar_ticks, load, parse, prompt

MODEL = "Qwen/Qwen3-0.6B"
REVISION = "c1899de289a04d12100db370d81485cdf75e47ca"      # Apache 2.0
BATCH = 4                                                  # small, to fit an 8 GB Mac
TASK = (Path(__file__).parent / "prompts" / "original.txt").read_text(encoding="utf-8").strip()


def examples():
    """Four solved phrases from four training songs, picked by a fixed shuffle, not by hand."""
    pool = sorted((r for r in load("train") if not r["meta"]["overlap"] and len(r["target"]["chords"]) >= 4),
                  key=lambda r: hashlib.sha256(("shot" + r["id"]).encode()).hexdigest())
    chosen = []
    for meter in ("4/4", "3/4", "2/4", "4/4"):
        used = {c["song_id"] for c in chosen}
        chosen.append(next(r for r in pool if r["input"]["meter"] == meter and r["song_id"] not in used))
    return chosen


def conversation(row, shots, task=TASK):
    talk = [{"role": "system", "content": task}]
    for s in shots:
        talk += [{"role": "user", "content": prompt(s["input"])},
                 {"role": "assistant", "content": answer(s["target"]["chords"], s["input"]["meter"])}]
    return talk + [{"role": "user", "content": prompt(row["input"])}]


class Guide:
    """Hide every token that would break the answer format. Qwen still makes each musical choice:
    which chord, and on which beats it changes. This does not alter the model."""

    def __init__(self, tokenizer):
        self.tokenizer, self.end = tokenizer, tokenizer.eos_token_id
        self.size, self.pieces, self.known = None, {}, {}
        for i in range(tokenizer.vocab_size):
            text = tokenizer.decode([i])
            if regex.fullmatch(r"[0-9A-Gbdim#,| \n]+", text):
                self.pieces[i] = text

    @staticmethod
    def pattern(meter):
        name = "(?:" + "|".join(sorted(map(regex.escape, CHORDS), key=len, reverse=True)) + ")"
        beat = 240 if meter.endswith("/8") else 480
        later = "".join(f"(?:, {t // UNIT} {name})?" for t in range(beat, bar_ticks(meter), beat))
        return regex.compile("\\n".join(rf"{b}\| 0 {name}{later}" for b in range(1, 5)))

    def allowed(self, meter, text):
        if (meter, text) not in self.known:
            shape = self.pattern(meter)
            ids = [i for i, piece in self.pieces.items() if shape.fullmatch(text + piece, partial=True)]
            if shape.fullmatch(text):
                ids.append(self.end)
            self.known[meter, text] = ids
        return self.known[meter, text]

    def for_batch(self, prompts, meters):
        """The library shares one filter per batch, so first find whose turn it is."""
        def process(tokens, logits):
            seen = tokens.tolist()
            k = next(k for k, p in enumerate(prompts) if seen[:len(p)] == p)
            mask = np.full(logits.shape[-1], -np.inf, np.float32)
            mask[self.allowed(meters[k], self.tokenizer.decode(seen[len(prompts[k]):]))] = 0
            return logits + mx.array(mask)
        return process


def ask(model, tokenizer, rows, shots, guided, task=TASK):
    """Returns Qwen's texts, the chords read from them (None if unreadable) and the reasons."""
    prompts = [tokenizer.apply_chat_template(conversation(r, shots, task), add_generation_prompt=True,
                                             enable_thinking=False) for r in rows]
    guide = Guide(tokenizer) if guided else None
    began, texts = time.time(), []
    for i in range(0, len(prompts), BATCH):
        extra = {"logits_processors": [guide.for_batch(
            prompts[i:i + BATCH], [r["input"]["meter"] for r in rows[i:i + BATCH]])]} if guided else {}
        texts += batch_generate(model, tokenizer, prompts[i:i + BATCH], max_tokens=160, **extra).texts
    print(f"{len(rows)} phrases in {time.time() - began:.0f} s", flush=True)
    answers, errors = [], []
    for r, t in zip(rows, texts, strict=True):
        try:
            answers.append(parse(t, r["input"]["meter"]))
        except BadAnswer as e:
            answers.append(None)
            errors.append([r["id"], str(e)])
    return texts, answers, errors


def main(style, guided=False, limit=None):
    rows = load("validation")[:limit]
    shots = examples() if style == "examples" else []
    model, tokenizer = load_model(snapshot_download(MODEL, revision=REVISION))
    texts, answers, errors = ask(model, tokenizer, rows, shots, guided)
    if limit:
        for r, t, a in zip(rows, texts, answers):
            print("---", r["id"], r["input"]["meter"], "readable" if a else "UNREADABLE")
            print(t, "\nPRINTED:", r["target"]["chords"])
        return
    RUNS.mkdir(parents=True, exist_ok=True)
    (RUNS / f"qwen {style}{' guided' if guided else ''}.json").write_text(json.dumps(
        {"model": MODEL, "revision": REVISION, "ids": [r["id"] for r in rows], "answers": answers,
         "texts": texts, "errors": errors, "examples": [s["id"] for s in shots]}))
    print(f"{style}: {len(errors)} of {len(rows)} answers unreadable")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    cli.add_argument("style", choices=["instructions", "examples"])
    cli.add_argument("--limit", type=int, help="print a few answers instead of saving a run")
    cli.add_argument("--guided", action="store_true", help="allow only valid chord text")
    a = cli.parse_args()
    main(a.style, a.guided, a.limit)
