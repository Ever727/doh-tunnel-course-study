"""Assess training-size sensitivity on exactly the same unseen-resolver test flows."""

import argparse
import json
from pathlib import Path

import pandas as pd
from sklearn.metrics import confusion_matrix, f1_score

from compare_detectors import FEATURES, SEEDS, load_data, partitions, supervised_models


TRAIN_SIZES_PER_CLASS = (20, 40, 80)
MODEL_NAMES = ("RandomForest", "XGBoost")


def capture_dates(paths, flows):
    timestamps = pd.concat([pd.read_csv(path, usecols=["TimeStamp"]) for path in paths], ignore_index=True)
    dates = pd.to_datetime(timestamps["TimeStamp"], format="mixed", errors="coerce").dt.date
    return flows[["resolver", "y"]].assign(capture_date=dates)


def compare_train_sizes(development, test_sets):
    records = []
    for resolver, test in test_sets.items():
        outside = development[development.resolver != resolver]
        for seed in SEEDS:
            # The smaller draws are prefixes of the larger draws at the same seed.
            by_class = [outside[outside.y == label].sample(frac=1, random_state=seed) for label in (0, 1)]
            for size_per_class in TRAIN_SIZES_PER_CLASS:
                if min(map(len, by_class)) < size_per_class:
                    raise ValueError(f"{resolver}: fewer than {size_per_class} training flows in a class.")
                train = pd.concat([group.iloc[:size_per_class] for group in by_class])
                if set(train.index) & set(test.index):
                    raise RuntimeError("Training and test records overlap.")
                models = supervised_models(seed)
                for name in MODEL_NAMES:
                    model = models[name].fit(train[FEATURES], train.y)
                    predicted = model.predict_proba(test[FEATURES])[:, 1] >= 0.5
                    tn, fp, fn, tp = confusion_matrix(test.y, predicted, labels=[0, 1]).ravel()
                    records.append({
                        "model": name, "target_resolver": resolver, "seed": seed,
                        "train_per_class": size_per_class, "train_total": len(train),
                        "test_benign": tn + fp, "test_tunnel": tp + fn, "fp": fp, "fn": fn,
                        "tunnel_f1": f1_score(test.y, predicted, zero_division=0),
                        "tunnel_recall": tp / (tp + fn), "false_positive_rate": fp / (tn + fp),
                    })
    return pd.DataFrame(records)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input_csv", nargs="+", type=Path)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    flows, audit = load_data(args.input_csv)
    development, combined_test, test_sets, omitted = partitions(flows, min_test_per_class=6)
    metadata = capture_dates(args.input_csv, flows)
    if metadata.capture_date.notna().any():
        grouped_dates = metadata.dropna(subset=["capture_date"]).groupby(["resolver", "y"]).capture_date
        counts = grouped_dates.agg(first_capture="min", last_capture="max", capture_days="nunique", rows="size")
    else:
        counts = pd.DataFrame(columns=["first_capture", "last_capture", "capture_days", "rows"])
    known_dates = [set(metadata.loc[metadata.y == label, "capture_date"].dropna()) for label in (0, 1)]
    test_dates = set(metadata.loc[combined_test.index, "capture_date"].dropna())
    development_dates = set(metadata.loc[development.index, "capture_date"].dropna())
    sample_counts = pd.DataFrame([
        {"resolver": resolver, "test_normal": int((test.y == 0).sum()),
         "test_tunnel": int((test.y == 1).sum()),
         "zero_false_alarms_upper_95pct": 1 - 0.05 ** (1 / int((test.y == 0).sum()))}
        for resolver, test in test_sets.items()
    ])
    results = compare_train_sizes(development, test_sets)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    counts.to_csv(args.output_dir / "capture_days.csv")
    sample_counts.to_csv(args.output_dir / "test_sample_counts.csv", index=False)
    results.to_csv(args.output_dir / "training_size_runs.csv", index=False)
    metrics = ["tunnel_f1", "tunnel_recall", "false_positive_rate"]
    results.groupby(["model", "train_total"], as_index=False)[metrics].mean().to_csv(
        args.output_dir / "training_size_summary.csv", index=False
    )
    (args.output_dir / "audit.json").write_text(json.dumps({
        "input_rows": audit["input_rows"], "audited_rows": len(flows),
        "rows_with_parsed_capture_date": int(metadata.capture_date.notna().sum()),
        "normal_capture_days": len(known_dates[0]), "tunnel_capture_days": len(known_dates[1]),
        "overlapping_capture_days": len(known_dates[0] & known_dates[1]),
        "mixed_test_capture_days": len(test_dates),
        "mixed_test_capture_days_also_in_development": len(test_dates & development_dates),
        "omitted_resolvers": omitted, "seeds": SEEDS, "train_sizes_per_class": TRAIN_SIZES_PER_CLASS,
    }, indent=2) + "\n", encoding="utf-8")
    print(f"Completed {len(results)} fits across fixed test sets from {len(test_sets)} resolvers.")


if __name__ == "__main__":
    main()
