"""Run date-isolated, reproducible comparisons and save per-flow predictions."""

import argparse
import hashlib
import json
import os
import platform
from pathlib import Path
from time import perf_counter

import joblib
import numpy as np
import pandas as pd
import sklearn
import torch
import xgboost
from sklearn.metrics import average_precision_score, confusion_matrix, f1_score, roc_auc_score, roc_curve
from sklearn.impute import SimpleImputer
from sklearn.pipeline import make_pipeline

from check_training_size import capture_dates
from compare_capture_days import capture_day_folds
from compare_detectors import FEATURES, boosting, load_data, matched_training_sets, random_forest
from paper_models import NeuralDetector, StackedDetector


BASE = Path(__file__).parent
DATA = BASE / "cira_full/cira_layer2.csv.gz"
MAIN_MODELS = ["RandomForest", "XGBoost", "STCR", "Stacked", "MTL"]
TOOLS = {"dns2tcp": 0, "dnscat2": 1, "iodine": 2}


def read_flows():
    flows, audit = load_data([DATA])
    metadata = pd.read_csv(DATA, usecols=["CaptureOrigin"])
    flows["capture_date"] = capture_dates([DATA], flows).capture_date.astype(str)
    flows["origin"] = metadata.loc[flows.index, "CaptureOrigin"]
    flows["tool"] = flows.origin.map(TOOLS).fillna(-1).astype(int)
    if flows.capture_date.eq("NaT").any():
        raise ValueError("Missing capture date.")
    return flows, audit


def validation_split(development, target, fold, minimum_train):
    source = development.loc[development.resolver != target]
    chosen = []
    for label in (0, 1):
        counts = source.loc[source.y == label, "capture_date"].value_counts().sort_index()
        eligible = []
        for day, count in counts.items():
            remaining = development.loc[(development.y == label) & (development.capture_date != day)]
            if count >= 300 and (remaining.resolver == target).sum() >= minimum_train // 4 and (
                remaining.resolver != target).sum() >= minimum_train:
                eligible.append(day)
        if not eligible:
            raise ValueError(f"No valid validation day for {target}, label {label}.")
        chosen.append(eligible[(fold - 1) % len(eligible)])
    validation = source.loc[source.capture_date.isin(chosen)]
    validation = pd.concat([g.sample(n=min(len(g), 2500), random_state=73) for _, g in validation.groupby("y")])
    train_pool = development.loc[~development.capture_date.isin(chosen)]
    return train_pool, validation


def threshold_from_validation(y, scores):
    fpr, tpr, thresholds = roc_curve(y, scores, drop_intermediate=False)
    positives, negatives = (y == 1).sum(), (y == 0).sum()
    tp, fp = tpr * positives, fpr * negatives
    fn, tn = positives - tp, negatives - fp
    positive_f1 = 2 * tp / np.maximum(2 * tp + fp + fn, 1)
    negative_f1 = 2 * tn / np.maximum(2 * tn + fp + fn, 1)
    index = np.argmax((positive_f1 + negative_f1) / 2)
    return float(thresholds[index])


def measurements(y, scores, threshold):
    predicted = scores >= threshold
    tn, fp, fn, tp = confusion_matrix(y, predicted, labels=[0, 1]).ravel()
    return {"tn": int(tn), "fp": int(fp), "fn": int(fn), "tp": int(tp),
            "macro_f1": float(f1_score(y, predicted, average="macro", zero_division=0)),
            "tunnel_recall": float(tp / (tp + fn)), "benign_fpr": float(fp / (tn + fp)),
            "average_precision": float(average_precision_score(y, scores)),
            "roc_auc": float(roc_auc_score(y, scores))}


def fit_detector(name, train, seed):
    x, y = train[FEATURES].to_numpy(), train.y.to_numpy()
    if name in ("RandomForest", "XGBoost"):
        estimator = random_forest(seed) if name == "RandomForest" else boosting(seed)
        model = make_pipeline(SimpleImputer(strategy="median"), estimator).fit(x, y)
    else:
        model = StackedDetector(seed) if name == "Stacked" else NeuralDetector(name, seed)
        model.fit(x, y, groups=train.capture_date.to_numpy(), tools=train.tool.to_numpy())
    return model


def predict(model, x):
    return model.predict_proba(x)[:, 1] if hasattr(model, "predict_proba") else model.predict(x)


def execute(name, train, validation, test, context, output):
    identifier = "_".join(str(context[key]).replace(" ", "") for key in
                          ("experiment", "target", "fold", "setting", "seed", "train_per_class"))
    folder = output / identifier / name
    if (folder / "result.json").exists():
        return
    if set(train.index) & set(test.index) or set(train.index) & set(validation.index):
        raise RuntimeError("Overlapping training and evaluation rows.")
    if set(train.capture_date) & (set(test.capture_date) | set(validation.capture_date)):
        raise RuntimeError("Training and evaluation capture dates overlap.")
    if set(validation.capture_date) & set(test.capture_date):
        raise RuntimeError("Validation and test dates overlap.")
    start = perf_counter()
    model = fit_detector(name, train, context["seed"])
    training_seconds = perf_counter() - start
    start = perf_counter()
    val_scores = predict(model, validation[FEATURES].to_numpy())
    test_scores = predict(model, test[FEATURES].to_numpy())
    prediction_seconds = perf_counter() - start
    if not np.isfinite(val_scores).all() or not np.isfinite(test_scores).all():
        raise RuntimeError("Non-finite scores.")
    threshold = threshold_from_validation(validation.y.to_numpy(), val_scores)
    result = {**context, "model": name, "train_rows": len(train), "validation_rows": len(validation),
              "test_rows": len(test), "test_benign": int((test.y == 0).sum()),
              "test_tunnel": int((test.y == 1).sum()), "threshold": threshold,
              "train_days": sorted(train.capture_date.unique()),
              "validation_days": sorted(validation.capture_date.unique()),
              "test_days": sorted(test.capture_date.unique()),
              "train_target_per_class": train.loc[train.resolver == context["target"], "y"].value_counts().to_dict(),
              "train_seconds": training_seconds, "predict_seconds": prediction_seconds,
              "fixed": measurements(test.y.to_numpy(), test_scores, 0.5),
              "calibrated": measurements(test.y.to_numpy(), test_scores, threshold),
              "validation": measurements(validation.y.to_numpy(), val_scores, threshold)}
    if hasattr(model, "transformer"):
        result["features"] = [FEATURES[i] for i in model.transformer.selected]
        result["training_loss"] = model.history
    folder.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(folder / "scores.npz", train_ids=train.index.to_numpy(),
                        validation_ids=validation.index.to_numpy(), test_ids=test.index.to_numpy(),
                        val_y=validation.y.to_numpy(), val_scores=val_scores, test_y=test.y.to_numpy(),
                        test_scores=test_scores, test_origin=test.origin.to_numpy(dtype=str))
    joblib.dump(model, folder / "model.joblib", compress=3)
    temporary = folder / "result.tmp"
    temporary.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    temporary.replace(folder / "result.json")
    print(f"{identifier} {name} fixed F1 {result['fixed']['macro_f1']:.3f}, "
          f"validated F1 {result['calibrated']['macro_f1']:.3f}, train {training_seconds:.1f}s", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=BASE / "study")
    parser.add_argument("--models", nargs="+", default=MAIN_MODELS)
    parser.add_argument("--targets", nargs="+", default=None)
    parser.add_argument("--folds", nargs="+", type=int, default=[1, 2, 3])
    parser.add_argument("--settings", nargs="+", default=["seen", "unseen"])
    parser.add_argument("--seeds", nargs="+", type=int, default=[73])
    parser.add_argument("--sizes", nargs="+", type=int, default=[2500])
    parser.add_argument("--experiment", default="main")
    args = parser.parse_args()
    flows, audit = read_flows()
    args.output.mkdir(parents=True, exist_ok=True)
    manifest = {"data": audit, "python": platform.python_version(), "torch": torch.__version__,
                "sklearn": sklearn.__version__, "xgboost": xgboost.__version__,
                "numpy": np.__version__, "pandas": pd.__version__, "platform": platform.platform(),
                "torch_threads": torch.get_num_threads(), "features": FEATURES, "files": {},
                "omp_num_threads": os.environ.get("OMP_NUM_THREADS"),
                "kmp_duplicate_lib_ok": os.environ.get("KMP_DUPLICATE_LIB_OK")}
    for file in [DATA, BASE / "paper_models.py", Path(__file__), BASE / "compare_capture_days.py",
                 BASE / "compare_detectors.py"]:
        with file.open("rb") as stream:
            manifest["files"][file.name] = hashlib.file_digest(stream, "sha256").hexdigest()
    manifest_path = args.output / "manifest.json"
    if manifest_path.exists() and json.loads(manifest_path.read_text())["files"] != manifest["files"]:
        raise RuntimeError("Data or implementation changed. Use a new output directory.")
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n")
    for target in args.targets or sorted(flows.resolver.unique()):
        for fold, (_, development, test) in enumerate(capture_day_folds(flows, target, 3), 1):
            if fold not in args.folds:
                continue
            # Freeze validation dates for all sample-size experiments using the largest common size.
            pool, validation = validation_split(development, target, fold, 2500)
            for size in args.sizes:
                for seed in args.seeds:
                    seen, unseen, _ = matched_training_sets(pool, target, seed, size)
                    for setting, train in (("seen", seen), ("unseen", unseen)):
                        if setting not in args.settings:
                            continue
                        context = {"experiment": args.experiment, "target": target, "fold": fold,
                                   "setting": setting, "seed": seed, "train_per_class": size}
                        for name in args.models:
                            execute(name, train, validation, test, context, args.output)


if __name__ == "__main__":
    main()
