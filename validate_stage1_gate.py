"""Held-out validation of candidate Stage 1 rules.

The sweep in analyze_stage1_gate.py picks each rule's best threshold on the same
data it reports, which flatters every candidate. Here the threshold is fitted on a
random half and scored on the other half, repeated many times, so the reported
numbers are what a real deployment should expect.

Also reports how stable the fitted threshold is across splits -- a rule whose
threshold wanders is a rule that will not survive new data.
"""

import json
import math
import random

data = json.load(open("stage1_gate_logits.json"))
labels = data["labels"]
records = data["records"]
positives = [r for r in records if r["kind"] == "positive"]
negatives = [r for r in records if r["kind"] == "negative"]

POS = {
    "prod": ("pos_current", "neg_current"),
    "4pos": ("pos_extended", "neg_current"),
}


def sigmoid(v):
    if v >= 0:
        z = math.exp(-v)
        return 1.0 / (1.0 + z)
    z = math.exp(v)
    return z / (1.0 + z)


def softmax(vals):
    peak = max(vals)
    exps = [math.exp(v - peak) for v in vals]
    total = sum(exps)
    return [e / total for e in exps]


def make_rule(kind, pos_idx, neg_idx):
    if kind == "max_pos_sigmoid":
        return lambda lo: max(sigmoid(lo[i]) for i in pos_idx)
    if kind == "softmax_pos_mass":
        return lambda lo: sum(softmax(lo)[i] for i in pos_idx)
    if kind == "logit_margin":
        return lambda lo: max(lo[i] for i in pos_idx) - max(lo[i] for i in neg_idx)
    if kind == "sigmoid_margin":
        return lambda lo: max(sigmoid(lo[i]) for i in pos_idx) - max(sigmoid(lo[i]) for i in neg_idx)
    raise ValueError(kind)


def grid(kind):
    if kind == "logit_margin":
        return [round(-2.0 + 0.25 * i, 3) for i in range(65)]
    if kind == "sigmoid_margin":
        return [round(-0.2 + 0.01 * i, 4) for i in range(65)]
    return [round(0.01 + 0.01 * i, 4) for i in range(99)]


def fit_threshold(rule, rows, kind):
    best_t, best_bal = 0.0, -1.0
    for t in grid(kind):
        tp = sum(1 for r in rows if r["kind"] == "positive" and rule(r["logits"]) >= t)
        fn = sum(1 for r in rows if r["kind"] == "positive") - tp
        tn = sum(1 for r in rows if r["kind"] == "negative" and rule(r["logits"]) < t)
        fp = sum(1 for r in rows if r["kind"] == "negative") - tn
        rec = tp / max(tp + fn, 1)
        spec = tn / max(tn + fp, 1)
        bal = (rec + spec) / 2
        if bal > best_bal:
            best_bal, best_t = bal, t
    return best_t


CANDIDATES = [
    ("max_pos_sigmoid", "prod"),
    ("logit_margin", "prod"),
    ("sigmoid_margin", "prod"),
    ("max_pos_sigmoid", "4pos"),
    ("logit_margin", "4pos"),
    ("sigmoid_margin", "4pos"),
]

print("=" * 96)
print(f"{'rule':20s} {'prompts':8s} {'thr(med)':>9s} {'recall':>16s} {'specificity':>16s} {'balanced':>16s}")
print("=" * 96)

summary = {}
for kind, subset in CANDIDATES:
    pg, ng = POS[subset]
    pos_idx = [i for i, g in enumerate(labels) if g == pg]
    neg_idx = [i for i, g in enumerate(labels) if g == ng]
    rule = make_rule(kind, pos_idx, neg_idx)

    recs, specs, bals, thresholds = [], [], [], []
    random.seed(23)
    for _ in range(400):
        p = positives[:]
        n = negatives[:]
        random.shuffle(p)
        random.shuffle(n)
        half_p, half_n = len(p) // 2, len(n) // 2
        train = p[:half_p] + n[:half_n]
        test = p[half_p:] + n[half_n:]

        t = fit_threshold(rule, train, kind)
        thresholds.append(t)

        tp = sum(1 for r in test if r["kind"] == "positive" and rule(r["logits"]) >= t)
        fn = sum(1 for r in test if r["kind"] == "positive") - tp
        tn = sum(1 for r in test if r["kind"] == "negative" and rule(r["logits"]) < t)
        fp = sum(1 for r in test if r["kind"] == "negative") - tn
        rec = tp / max(tp + fn, 1)
        spec = tn / max(tn + fp, 1)
        recs.append(rec)
        specs.append(spec)
        bals.append((rec + spec) / 2)

    thresholds.sort()
    med_t = thresholds[len(thresholds) // 2]
    print(
        f"{kind:20s} {subset:8s} {med_t:9.3f} "
        f"{sum(recs)/len(recs):7.3f}/{min(recs):<8.3f} "
        f"{sum(specs)/len(specs):7.3f}/{min(specs):<8.3f} "
        f"{sum(bals)/len(bals):7.3f}/{min(bals):<8.3f}"
    )
    summary[f"{kind}|{subset}"] = {
        "median_threshold": med_t,
        "threshold_p10": thresholds[len(thresholds) // 10],
        "threshold_p90": thresholds[9 * len(thresholds) // 10],
        "recall_mean": round(sum(recs) / len(recs), 4),
        "recall_min": round(min(recs), 4),
        "specificity_mean": round(sum(specs) / len(specs), 4),
        "specificity_min": round(min(specs), 4),
        "balanced_mean": round(sum(bals) / len(bals), 4),
        "balanced_min": round(min(bals), 4),
    }

print("=" * 96)
print("Each cell is mean/min across 400 random 50/50 splits; the threshold is fitted on the")
print("train half only. 'thr(med)' is the median fitted threshold.")

with open("stage1_gate_validation.json", "w", encoding="utf-8") as handle:
    json.dump(summary, handle, indent=2)
print("\nreport -> stage1_gate_validation.json")

# Reference: what production does right now, with no threshold fitting at all.
pos_idx = [i for i, g in enumerate(labels) if g == "pos_current"]
prod = make_rule("max_pos_sigmoid", pos_idx, [i for i, g in enumerate(labels) if g == "neg_current"])
tp = sum(1 for r in positives if prod(r["logits"]) >= 0.50)
tn = sum(1 for r in negatives if prod(r["logits"]) < 0.50)
rec = tp / len(positives)
spec = tn / len(negatives)
print(f"\nPRODUCTION as shipped (threshold fixed at 0.50): recall {rec:.3f}  specificity {spec:.3f}  balanced {(rec+spec)/2:.3f}")
