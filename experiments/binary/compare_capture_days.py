"""Run matched DoH baselines with test capture days held out globally per fold."""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score, confusion_matrix, f1_score

from check_training_size import capture_dates
from compare_detectors import FEATURES, load_data, matched_training_sets, supervised_models


MODELS = ("RandomForest", "XGBoost")
MIN_BENIGN = 300
MIN_TUNNEL = 200
TRAIN_SEED = 73


def capture_day_folds(flows, target, fold_count):
    target_flows = flows.loc[flows.resolver == target]
    selected_days = []
    for label, minimum in ((0, MIN_BENIGN), (1, MIN_TUNNEL)):
        counts = target_flows.loc[target_flows.y == label, "capture_date"].value_counts().sort_index()
        eligible = counts.index[counts >= minimum]
        if len(eligible) < fold_count:
            raise ValueError(f"{target}: only {len(eligible)} suitable capture days for label {label}.")
        # Take evenly spaced days in the published timeline without using model scores.
        positions = np.linspace(0, len(eligible) - 1, fold_count).round().astype(int)
        selected_days.append(eligible[positions])
    for benign_day, tunnel_day in zip(*selected_days):
        days = (benign_day, tunnel_day)
        test = target_flows.loc[target_flows.capture_date.isin(days)]
        development = flows.loc[~flows.capture_date.isin(days)]
        yield days, development, test


def compare(flows, fold_count, train_per_class):
    runs, counts = [], []
    for target in sorted(flows.resolver.unique()):
        for fold, (days, development, test) in enumerate(capture_day_folds(flows, target, fold_count), 1):
            seen, unseen, swaps = matched_training_sets(development, target, TRAIN_SEED, train_per_class)
            if len(unseen) != 2 * train_per_class or target in set(unseen.resolver):
                raise ValueError(f"{target}: insufficient or invalid matched training data.")
            for day, label in zip(days, (0, 1)):
                counts.append({"resolver": target, "fold": fold, "test_day": str(day), "label": label,
                               "flows": int(((test.capture_date == day) & (test.y == label)).sum())})
            for setting, train in (("target_in_train", seen), ("target_held_out", unseen)):
                if set(train.capture_date) & set(test.capture_date) or set(train.index) & set(test.index):
                    raise RuntimeError("Test date or flow appeared in training.")
                models = supervised_models(TRAIN_SEED)
                for name in MODELS:
                    model = models[name].fit(train[FEATURES], train.y)
                    scores = model.predict_proba(test[FEATURES])[:, 1]
                    prediction = scores >= 0.5
                    tn, fp, fn, tp = confusion_matrix(test.y, prediction, labels=[0, 1]).ravel()
                    runs.append({
                        "target_resolver": target, "fold": fold, "setting": setting, "model": name,
                        "test_benign_day": str(days[0]), "test_tunnel_day": str(days[1]),
                        "test_benign": tn + fp, "test_tunnel": tp + fn, "train_flows": len(train),
                        "train_target_benign": swaps["0"] if setting == "target_in_train" else 0,
                        "train_target_tunnel": swaps["1"] if setting == "target_in_train" else 0,
                        "tn": tn, "fp": fp, "fn": fn, "tp": tp,
                        "macro_f1": f1_score(test.y, prediction, average="macro", zero_division=0),
                        "tunnel_recall": tp / (tp + fn), "benign_fpr": fp / (tn + fp),
                        "average_precision": average_precision_score(test.y, scores),
                    })
            print(f"Completed {target}, date fold {fold}", flush=True)
    return pd.DataFrame(runs), pd.DataFrame(counts)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input_csv", type=Path)
    parser.add_argument("output_dir", type=Path)
    parser.add_argument("--folds", type=int, default=3)
    parser.add_argument("--train-per-class", type=int, default=2500)
    args = parser.parse_args()
    if args.folds < 2 or args.train_per_class < 4:
        parser.error("Use at least two date folds and four training flows per class.")
    flows, audit = load_data([args.input_csv])
    flows["capture_date"] = capture_dates([args.input_csv], flows).capture_date
    if flows.capture_date.isna().any() or flows.groupby("capture_date").y.nunique().max() != 1:
        raise ValueError("This split expects one known label per capture day, as in CIRA Layer 2.")
    runs, test_days = compare(flows, args.folds, args.train_per_class)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    runs.to_csv(args.output_dir / "runs.csv", index=False)
    test_days.to_csv(args.output_dir / "test_days.csv", index=False)
    keys = ["target_resolver", "model", "setting"]
    metrics = ["macro_f1", "tunnel_recall", "benign_fpr", "average_precision"]
    runs.groupby(keys, as_index=False)[metrics].mean().to_csv(args.output_dir / "summary.csv", index=False)
    with args.input_csv.open("rb") as file:
        audit["input_sha256"] = hashlib.file_digest(file, "sha256").hexdigest()
    audit.update({"folds_per_resolver": args.folds, "train_per_class": args.train_per_class,
                  "min_test_benign": MIN_BENIGN, "min_test_tunnel": MIN_TUNNEL, "train_seed": TRAIN_SEED,
                  "probability_threshold": 0.5, "features": FEATURES})
    (args.output_dir / "audit.json").write_text(json.dumps(audit, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
