# 复跑与核验

数据和训练结果来自已完成的实验。本次归档保持正式训练代码与输入不变，不重新选择参数或改变结果。

## 1. 文件完整性

在仓库根目录运行，Python 标准库即可：

```bash
python3 tools/verify_repository.py
```

检查仓库文件摘要、两组正式实验的代码/输入指纹、配置数量和模型数量。它不替代逐流指标重算。

## 2. 环境

原环境是 Python 3.12.13、macOS ARM64、CPU。依赖的实际版本保存在 `experiments/binary/requirements.txt` 和 `experiments/sequence/requirements.txt`。不同平台和库版本可能影响训练数值、早停轮次和中文字体显示。

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r experiments/binary/requirements.txt
export OMP_NUM_THREADS=1
```

本次 macOS 环境中 PyTorch 与 XGBoost 共存另用了 `KMP_DUPLICATE_LIB_OK=TRUE`。序列入口会设置这两项；手动执行二分类入口时，在同一终端中设置：

```bash
export KMP_DUPLICATE_LIB_OK=TRUE
```

## 3. 核对二分类结果，不重新训练

在仓库根目录执行：

```bash
python experiments/binary/summarize_study.py \
  experiments/binary/study_complete \
  local_checks/binary/figures
```

入口重新检查代码和数据指纹、按日期隔离、标签、阈值、混淆矩阵并生成汇总图表。正式配置为 276；固定阈值和验证集选阈值分别计分，汇总表含 552 行。

## 4. 核对序列结果与已保存模型

```bash
python experiments/sequence/code/reproduce.py \
  --verify-only --output local_checks/sequence
```

入口重算 56 组指标、重载 44 个模型、检查连接划分，并重放原型的近邻记忆库更新。输出写入新目录，不覆盖交付结果。

## 5. 重新训练

二分类：

```bash
bash experiments/binary/rerun_all.sh
```

默认写入 `experiments/binary/study_rerun/` 和 `figures_rerun/`。可用 `PYTHON_BIN`、`STUDY_OUTPUT`、`FIGURE_OUTPUT` 调整。模型训练可能耗时较长，具体取决于 CPU。

序列：

```bash
python experiments/sequence/code/reproduce.py \
  --output experiments/sequence/reproduced
```

这会执行 42 组主比较、12 组消融及 2 组额外长度试验，再核验并绘图。正式结果目录不要作为新训练输出；入口会跳过已有结果。改动核心代码后应使用全新输出目录。

## 6. 从原始抓包重新提取

模型训练可直接用仓库中的处理后输入。只有检查特征提取时才需要 [Release 附件](https://github.com/Ever727/doh-tunnel-course-study/releases/tag/study-2026-12-11)。

HKD 连接：下载 `hkd_complete.zip` 后，在仓库根目录执行：

```bash
python experiments/sequence/code/prepare_raw.py \
  /实际下载位置/hkd_complete.zip local_checks/raw_pcaps
python experiments/sequence/code/extract_sequences.py \
  local_checks/raw_pcaps local_checks/extracted_sequences
```

比较数组内容与 `session_id`。NPZ 容器的生成时间可能改变整个文件的字节摘要，不要直接覆盖原 `data/`。

外部统计量：将 `external-source-materials.zip` 解压到新目录。它包含原 `prepare_external.py` 所需的 `hkddoh.csv`、`dohgen_256m.tar.gz`、`dohlyzer/`、两个版本 tree 文件；具体参数查看该脚本 `--help`。其中 DNS.SB 输入是原始档案的有界前缀，不是整个 3.8 GB PCAP。

## 7. 查看模型结果

二分类每个配置包含 `result.json`、`scores.npz`、`model.joblib`。本仓库保留了模型，与早期为压缩体积而省略模型的离线包不同。序列神经网络保存 `weights.pt`；RF/XGBoost 保存预测和训练设定，未另保存序列试验的树模型文件。

所有源码和数据的具体解释，见 [二分类说明](../experiments/binary/README.md) 与 [序列说明](../experiments/sequence/README.txt)。
