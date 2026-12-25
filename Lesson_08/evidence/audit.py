"""Read the existing v1 archive locally. Print only aggregate diagnostics.
No score reconstruction, new MIDI, checkpoints, network, or test-set reads.
Run: python3 audit.py [path/to/Melody_Accompaniment_v1.zip]
"""
from collections import Counter, defaultdict
from math import log
from pathlib import Path
import json
import sys
import zipfile

GRID = 240
ROOTS = range(12)
HOME = Path(__file__).resolve().parent
DEFAULT = HOME.parent / "private_data" / "Melody_Accompaniment_v1.zip"


def read_rows(archive, data, split):
    if (data, split) not in {("openscore", "train"), ("pdsa", "train"), ("pdsa", "validation")}:
        raise ValueError("Split outside the audit scope")
    key = f"Melody_Accompaniment_v1/{data}/{split}.jsonl"
    with archive.open(key) as f:
        rows = [json.loads(line) for line in f]
    assert len({r["id"] for r in rows}) == len(rows)
    return rows


def bar_ticks(x):
    n, d = map(int, x["meter"].split("/"))
    assert x["ppq"] == 480 and 1920 * n % d == 0
    return 1920 * n // d


def overlap(start, length, left, right):
    return max(0, min(start + length, right) - max(start, left))


def piano_action(piano, left, right):
    if any(left <= t < right for t, _, _ in piano):
        return "new_onset"
    if any(overlap(t, dur, left, right) for t, dur, _ in piano):
        return "held_only"
    return "no_overlap"


def score_stats(rows):
    meters = Counter()
    restrictions = Counter()
    groups = defaultdict(Counter)
    unique = defaultdict(set)
    def collect(label, left, right):
        action = piano_action(row["target"]["piano"], left, right)
        groups[label][action] += 1
        unique[label].add(row["score_id"])
    for row in rows:
        x = row["input"]
        bar = bar_ticks(x)
        voice = x["melody"]
        meters[x["meter"]] += 1
        assert all(t >= 0 and d > 0 and t+d <= 4*bar for t, d, _ in voice)
        crosses = any(t//bar != (t+d-1)//bar for t,d,_ in voice)
        empty = any(not any(overlap(t,d,b*bar,(b+1)*bar) for t,d,_ in voice) for b in range(4))
        if crosses:
            restrictions["cross_bar"] += 1
        if empty:
            restrictions["empty_voice_measure"] += 1
        if x["meter"] == "4/4" and not (crosses or empty):
            restrictions["4/4_no_cross_or_empty"] += 1
        for (start, dur, _), (end, _, _) in zip(voice, voice[1:]):
            left = start + dur
            assert left <= end
            if end == left:
                continue
            collect("internal_gaps_all", left, end)
            if end - left == 480:
                collect("exact_480_any_meter", left, end)
                if x["meter"] == "4/4":
                    collect("exact_480_4/4", left, end)
                    if left % bar == 1440:
                        collect("exact_480_4/4_beat4", left, end)
            if end-left >= 480:
                collect("first_480_of_gap_ge_480", left, left+480)
    for label, counter in groups.items():
        counter["n_gaps"] = sum(counter.values())
        counter["n_scores"] = len(unique[label])
    return dict(windows=len(rows), scores=len({r["score_id"] for r in rows}),
                meter=meters, restrictions=restrictions, piano_in_voice_gaps=groups)


def root(label):
    base = dict(C=0,D=2,E=4,F=5,G=7,A=9,B=11)[label[0]]
    return (base + {"#":1, "b":-1}.get(label[1:2],0)) % 12


def frames(row):
    x = row["input"]
    bar = bar_ticks(x)
    assert bar%GRID == 0
    chords = row["target"]["chords"]
    cursor = 0
    for start, dur, _ in chords:
        assert start == cursor and dur > 0
        cursor += dur
    assert cursor == 4*bar
    for a in range(0,4*bar,GRID):
        b = a+GRID
        melody = Counter()
        ref = Counter()
        for start, dur, pitch in x["melody"]:
            amt = overlap(start,dur,a,b)
            if amt:
                melody[pitch%12] += amt
        for start, dur, label in chords:
            amt = overlap(start,dur,a,b)
            if amt:
                ref[root(label)] += amt
        assert sum(ref.values()) == GRID
        yield a%bar==0, melody, ref


def logdist(counts):
    # One synthetic observation per category (Laplace smoothing).
    return [log((counts[i]+1)/(sum(counts.values())+12)) for i in ROOTS]


def fit(train):
    prior = Counter()
    rel = Counter()
    trans = [Counter(),Counter()]
    for row in train:
        prev = None
        for downbeat, melody, ref in frames(row):
            r = max(ref, key=ref.get)
            prior.update(ref)
            for pitch, ticks in melody.items():
                rel[(pitch-r)%12] += ticks/GRID
            if prev is not None:
                trans[downbeat][(r-prev)%12] += 1
            prev = r
    return prior.most_common(1)[0][0], logdist(rel), [logdist(c) for c in trans]


def triad_scores(hist):
    # 24 major/minor triads, retain the better quality per root.
    return [(hist[r]+hist[(r+7)%12]+max(hist[(r+3)%12],hist[(r+4)%12]))/GRID for r in ROOTS]


def best(scores):
    return max(ROOTS, key=scores.__getitem__)


def decode(emissions, transitions):
    # Equal prior on all 12 roots. Ties go to the lowest pitch class.
    assert len(emissions) == len(transitions)
    paths = [(e,[i]) for i,e in enumerate(emissions[0])]
    for emission, tr in zip(emissions[1:], transitions[1:]):
        new_paths = []
        for r in ROOTS:
            options = [score + tr[(r-i)%12] for i,(score,_) in enumerate(paths)]
            i = best(options)
            new_paths.append((options[i]+emission[r],paths[i][1]+[r]))
        paths = new_paths
    return paths[best([p[0] for p in paths])][1]


def predict(observations, model):
    common, rel, transition = model
    n = len(observations)
    per_bar = []
    for k in range(0, n, n//4):
        hist = Counter()
        for _, h in observations[k:k+n//4]:
            hist.update(h)
        per_bar.extend([best(triad_scores(hist))]*(n//4))
    triads = [triad_scores(h) for _,h in observations]
    emissions = [[sum(ticks/GRID * rel[(p-r)%12] for p,ticks in hist.items()) for r in ROOTS]
                 for _, hist in observations]
    steps = [transition[down] for down,_ in observations]
    # Transparent fixed control. Changing root costs one fully covered grid cell.
    flat = [[0]+[-1]*11]*n
    return dict(constant=[common]*n, triad_per_bar=per_bar,
                triad_per_grid=[best(t) for t in triads],triad_smooth=decode(triads,flat),
                learned_emission=[best(e) for e in emissions],learned_smooth=decode(emissions,flat),
                learned_sequence=decode(emissions,steps))


def signature(row):
    x = row["input"]
    v = x["melody"]
    return (x["meter"],tuple((t,d,p-v[0][2]) for t,d,p in v))


def changes(seq):
    return {i for i in range(1,len(seq)) if seq[i] != seq[i-1]}


def evaluate(train, val):
    train_ids = {r["score_id"] for r in train}
    val_ids = {r["score_id"] for r in val}
    assert not train_ids & val_ids
    overlap_count = len({signature(r) for r in train} & {signature(r) for r in val})
    boundaries = defaultdict(Counter)
    model = fit(train)
    by_score = defaultdict(Counter)
    totals = Counter()
    off_grid = 0
    grid_ceiling = 0
    for row in val:
        sid = row["score_id"]
        batch = list(frames(row))
        # References are withheld from the prediction function.
        outputs = predict([(down,hist) for down,hist,_ in batch], model)
        totals[sid] += GRID * len(batch)
        off_grid += sum(t%GRID!=0 for t,_,_ in row["target"]["chords"])
        grid_ceiling += sum(max(ref.values()) for _,_,ref in batch)
        gold = changes([max(ref,key=ref.get) for _,_,ref in batch])
        for name, roots in outputs.items():
            guessed = changes(roots)
            boundaries[name].update(reference=len(gold),predicted=len(guessed),tp=len(gold & guessed))
            assert len(roots) == len(batch)
            by_score[name][sid] += sum(ref[r] for r,(_,_,ref) in zip(roots,batch))
    stats = {}
    for name, scores in by_score.items():
        c = boundaries[name]
        stats[name] = dict(correct_ticks=sum(scores.values()),changes=c,
                           boundary_f1_pct=round(200*c["tp"]/(c["predicted"]+c["reference"]),2),
                           tick_pct=round(100*sum(scores.values())/sum(totals.values()),2),
                           mean_score_pct=round(100*sum(scores[s]/totals[s] for s in val_ids)/len(val_ids),2))
    paired = [by_score["learned_sequence"][s]-by_score["triad_per_bar"][s] for s in val_ids]
    return dict(train=[len(train),len(train_ids)],validation=[len(val),len(val_ids)],
                exact_transposed_cross_split_signatures=overlap_count,grid_ticks=GRID,validation_ticks=sum(totals.values()),off_grid_changes=off_grid,
                ceiling_correct_ticks=grid_ceiling, metrics=stats,
                sequence_vs_bar_by_score=dict(win=sum(v>0 for v in paired),tie=paired.count(0),loss=sum(v<0 for v in paired)))


if __name__ == "__main__":
    with zipfile.ZipFile(sys.argv[1] if len(sys.argv)>1 else DEFAULT) as z:
        report = dict(openscore_train=score_stats(read_rows(z,"openscore","train")),
                      pdsa_root=evaluate(read_rows(z,"pdsa","train"),read_rows(z,"pdsa","validation")))
    print(json.dumps(report,indent=2,sort_keys=True))
