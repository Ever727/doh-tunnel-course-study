#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

# Use a fresh output directory to rebuild fitted models. Saved delivery results
# intentionally omit model.joblib files and remain available for verification.
PYTHON_BIN="${PYTHON_BIN:-python}"
STUDY_OUTPUT="${STUDY_OUTPUT:-study_rerun}"
FIGURE_OUTPUT="${FIGURE_OUTPUT:-figures_rerun}"
export OMP_NUM_THREADS="${OMP_NUM_THREADS:-1}"
if [[ "$(uname -s)" == "Darwin" ]]; then
  export KMP_DUPLICATE_LIB_OK="${KMP_DUPLICATE_LIB_OK:-TRUE}"
fi

"$PYTHON_BIN" run_study.py --output "$STUDY_OUTPUT"
"$PYTHON_BIN" run_study.py --output "$STUDY_OUTPUT" --models STCR_no_modulation STCR_no_attention --settings unseen --experiment ablation
"$PYTHON_BIN" run_study.py --output "$STUDY_OUTPUT" --models RandomForest XGBoost --settings unseen --sizes 500 1500 2500 --experiment size
"$PYTHON_BIN" run_study.py --output "$STUDY_OUTPUT" --models RandomForest XGBoost --settings unseen --seeds 42 101 --experiment seeds
"$PYTHON_BIN" evaluate_extensions.py tools "$STUDY_OUTPUT"
"$PYTHON_BIN" evaluate_extensions.py external "$STUDY_OUTPUT"
"$PYTHON_BIN" summarize_study.py "$STUDY_OUTPUT" "$FIGURE_OUTPUT"
