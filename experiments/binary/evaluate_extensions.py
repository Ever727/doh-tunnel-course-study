"""Evaluate external labels separately and run leave-one-tool diagnostics."""

import argparse
import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

# Match the training entry point's Torch-before-XGBoost loading order on macOS.
from run_study import execute, predict, read_flows, validation_split
from compare_capture_days import capture_day_folds
from compare_detectors import FEATURES, matched_training_sets


def external(study, data_dir):
    tunnel = pd.read_csv(data_dir / "hkd_tunnel_unique.csv.gz")[FEATURES]
    benign = pd.read_csv(data_dir / "dnssb_benign.csv")[FEATURES]
    cira, _ = read_flows()
    # Normalize numeric dtypes before hashing so 1 and 1.0 have identical fingerprints.
    known = set(pd.util.hash_pandas_object(cira[FEATURES].astype("float64").round(6), index=False))
    overlap = pd.util.hash_pandas_object(tunnel.astype("float64").round(6), index=False).isin(known)
    benign_overlap = pd.util.hash_pandas_object(benign.astype("float64").round(6), index=False).isin(known)
    tunnel = tunnel.loc[~overlap]
    benign = benign.loc[~benign_overlap]
    records = []
    for file in sorted(study.glob("main_*_seen_*/*/result.json")):
        result = json.loads(file.read_text())
        folder = file.parent
        model = joblib.load(folder / "model.joblib")
        positive = predict(model, tunnel.to_numpy())
        negative = predict(model, benign.to_numpy())
        np.savez_compressed(folder / "external_scores.npz", hkd_scores=positive, dnssb_scores=negative)
        for rule, threshold in (("fixed", 0.5), ("calibrated", result["threshold"])):
            records.append({"model": result["model"], "source_target": result["target"],
                            "fold": result["fold"], "threshold_rule": rule, "threshold": threshold,
                            "hkd_n": len(positive), "hkd_tp": int((positive >= threshold).sum()),
                            "hkd_recall": float((positive >= threshold).mean()),
                            "dnssb_n": len(negative), "dnssb_fp": int((negative >= threshold).sum()),
                            "dnssb_fpr": float((negative >= threshold).mean())})
    expected = {"RandomForest", "XGBoost", "STCR", "Stacked", "MTL"}
    frame = pd.DataFrame(records)
    if set(frame.model) != expected or not frame.groupby(["model", "threshold_rule"]).size().eq(12).all():
        raise RuntimeError("External evaluation requires all 60 seen-resolver fitted models.")
    frame.to_csv(study / "external_results.csv", index=False)
    (study / "external_overlap_audit.json").write_text(json.dumps({
        "hkd_unique_before_overlap_check": len(overlap), "overlap_with_cira_at_six_decimals": int(overlap.sum()),
        "dnssb_overlap_with_cira_at_six_decimals": int(benign_overlap.sum()),
        "fingerprint_dtype": "float64, rounded to six decimals",
        "hkd_evaluated": len(tunnel), "dnssb_evaluated": len(benign),
        "aggregate": "Mean across 12 source-only models per method; the external sets are reused."}, indent=2))
    print(frame.groupby(["model", "threshold_rule"])[["hkd_recall", "dnssb_fpr"]].mean().round(4))


def leave_tool_out(study):
    flows, _ = read_flows()
    for target in sorted(flows.resolver.unique()):
        for fold, (_, development, test) in enumerate(capture_day_folds(flows, target, 3), 1):
            pool, validation = validation_split(development, target, fold, 2500)
            for tool in ("dns2tcp", "dnscat2", "iodine"):
                selected_test = test.loc[(test.y == 0) | test.origin.eq(tool)]
                if (selected_test.y == 1).sum() < 20:
                    continue
                selected_pool = pool.loc[~pool.origin.eq(tool)]
                selected_validation = validation.loc[~validation.origin.eq(tool)]
                if selected_validation.y.nunique() != 2:
                    # Use all other source-side days for validation when the original tunnel day
                    # consists only of the withheld tool. The new days remain globally excluded.
                    candidate = development.loc[~development.origin.eq(tool)]
                    selected_pool, selected_validation = validation_split(candidate, target, fold, 2500)
                seen, _, _ = matched_training_sets(selected_pool, target, 73, 2500)
                if tool in set(seen.origin) or tool in set(selected_validation.origin):
                    raise RuntimeError("Held-out tool appeared in training or threshold selection.")
                context = {"experiment": "withhold-" + tool, "target": target, "fold": fold,
                           "setting": "seen", "seed": 73, "train_per_class": 2500}
                execute("XGBoost", seen, selected_validation, selected_test, context, study)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["external", "tools"])
    parser.add_argument("study", type=Path)
    parser.add_argument("--external-data", type=Path, default=Path(__file__).parent / "external")
    args = parser.parse_args()
    if args.mode == "external":
        external(args.study, args.external_data)
    else:
        leave_tool_out(args.study)
