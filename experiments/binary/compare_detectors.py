"""Compare five offline DoH flow classifiers on shared, fixed test sets."""

import argparse
import hashlib
import json
from pathlib import Path
from time import perf_counter

import numpy as np
import pandas as pd
import sklearn
import xgboost
from sklearn.ensemble import IsolationForest, RandomForestClassifier
from sklearn.feature_selection import RFE
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, confusion_matrix, f1_score
from sklearn.model_selection import StratifiedKFold, train_test_split
from sklearn.neighbors import LocalOutlierFactor
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.svm import OneClassSVM
from xgboost import XGBClassifier


RESOLVER_ADDRESSES = {
    "AdGuard": ("176.103.130.130", "176.103.130.131"),
    "Cloudflare": ("1.1.1.1", "104.16.248.249", "104.16.249.249"),
    "Google DNS": ("8.8.8.8", "8.8.4.4"),
    "Quad9": ("9.9.9.9", "9.9.9.10", "9.9.9.11", "149.112.112.10", "149.112.112.112"),
}
IP_TO_RESOLVER = {ip: name for name, ips in RESOLVER_ADDRESSES.items() for ip in ips}
BASE_FEATURES = ("Duration", "FlowBytesSent", "FlowSentRate", "FlowBytesReceived", "FlowReceivedRate")
FEATURE_SUFFIXES = ("Variance", "StandardDeviation", "Mean", "Median", "Mode", "SkewFromMedian",
                    "SkewFromMode", "CoefficientofVariation")
FEATURES = list(BASE_FEATURES) + [
    prefix + suffix
    for prefix in ("PacketLength", "PacketTime", "ResponseTimeTime")
    for suffix in FEATURE_SUFFIXES
]
SEEDS = (42, 73, 101)


def load_data(paths):
    raw = pd.concat([pd.read_csv(path, usecols=["SourceIP", "DestinationIP", "Label", *FEATURES])
                     for path in paths], ignore_index=True)
    start = len(raw)
    raw["y"] = raw["Label"].str.strip().str.lower().map({"benign": 0, "malicious": 1})
    raw = raw.dropna(subset=["y"]).copy()
    ignored_labels = start - len(raw)
    raw["y"] = raw["y"].astype(int)
    source = raw["SourceIP"].map(IP_TO_RESOLVER)
    destination = raw["DestinationIP"].map(IP_TO_RESOLVER)
    unambiguous = source.notna() ^ destination.notna()
    audit = {
        "input_rows": start,
        "excluded_labels": ignored_labels,
        "resolver_at_source_only": int((source.notna() & destination.isna()).sum()),
        "resolver_at_destination_only": int((source.isna() & destination.notna()).sum()),
        "no_resolver_match": int((source.isna() & destination.isna()).sum()),
        "both_endpoints_match": int((source.notna() & destination.notna()).sum()),
    }
    raw["resolver"] = destination.fillna(source)
    usable = raw.loc[unambiguous, ["resolver", "y", *FEATURES]].copy()
    usable[FEATURES] = usable[FEATURES].apply(pd.to_numeric, errors="coerce").replace(
        [np.inf, -np.inf], np.nan
    )
    # Mirror rows can differ in identifiers while containing identical model inputs.
    duplicates = usable.groupby(FEATURES, sort=False, dropna=False)
    conflicting = (duplicates["y"].transform("nunique") > 1) | (
        duplicates["resolver"].transform("nunique") > 1
    )
    audit["excluded_conflicting_rows"] = int(conflicting.sum())
    consistent = usable.loc[~conflicting]
    flows = consistent.drop_duplicates(FEATURES).copy()
    audit["collapsed_duplicate_rows"] = len(consistent) - len(flows)
    audit["rows_after_audit"] = len(flows)
    audit["by_resolver"] = {
        name: {"benign": int((group.y == 0).sum()), "tunnel": int((group.y == 1).sum())}
        for name, group in flows.groupby("resolver")
    }
    return flows, audit


def partitions(flows, min_test_per_class):
    test_sets, omitted = {}, {}
    for name, group in flows.groupby("resolver"):
        counts = group.y.value_counts().reindex([0, 1], fill_value=0)
        # Round held-out counts independently by class and retain development records.
        test_counts = (counts * 0.2).round().astype(int)
        if test_counts.min() < min_test_per_class or (counts - test_counts).min() < 3:
            omitted[name] = {"benign": int(counts[0]), "tunnel": int(counts[1])}
            continue
        test_sets[name] = flows.loc[np.concatenate([
            group[group.y == label].sample(n=test_counts[label], random_state=73).index
            for label in (0, 1)
        ])]
    if len(test_sets) < 2:
        raise ValueError("At least two resolvers need enough records in both classes.")
    test = pd.concat(list(test_sets.values()))
    # Resolver groups without valid tests can still contribute development data.
    return flows.drop(test.index), test, test_sets, omitted


def matched_training_sets(development, target, seed, per_class_cap):
    """Replace up to a quarter of each class with target-resolver training flows."""
    outside, inside = development[development.resolver != target], development[development.resolver == target]
    same, unseen, swaps = [], [], {}
    for label in (0, 1):
        candidates = outside[outside.y == label]
        n = min(len(candidates), per_class_cap)
        batch = candidates.sample(n=n, random_state=seed)
        options = inside[inside.y == label]
        k = min(n // 4, len(options))
        if k < 1:
            raise ValueError(f"Resolver {target!r} has too few development samples for class {label}.")
        swap_in = options.sample(n=k, random_state=seed)
        unseen.append(batch)
        same.extend([batch.iloc[k:], swap_in])
        swaps[str(label)] = k
    include, exclude = pd.concat(same), pd.concat(unseen)
    if not include.y.value_counts().sort_index().equals(exclude.y.value_counts().sort_index()):
        raise RuntimeError("Matched training sets must have identical class counts.")
    return include, exclude, swaps


def random_forest(seed):
    return RandomForestClassifier(n_estimators=100, random_state=seed, n_jobs=1)


def boosting(seed, n_estimators=100):
    return XGBClassifier(n_estimators=n_estimators, max_depth=4, learning_rate=0.1,
                         tree_method="hist", eval_metric="logloss", random_state=seed, n_jobs=1)


def supervised_models(seed):
    return {
        "LogisticRegression": make_pipeline(SimpleImputer(strategy="median"), StandardScaler(),
                                            LogisticRegression(max_iter=2000)),
        "RandomForest": make_pipeline(SimpleImputer(strategy="median"), random_forest(seed)),
        "XGBoost": make_pipeline(SimpleImputer(strategy="median"), boosting(seed)),
        "PLOS_RFE_XGB": make_pipeline(SimpleImputer(strategy="median", keep_empty_features=True),
                                      RFE(boosting(seed, 64), n_features_to_select=13, step=4), boosting(seed)),
    }


def detector_scores(x_fit, y_fit, x_score, seed):
    transform = make_pipeline(SimpleImputer(strategy="median", keep_empty_features=True), StandardScaler())
    fit = transform.fit_transform(x_fit)
    score = transform.transform(x_score)
    normal = fit[np.asarray(y_fit) == 0]
    forest = IsolationForest(n_estimators=100, random_state=seed, n_jobs=1).fit(fit)
    svm = OneClassSVM(nu=0.1, gamma="scale").fit(normal)
    lof = LocalOutlierFactor(n_neighbors=min(20, len(normal) - 1), novelty=True).fit(normal)
    return np.column_stack([-model.score_samples(score) for model in (forest, svm, lof)])


def herald_predictions(x_train, y_train, x_test, seed):
    """Adapt HERALD's anomaly-score ensemble to shared test sets using out-of-fold scores."""
    scores = np.empty((len(x_train), 3))
    for fit, held_out in StratifiedKFold(3, shuffle=True, random_state=seed).split(x_train, y_train):
        scores[held_out] = detector_scores(x_train.iloc[fit], y_train.iloc[fit], x_train.iloc[held_out], seed)
    ranks = np.array([average_precision_score(y_train, column) for column in scores.T])
    selected = ranks >= 0.9 * ranks.max()
    meta = random_forest(seed).fit(scores[:, selected], y_train)
    test_scores = detector_scores(x_train, y_train, x_test, seed)
    return meta.predict_proba(test_scores[:, selected])[:, 1], np.array(["IF", "OCSVM", "LOF"])[selected].tolist()


def evaluate(train, test, setting, target, seed, swaps):
    if set(train.index) & set(test.index):
        raise RuntimeError("Training and test rows overlap.")
    x_train, y_train, x_test, y_test = train[FEATURES], train.y, test[FEATURES], test.y
    models = supervised_models(seed)
    results = []
    for name in [*models, "HERALD_adapted"]:
        start = perf_counter()
        if name == "HERALD_adapted":
            probabilities, selected = herald_predictions(x_train, y_train, x_test, seed)
        else:
            model = models[name].fit(x_train, y_train)
            probabilities = model.predict_proba(x_test)[:, 1]
            selected = list(np.array(FEATURES)[model.named_steps["rfe"].support_]) if name == "PLOS_RFE_XGB" else []
        seconds = perf_counter() - start
        prediction = (probabilities >= 0.5).astype(int)
        true_negative, false_positive, false_negative, true_positive = confusion_matrix(
            y_test, prediction, labels=[0, 1]
        ).ravel()
        results.append({
            "model": name, "setting": setting, "target_resolver": target, "seed": seed,
            "train_benign": int((y_train == 0).sum()), "train_tunnel": int((y_train == 1).sum()),
            "test_benign": int((y_test == 0).sum()), "test_tunnel": int((y_test == 1).sum()),
            "target_benign_in_train": swaps.get("0", 0), "target_tunnel_in_train": swaps.get("1", 0),
            "tn": int(true_negative), "fp": int(false_positive), "fn": int(false_negative), "tp": int(true_positive),
            "tunnel_f1": f1_score(y_test, prediction, zero_division=0),
            "tunnel_recall": float(true_positive / (true_positive + false_negative)),
            "benign_false_positive_rate": float(false_positive / (true_negative + false_positive)),
            "average_precision": average_precision_score(y_test, probabilities),
            "fit_and_predict_seconds": seconds, "selected_features_or_detectors": "|".join(selected),
        })
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input_csv", nargs="+", type=Path, help="One merged CSV or separate labeled CSV files.")
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--min-test-per-class", type=int, default=6,
                        help="Minimum test count for each label and resolver. Default is for pilots only.")
    parser.add_argument("--train-per-class-cap", type=int, default=2500,
                        help="Max training records per class, to limit CPU and memory.")
    args = parser.parse_args()
    if args.min_test_per_class < 1 or args.train_per_class_cap < 12:
        parser.error("Minimum test count must be positive and training cap must be at least 12.")
    flows, audit = load_data(args.input_csv)
    development, combined, test_sets, omitted = partitions(flows, args.min_test_per_class)
    audit.update({"unscored_resolvers": omitted, "input_files": [
        {"name": path.name, "sha256": hashlib.file_digest(path.open("rb"), "sha256").hexdigest()}
        for path in args.input_csv
    ], "versions": {"numpy": np.__version__, "pandas": pd.__version__, "sklearn": sklearn.__version__,
                    "xgboost": xgboost.__version__}, "seeds": SEEDS, "features": FEATURES,
       "test_split_seed": 73, "min_test_per_class": args.min_test_per_class,
       "train_per_class_cap": args.train_per_class_cap})
    records = []
    for seed in SEEDS:
        train = pd.concat([group.sample(n=min(len(group), args.train_per_class_cap), random_state=seed)
                           for _, group in development.groupby("y")])
        records.extend(evaluate(train, combined, "mixed", "All scored resolvers", seed, {}))
        for resolver, test in test_sets.items():
            include, exclude, swaps = matched_training_sets(development, resolver, seed, args.train_per_class_cap)
            records.extend(evaluate(include, test, "target_in_train", resolver, seed, swaps))
            records.extend(evaluate(exclude, test, "target_held_out", resolver, seed, {}))
        print(f"Finished seed {seed} ({len(records)} model evaluations)", flush=True)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    df = pd.DataFrame(records)
    df.to_csv(args.output_dir / "runs.csv", index=False)
    metrics = ["tunnel_f1", "tunnel_recall", "benign_false_positive_rate", "average_precision"]
    group_cols = ["model", "setting", "target_resolver", "test_benign", "test_tunnel"]
    df.groupby(group_cols, as_index=False)[metrics].mean().to_csv(args.output_dir / "summary.csv", index=False)
    (args.output_dir / "audit.json").write_text(json.dumps(audit, indent=2) + "\n", encoding="utf-8")
    print(f"Audited {len(flows)} flows. Results in {args.output_dir}")


if __name__ == "__main__":
    main()
