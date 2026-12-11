"""Verify saved predictions, export result tables, and create report figures."""

import argparse
import hashlib
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager
import numpy as np
import pandas as pd
from sklearn.metrics import confusion_matrix, f1_score


MODELS = ["RandomForest", "XGBoost", "STCR", "Stacked", "MTL"]
NAMES = {"RandomForest": "随机森林", "XGBoost": "XGBoost", "STCR": "STCR 重实现",
         "Stacked": "堆叠重实现", "MTL": "MTL 两任务", "STCR_no_modulation": "去掉语义调制",
         "STCR_no_attention": "去掉注意力"}


def summarize(study, output, allow_pending_ablation=False):
    from run_study import read_flows, threshold_from_validation
    flows, audit = read_flows()
    manifest = json.loads((study / "manifest.json").read_text())
    for name, expected in manifest["files"].items():
        path = Path(__file__).parent / ("cira_full/" + name if name.endswith(".csv.gz") else name)
        with path.open("rb") as stream:
            assert hashlib.file_digest(stream, "sha256").hexdigest() == expected, name
    rows = []
    tool_rows = []
    matching_splits = {}
    for file in sorted(study.glob("*/*/result.json")):
        result = json.loads(file.read_text())
        scores = np.load(file.parent / "scores.npz")
        if set(scores["train_ids"]) & (set(scores["test_ids"]) | set(scores["validation_ids"])):
            raise AssertionError("Saved split indices overlap.")
        if set(result["train_days"]) & (set(result["test_days"]) | set(result["validation_days"])):
            raise AssertionError("Saved capture days overlap.")
        assert not set(scores["test_ids"]) & set(scores["validation_ids"])
        assert not set(result["test_days"]) & set(result["validation_days"])
        for part, saved in (("train", "train"), ("validation", "validation"), ("test", "test")):
            ids = scores[part + "_ids"]
            assert len(set(ids)) == len(ids)
            assert set(flows.loc[ids, "capture_date"]) == set(result[saved + "_days"])
        for part, saved in (("validation", "val"), ("test", "test")):
            np.testing.assert_array_equal(flows.loc[scores[part + "_ids"], "y"], scores[saved + "_y"])
            assert np.isfinite(scores[saved + "_scores"]).all()
        assert set(flows.loc[scores["test_ids"], "resolver"]) == {result["target"]}
        assert result["target"] not in set(flows.loc[scores["validation_ids"], "resolver"])
        if result["setting"] == "unseen":
            assert result["target"] not in set(flows.loc[scores["train_ids"], "resolver"])
        if result["experiment"].startswith("withhold-"):
            held_tool = result["experiment"].split("-", 1)[1]
            assert held_tool not in set(flows.loc[np.concatenate([scores["train_ids"], scores["validation_ids"]]), "origin"])
        np.testing.assert_allclose(threshold_from_validation(scores["val_y"], scores["val_scores"]), result["threshold"])
        if result["experiment"] == "main":
            key = (result["target"], result["fold"])
            split = (tuple(scores["test_ids"]), tuple(scores["validation_ids"]))
            assert matching_splits.setdefault(key, split) == split
            train_key = (*key, result["setting"])
            assert matching_splits.setdefault(train_key, tuple(scores["train_ids"])) == tuple(scores["train_ids"])
        for rule, threshold in (("fixed", 0.5), ("calibrated", result["threshold"])):
            actual = f1_score(scores["test_y"], scores["test_scores"] >= threshold, average="macro")
            np.testing.assert_allclose(actual, result[rule]["macro_f1"], atol=1e-12)
            matrix = confusion_matrix(scores["test_y"], scores["test_scores"] >= threshold).ravel()
            assert list(matrix) == [result[rule][k] for k in ("tn", "fp", "fn", "tp")]
            base = {k: result[k] for k in ("experiment", "target", "fold", "setting", "seed",
                                          "train_per_class", "model", "train_rows", "validation_rows",
                                          "test_benign", "test_tunnel", "train_seconds")}
            rows.append({**base, "rule": rule, **result[rule]})
            if result["experiment"] == "main":
                for tool in sorted(set(scores["test_origin"])):
                    mask = (scores["test_origin"] == tool) & (scores["test_y"] == 1)
                    if mask.any():
                        tool_rows.append({**base, "rule": rule, "tool": tool, "n": int(mask.sum()),
                                          "recall": float((scores["test_scores"][mask] >= threshold).mean())})
    frame = pd.DataFrame(rows)
    main = frame[frame.experiment.eq("main")]
    assert len(main) == 240 and set(main.model) == set(MODELS)
    ablation_complete = len(frame[frame.experiment.eq("ablation")]) == 48
    if not allow_pending_ablation:
        assert ablation_complete
    assert len(frame[frame.experiment.eq("size")]) == 144
    assert len(frame[frame.experiment.eq("seeds")]) == 96
    assert len(frame[frame.experiment.str.startswith("withhold-")]) == 24
    assert main.groupby(["target", "fold", "setting", "rule"]).size().eq(5).all()
    assert main.train_rows.eq(5000).all()
    assert main.groupby(["target", "fold"]).test_benign.nunique().eq(1).all()
    assert main.groupby(["target", "fold"]).test_tunnel.nunique().eq(1).all()
    unique_test_ids = set()
    for key, (test_ids, validation_ids) in [(k, v) for k, v in matching_splits.items() if len(k) == 2]:
        assert not unique_test_ids.intersection(test_ids), key
        unique_test_ids.update(test_ids)
    output.mkdir(parents=True, exist_ok=True)
    frame.to_csv(output / "all_results.csv", index=False)
    pd.DataFrame(tool_rows).to_csv(output / "tool_results.csv", index=False)
    metrics = ["macro_f1", "tunnel_recall", "benign_fpr", "average_precision", "roc_auc"]
    summary = main.groupby(["model", "setting", "rule"])[metrics].agg(["mean", "std"]).reset_index()
    summary.columns = ["_".join(v).rstrip("_") for v in summary.columns]
    summary.to_csv(output / "main_summary.csv", index=False)
    main.groupby(["model", "setting", "rule", "target"])[metrics].mean().reset_index().to_csv(
        output / "resolver_summary.csv", index=False)
    splits = main[["target", "fold", "test_benign", "test_tunnel"]].drop_duplicates()
    splits.to_csv(output / "test_counts.csv", index=False)
    external = pd.read_csv(study / "external_results.csv")
    assert len(external) == 120
    assert external.groupby(["model", "threshold_rule"]).size().eq(12).all()
    for record in external.to_dict("records"):
        folder = study / f"main_{record['source_target'].replace(' ', '')}_{record['fold']}_seen_73_2500" / record["model"]
        external_scores = np.load(folder / "external_scores.npz")
        for key, metric in (("hkd_scores", "hkd_recall"), ("dnssb_scores", "dnssb_fpr")):
            np.testing.assert_allclose((external_scores[key] >= record["threshold"]).mean(), record[metric])
    external.groupby(["model", "threshold_rule"])[["hkd_recall", "dnssb_fpr"]].agg(["mean", "std", "min", "max"]).to_csv(
        output / "external_summary.csv")
    create_charts(frame, external, output)
    report_data = {"main": summary.to_dict("records"), "records": frame.to_dict("records"),
                   "all_experiments_complete": ablation_complete,
                   "external": external.to_dict("records"), "test_counts": splits.to_dict("records"),
                   "verified_fits": len(frame) // 2,
                   "verified_main_fits": len(main) // 2,
                   "unique_test_benign": int(splits.test_benign.sum()),
                   "unique_test_tunnel": int(splits.test_tunnel.sum())}
    (output / "report_data.json").write_text(json.dumps(report_data, ensure_ascii=False, indent=2))
    (output / "verification.json").write_text(json.dumps({
        "verified_configurations": len(frame) // 2, "external_metric_rows": len(external),
        "all_experiments_complete": ablation_complete,
        "data_fingerprints_match": True, "code_fingerprints_match": True,
        "saved_predictions_match_labels": True, "indices_and_capture_days_disjoint": True,
        "target_test_and_source_validation_resolvers_verified": True,
        "common_test_validation_and_training_sets_verified": True,
        "unique_test_flow_count": len(unique_test_ids),
        "thresholds_reselected_from_validation_only": True,
        "confusion_matrices_f1_and_external_rates_recomputed": True,
        "source_data_audit": audit}, ensure_ascii=False, indent=2))
    print(summary[["model", "setting", "rule", "macro_f1_mean", "tunnel_recall_mean", "benign_fpr_mean"]].to_string(index=False))
    print("Verified fits", len(frame) // 2)


def create_charts(frame, external, output):
    font = "/System/Library/Fonts/Supplemental/Songti.ttc"
    if Path(font).exists():
        font_manager.fontManager.addfont(font)
        plt.rcParams["font.family"] = font_manager.FontProperties(fname=font).get_name()
    plt.rcParams.update({"font.size": 12, "axes.unicode_minus": False, "figure.dpi": 150,
                         "savefig.dpi": 220, "axes.spines.top": False, "axes.spines.right": False})
    main = frame[frame.experiment.eq("main") & frame.rule.eq("fixed")]
    grouped = main.groupby(["model", "setting"]).macro_f1.mean().unstack().reindex(MODELS)
    fig, ax = plt.subplots(figsize=(8, 4.0))
    x = np.arange(5)
    ax.bar(x - .18, grouped.seen, .36, label="训练覆盖目标解析器", color="#35618a")
    ax.bar(x + .18, grouped.unseen, .36, label="留出目标解析器", color="#c16a43")
    ax.set_xticks(x, [NAMES[m] for m in MODELS]); ax.set_ylim(0, 1.08)
    ax.set_ylabel("平均 Macro-F1"); ax.legend(loc="lower center", bbox_to_anchor=(.5, 1.02), ncol=2, fontsize=10)
    for i, name in enumerate(MODELS):
        for dx, setting in ((-.18, "seen"), (.18, "unseen")):
            value = grouped.loc[name, setting]
            ax.text(i + dx, value + .015, f"{value:.3f}", ha="center", fontsize=9)
    fig.tight_layout(); fig.savefig(output / "main_comparison.png"); plt.close(fig)

    matrix = main[main.setting.eq("unseen")].pivot_table(index="model", columns="target", values="macro_f1").reindex(MODELS)
    fig, ax = plt.subplots(figsize=(8, 3.8))
    im = ax.imshow(matrix, vmin=0, vmax=1, cmap="Blues", aspect="auto")
    ax.set_xticks(range(len(matrix.columns)), matrix.columns); ax.set_yticks(range(5), [NAMES[m] for m in MODELS])
    for row in range(5):
        for col in range(len(matrix.columns)):
            value = matrix.iloc[row, col]
            ax.text(col, row, f"{value:.3f}", ha="center", va="center", color="white" if value > .65 else "black")
    fig.colorbar(im, ax=ax, label="Macro-F1");fig.tight_layout();fig.savefig(output / "resolver_heatmap.png");plt.close(fig)

    size = frame[frame.experiment.eq("size") & frame.rule.eq("fixed")]
    fig, ax = plt.subplots(figsize=(8, 3.8))
    for model, color in (("RandomForest", "#35618a"), ("XGBoost", "#c16a43")):
        values = size[size.model.eq(model)].groupby("train_rows").macro_f1.mean()
        ax.plot(values.index, values.values, "o-", label=NAMES[model], color=color)
    ax.set_xlabel("训练流量总数");ax.set_ylabel("留出解析器平均 Macro-F1");ax.set_ylim(0,1)
    ax.set_xticks([1000, 3000, 5000])
    ax.legend(loc="lower center", bbox_to_anchor=(.5, 1.02), ncol=2)
    ax.grid(axis="y", alpha=.2);fig.tight_layout();fig.savefig(output / "learning_curve.png");plt.close(fig)

    ext = external[external.threshold_rule.eq("fixed")].groupby("model")[["hkd_recall", "dnssb_fpr"]].mean().reindex(MODELS)
    fig, axes = plt.subplots(1, 2, figsize=(9, 3.7))
    for ax, metric, title, color in zip(axes, ["hkd_recall", "dnssb_fpr"],
                                      ["HKD 隧道检出率", "DNS.SB 正常误报率"], ["#35618a", "#c16a43"]):
        ax.barh(range(5), 100 * ext[metric], color=color)
        ax.set_yticks(range(5), [NAMES[m] for m in MODELS]);ax.invert_yaxis();ax.set_xlim(0,113);ax.set_title(title)
        ax.set_xlabel("百分比（%）")
        for i, value in enumerate(ext[metric]):ax.text(value * 100 + 1, i, f"{value:.1%}", va="center", fontsize=9)
    fig.tight_layout();fig.savefig(output / "external_validation.png");plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("study", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--allow-pending-ablation", action="store_true",
                        help="For internal report drafts only. Other experiment counts remain mandatory.")
    args = parser.parse_args()
    summarize(args.study, args.output, args.allow_pending_ablation)
