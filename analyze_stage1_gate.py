"""Choose the Stage 1 accept/reject rule from data rather than intuition.

Reads the raw SigLIP 2 logits collected by `modal_app.py::collect` over positives
(genuine meter photos) and negatives (masks plus degenerate uploads), then evaluates
candidate decision rules and prompt subsets, sweeping the threshold of each.

The production rule before this analysis was:

    accept if max(sigmoid(logits[positive_prompts])) >= 0.50

which thresholds an *absolute* calibrated score on a two-prompt set. This script
measures what that costs and what the alternatives buy.

Usage:
    uv run python analyze_stage1_gate.py
"""

import json
import math
from typing import Callable, Dict, List, Sequence

LOGITS_FILE = "stage1_gate_logits.json"
REPORT_FILE = "stage1_gate_report.json"

# Prompt subsets to evaluate, named by the groups they draw from.
SUBSETS = {
    "prod (2 pos + 3 neg)": ("pos_current", "neg_current"),
    "2 pos + 6 neg": ("pos_current", "neg_extended"),
    "4 pos + 3 neg": ("pos_extended", "neg_current"),
    "full (4 pos + 6 neg)": ("pos_extended", "neg_extended"),
}

POSITIVE_GROUPS = ("pos_current", "pos_extended")


def _sigmoid(value: float) -> float:
    if value >= 0:
        z = math.exp(-value)
        return 1.0 / (1.0 + z)
    z = math.exp(value)
    return z / (1.0 + z)


def _softmax(values: Sequence[float]) -> List[float]:
    peak = max(values)
    exps = [math.exp(v - peak) for v in values]
    total = sum(exps)
    return [e / total for e in exps]


def build_rules(pos_idx: Sequence[int], neg_idx: Sequence[int]) -> Dict[str, Callable[[Sequence[float]], float]]:
    """Score functions; a higher score means 'more likely a meter'."""

    def max_positive_sigmoid(logits):
        return max(_sigmoid(logits[i]) for i in pos_idx)

    def softmax_positive_mass(logits):
        probs = _softmax(logits)
        return sum(probs[i] for i in pos_idx)

    def logit_margin(logits):
        return max(logits[i] for i in pos_idx) - max(logits[i] for i in neg_idx)

    def sigmoid_margin(logits):
        return max(_sigmoid(logits[i]) for i in pos_idx) - max(_sigmoid(logits[i]) for i in neg_idx)

    return {
        "max_positive_sigmoid": max_positive_sigmoid,
        "softmax_positive_mass": softmax_positive_mass,
        "logit_margin": logit_margin,
        "sigmoid_margin": sigmoid_margin,
    }


def evaluate(records, score_fn, threshold: float) -> Dict[str, float]:
    tp = tn = fp = fn = 0
    for record in records:
        predicted_accept = score_fn(record["logits"]) >= threshold
        actual_meter = record["kind"] == "positive"
        if actual_meter and predicted_accept:
            tp += 1
        elif actual_meter:
            fn += 1
        elif predicted_accept:
            fp += 1
        else:
            tn += 1

    recall = tp / max(tp + fn, 1)
    specificity = tn / max(tn + fp, 1)
    precision = tp / max(tp + fp, 1)
    return {
        "threshold": round(threshold, 4),
        "recall": round(recall, 4),
        "specificity": round(specificity, 4),
        "precision": round(precision, 4),
        "balanced_accuracy": round((recall + specificity) / 2, 4),
        "tp": tp, "fp": fp, "tn": tn, "fn": fn,
    }


def sweep(records, score_fn, thresholds) -> List[Dict[str, float]]:
    return [evaluate(records, score_fn, t) for t in thresholds]


def pick_best(rows: List[Dict[str, float]], min_specificity: float = 0.95) -> Dict[str, float]:
    """Highest recall that still holds the required specificity."""
    viable = [r for r in rows if r["specificity"] >= min_specificity]
    if not viable:
        return max(rows, key=lambda r: r["balanced_accuracy"])
    return max(viable, key=lambda r: (r["recall"], r["specificity"]))


def main() -> dict:
    with open(LOGITS_FILE, "r", encoding="utf-8") as handle:
        data = json.load(handle)

    labels = data["labels"]
    records = data["records"]
    positives = [r for r in records if r["kind"] == "positive"]
    negatives = [r for r in records if r["kind"] == "negative"]

    print("=" * 78)
    print("  Stage 1 gate analysis")
    print(f"  positives: {len(positives)}   negatives: {len(negatives)}   prompts: {len(data['prompts'])}")
    print("=" * 78)

    # --- the quality gate that runs before SigLIP -------------------------------
    var_ok = [r for r in positives if r["variance"] >= 10.0 and r["lap_var"] >= 0.5]
    print(f"\nQuality gate (variance>=10, lap>=0.5) keeps {len(var_ok)}/{len(positives)} positives")
    killed = [r for r in positives if not (r["variance"] >= 10.0 and r["lap_var"] >= 0.5)]
    for r in killed[:5]:
        print(f"   rejected by quality: {r['name']} var={r['variance']} lap={r['lap_var']}")
    neg_by_kind = {}
    for r in negatives:
        caught = not (r["variance"] >= 10.0 and r["lap_var"] >= 0.5)
        neg_by_kind.setdefault(r["subkind"], [0, 0])
        neg_by_kind[r["subkind"]][0] += 1
        neg_by_kind[r["subkind"]][1] += int(caught)
    print("  negatives caught by the quality gate alone:")
    for kind, (total, caught) in sorted(neg_by_kind.items()):
        print(f"   {kind:10s} {caught:3d}/{total}")

    # --- production rule, as it ships today ------------------------------------
    prod_pos = [i for i, group in enumerate(labels) if group == "pos_current"]
    prod_neg = [i for i, group in enumerate(labels) if group == "neg_current"]
    prod_rule = build_rules(prod_pos, prod_neg)["max_positive_sigmoid"]
    current = evaluate(records, prod_rule, 0.50)
    print("\nCURRENT production rule: max(sigmoid(pos)) >= 0.50")
    print(
        f"   recall {current['recall']:.3f}  specificity {current['specificity']:.3f}  "
        f"balanced {current['balanced_accuracy']:.3f}"
    )

    # --- what that same rule could do with a tuned threshold -------------------
    prod_rows = sweep(records, prod_rule, [round(0.05 * i, 2) for i in range(1, 20)])
    prod_best = pick_best(prod_rows)
    print(
        f"   same rule, best threshold {prod_best['threshold']:.2f}: "
        f"recall {prod_best['recall']:.3f}  specificity {prod_best['specificity']:.3f}"
    )

    # --- full sweep over rules x subsets --------------------------------------
    report = {
        "positives": len(positives),
        "negatives": len(negatives),
        "quality_gate_keeps_positives": len(var_ok),
        "current_rule": current,
        "current_rule_tuned": prod_best,
        "candidates": {},
    }

    print("\n" + "-" * 78)
    print(f"{'subset':22s} {'rule':24s} {'thr':>5s} {'recall':>7s} {'spec':>6s} {'prec':>6s} {'bal':>6s}")
    print("-" * 78)

    best_overall = None
    for subset_name, (pos_group, neg_group) in SUBSETS.items():
        pos_idx = [i for i, g in enumerate(labels) if g == pos_group]
        neg_idx = [i for i, g in enumerate(labels) if g == neg_group]
        for rule_name, score_fn in build_rules(pos_idx, neg_idx).items():
            if rule_name in ("logit_margin",):
                thresholds = [round(-6.0 + 0.5 * i, 2) for i in range(25)]
            elif rule_name == "sigmoid_margin":
                thresholds = [round(-0.5 + 0.05 * i, 3) for i in range(21)]
            else:
                thresholds = [round(0.05 * i, 2) for i in range(1, 20)]

            rows = sweep(records, score_fn, thresholds)
            best = pick_best(rows)
            print(
                f"{subset_name:22s} {rule_name:24s} {best['threshold']:5.2f} "
                f"{best['recall']:7.3f} {best['specificity']:6.3f} {best['precision']:6.3f} "
                f"{best['balanced_accuracy']:6.3f}"
            )
            key = f"{subset_name}|{rule_name}"
            report["candidates"][key] = best
            if best_overall is None or best["balanced_accuracy"] > best_overall[1]["balanced_accuracy"]:
                best_overall = (key, best)

    print("-" * 78)
    print(f"\nBEST: {best_overall[0]}")
    print(
        f"   recall {best_overall[1]['recall']:.3f}  specificity {best_overall[1]['specificity']:.3f}  "
        f"precision {best_overall[1]['precision']:.3f}  threshold {best_overall[1]['threshold']}"
    )
    report["best"] = {"key": best_overall[0], **best_overall[1]}

    with open(REPORT_FILE, "w", encoding="utf-8") as handle:
        json.dump(report, handle, indent=2)
    print(f"\nreport -> {REPORT_FILE}")

    return report


if __name__ == "__main__":
    main()
