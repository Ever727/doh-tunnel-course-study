"""Package verified results without the environment or serialized fitted models."""

import csv
import hashlib
import json
import shutil
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
REPRO = ROOT / "outputs/doh_proposal/reproduction"
OUT = ROOT / "outputs/doh_final"
STUDY = REPRO / "study_complete"
FIGURES = OUT / "figures"
verification = json.loads((FIGURES / "verification.json").read_text())
assert verification["verified_configurations"] == 276
assert verification["all_experiments_complete"]
assert len(list(STUDY.glob("*/*/result.json"))) == 276
assert (OUT / "DoH隧道检测课程研究报告.docx").exists()

readme = """# DoH 隧道检测课程研究实验包

本包对应《DoH 隧道检测的跨解析器复现实验》，整理日期为 2026 年 12 月 1 日。

## 完成内容

- 五种方法的 120 组主实验。随机森林、XGBoost、STCR 核心架构重实现、GRU/LSTM 堆叠重实现、MTL-DoHTA 两任务变体。
- STCR 模块消融 24 组、训练样本量对照 72 组、额外训练随机种子 48 组、未知隧道工具诊断 12 组，共 276 组配置记录。
- 每组记录有固定阈值与验证集阈值两套指标，故 all_results.csv 有 552 行。堆叠内部还训练多个基模型，这里按一个完整配置计数。
- 60 个主实验已拟合模型分别预测 HKD 与 DNS.SB，形成 120 行外部评估记录。外部集合在不同模型间复用，不能把重复预测计作更多独立样本。
- 已核对源文件指纹、逐流标签、三组索引与日期隔离、共同测试集合、源侧阈值及重新计算的混淆矩阵。核验结果见 figures/verification.json。

## 阅读顺序

1. 阅读 Word 报告，理解数据划分和各项结果的含义。
2. 查看 figures/main_summary.csv、resolver_summary.csv、external_summary.csv 和四张 PNG 图。
3. 检查 study_complete 下具体配置的 result.json 和 scores.npz。
4. 需要重训时，使用下面的环境和命令。

## 数据清单

| 文件 | 内容 | 规模 |
| --- | --- | --- |
| cira_full/cira_layer2.csv.gz | 五个来源文件中的已知 DoH 流，含来源和日期 | 原始 269,643 条，清洗后 268,824 条 |
| external/hkd_tunnel_unique.csv.gz | 作者公开 HKD 预处理表的去重隧道向量 | 5,258 条 |
| external/dnssb_benign.csv | DoH-Gen DNS.SB 抓包前段提取的正常流 | 201 条 |

主数据覆盖 AdGuard、Cloudflare、Google DNS、Quad9。标签为正常或隧道，模型只使用 manifest.json 中的 29 项统计量。IP、端口、日期和来源不进入主二分类输入。MTL 的辅助工具标签只用于训练工具分支。

主数据去除 341 条相同统计特征却标签或解析器有冲突的记录，再合并 478 条重复向量。正常与隧道采集日完全分离。日期作为近似采集分组，同一长采集跨午夜时仍可能相关。

HKD 原表的 105,160 条隧道记录只有 5,258 个不同向量；19,746 条正常记录复用了 CIRA 来源，因此不纳入外部正常测试。DNS.SB 只有一次抓包约 29 分钟的前段，不能代表该解析器的全部流量分布。外部集合与主数据统一 float64 并四舍五入到六位小数后检查重叠，详见 external_overlap_audit.json。

## 划分与训练预算

每个目标解析器选择三组日期，每组一个正常日加一个隧道日，测试日期在所有训练来源中整体排除。然后在其他解析器选择验证日期，再从训练池整体排除验证日期。每类验证流最多 2,500 条。

两种设置的训练样本均为正常 2,500 条加隧道 2,500 条。seen 中每类包含目标解析器 625 条，unseen 的 5,000 条全部来自其他解析器。两者使用相同测试集与源侧验证集。主种子为 73。特征处理仅拟合训练数据，堆叠的五个内部折按日期分组，并在折内单独拟合 RFE 和标准化。

其他解析器的样本在每个类别的合并池内随机抽取，没有要求三个来源等量。训练规模端点的 5,000 条设置与主实验树模型留出设置重复，运行记录数不表示独立采集次数。

目录名格式为 `实验_目标_日期组_设置_种子_每类训练量/方法/`。每个 scores.npz 保留 train_ids、validation_ids、test_ids、val_y、val_scores、test_y、test_scores、test_origin。索引对应主 CSV 原始行号。result.json 保留日期、样本数、阈值、耗时和两套指标。

主表阈值为 0.5。补充阈值在验证集上使 Macro-F1 最大化，之后用于固定测试集。各目标与日期组等权平均，不把每条流等权混合后重新计算 F1。训练规模与种子实验只运行两种树模型；神经网络主表只有一个种子。

## 复现范围

- STCR 采用七个残差卷积块、语义调制、四头 ReLU 注意力与 Focal Loss。原文按互信息阈值得到 19 项输入，本地固定取训练互信息前 19 项。卷积宽度 32、核长 3 等参数为本地选择。
- 堆叠保留两种 GRU、两种 LSTM 和 XGBoost 元分类器，采用 PyTorch 与按日期分组的折外训练。每条流是一个时间步。原作者的划分和数据预处理范围与这里不同。
- MTL 采用共享 CNN、训练随机森林重要性直接静态加权和 GradNorm，保留二分类与工具分类两个任务。工具损失仅在隧道样本上计算。没有实现原论文的 DoH / 非 DoH 第三项任务。采用批量 128、GradNorm 系数 1.5 和最后第 50 轮模型；原文实验说明给出批量 32、系数 1.9，并选择最佳轮次。未复现原文的超参数优化流程。
- AdaDoHTool 与 TGM 已核查文献和所需输入，未执行完整序列训练。它们需要成对的原始正常/隧道抓包或 TLS 记录序列。本包的 DNS.SB 抓包提取只补足正常侧验证。
- HERALD 的小样本预实验属于历史探索，不进入本次正式主表。CO-DEFEND 为分布式学习相关工作。

这些是指定数据和训练预算下的受控比较。不能把本地分数表述为原论文结果，也不能由此判断各方法充分调参后的上限。

## 环境与快速核验

实测环境为 Python 3.12.13、macOS ARM64、CPU。版本记录在 requirements.txt 与 study_complete/manifest.json。其他平台重新运行可能存在数值差异。每个训练进程使用两个 PyTorch 线程。

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

macOS 本次环境中，PyTorch 与 XGBoost 共存需以下设置。

```bash
export KMP_DUPLICATE_LIB_OK=TRUE
export OMP_NUM_THREADS=1
```

直接使用已保存预测重新核验并生成图表，无需训练模型。

```bash
python summarize_study.py study_complete verified_figures
```

绘图默认尝试 macOS 的宋体。其他平台可在 summarize_study.py 设置已安装的中文字体。指标核验不依赖字体。

## 全部重新训练

```bash
bash rerun_all.sh
```

默认新建 study_rerun 和 figures_rerun，保留交付的 study_complete。也可设置 PYTHON_BIN、STUDY_OUTPUT 和 FIGURE_OUTPUT。全套神经网络运行比指标核验耗时长，具体耗时取决于 CPU；本次每组实际耗时记录在 result.json，多个任务并行期间的墙钟耗时不宜用来做模型效率排名。

交付包省略虚拟环境、原始大型抓包和 model.joblib。已保存的预测足以核验报告数值。若要对新数据推理，需先在新目录重训，产生 model.joblib 后再运行 evaluate_extensions.py external。不要将省略模型文件的 study_complete 作为重训输出，因为入口会跳过已有 result.json 的配置。

## 原始来源与提取

- [UNB CIRA-CIC-DoHBrw-2020](https://www.unb.ca/cic/datasets/dohbrw-2020.html)
- [Kaggle 完整镜像](https://www.kaggle.com/datasets/peterfriedrich1/dns-test-traffic-dohbrw2020)。下载压缩包后可使用 `python prepare_cira_mirror.py 原始压缩包.zip cira_rebuilt`。成员清单和原始压缩包 SHA256 在 cira_layer2_audit.json。
- [堆叠论文作者代码与 HKD 预处理表](https://github.com/soreettihussein/Stacked-ensemble-meta-learning-IDS-for-DoH-network-traffic)。使用版本 39470c4f354ff252857c3b353a12561f60cfe0fd 中 HKD-DoH-IDS/hkddoh.csv。
- [HKD 原作者说明](https://github.com/doh-traffic-dataset/DoH-Tunnel-Traffic-HKD)
- [DoH-Gen-C-DDD](https://zenodo.org/records/5957677)。对 DoH-Gen-C-DDD.tar.gz 请求字节范围 0–268435455，保留首个 pcapng 成员的完整数据块。本地只提取目标地址 185.222.222.222 的流，并去掉末尾 120 秒内结束的记录。抓包时间、包数、原始前缀 SHA256 见 external/audit.json。
- [DoHlyzer](https://github.com/ahlashkari/DoHlyzer)，版本 86bd1dc970b919a04f12eeda679893beee32ec8d。prepare_external.py 保留了特征提取与兼容适配逻辑。重做提取时，reference-dir 需要 hkddoh.csv、dohgen_256m.tar.gz、dohlyzer 源码目录、github_tree.json 与 dohlyzer_tree.json。两个 tree 文件只需提供各自版本的 sha 字段。

数据的原始作者、用途和使用条件以来源页面为准。研究报告已列出相关论文与数据引用。整个实验使用公开离线数据。

## 文件完整性

package_manifest.json 保存交付包中各文件的 SHA256。study_complete/manifest.json 进一步绑定主训练代码与主数据。历史小样本试验和中断运行没有放入此包。
"""

archive = ROOT / ".build/doh_final/archived_runs"
archive.mkdir(parents=True, exist_ok=True)
old_readme = REPRO / "README.md"
if old_readme.exists() and not (archive / "README_before_final.md").exists():
    shutil.copy2(old_readme, archive / "README_before_final.md")
old_readme.write_text(readme, encoding="utf-8")

data = json.loads((FIGURES / "report_data.json").read_text())
import statistics
overview = ["DoH 课程研究结果速读", "", "研究问题", "模型在熟悉的数据上表现很好，换到训练未见的解析器或采集来源后，还能否可靠地区分正常 DoH 和隧道通信。", "", "做了什么", "整理 269,643 条公开 DoH 流，清洗后保留 268,824 条。比较两种树模型和三种论文架构的受控重实现，按四家解析器、三组日期隔离评估。另完成阈值、数据量、种子、工具留出、消融及外部来源测试。", "", "主结果  固定阈值 0.5", "方法 / 训练覆盖目标解析器 Macro-F1 / 留出目标解析器 Macro-F1"]
for model, label in [("RandomForest", "随机森林"), ("XGBoost", "XGBoost"), ("STCR", "STCR 重实现"), ("Stacked", "堆叠重实现"), ("MTL", "MTL 两任务")]:
    values = []
    for setting in ("seen", "unseen"):
        values.append(statistics.mean(r["macro_f1"] for r in data["records"] if r["experiment"] == "main" and r["model"] == model and r["setting"] == setting and r["rule"] == "fixed"))
    overview.append(f"{label} / {values[0]:.3f} / {values[1]:.3f}")
overview.extend(["", "应怎样解释", "本地固定训练预算下，XGBoost 的主数据平均分最高；这不等于真实部署中也最可靠。它对 HKD 外部隧道的平均检出率只有约 3%，STCR 约 72%。MTL 对该隧道集合检出率约 78%，同时对 DNS.SB 正常流平均误报约 17%。", "", "数据量够不够", "流量条数已支持本次课程比较，但独立采集批次仍少。HKD 的十万余条隧道记录仅有 5,258 种不同统计向量，DNS.SB 只有 201 条正常流。因此不能宣称解决了跨解析器部署问题。", "", "怎样回答为什么没超过论文", "任务划分、训练规模、部分模型配置与原论文有差异。本研究重视共同测试集下的比较与局限分析，分数不能直接与论文表格相减。神经网络尚未进行大规模调参或多种子复核。", "", "本轮完成范围", "120 组主实验和 156 组补充运行记录，共 276 组，其中部分训练规模端点与主实验相同。AdaDoHTool、TGM 完成文献和输入条件核查，完整序列训练列为后续工作。", "", "汇报安排", "A 熟悉背景、文献与结论边界；B 围绕研究问题、实验设计、四张图与发现组织汇报；C 解释划分、模型适配、数据审计并展示可复核记录。", "", "详细来源、限制和指标以 Word 报告及已核验表格为准。"])
overview_path = OUT / "研究结果速读.txt"
overview_path.write_text("\n".join(overview) + "\n", encoding="utf-8")

files = {}
for name in ("compare_detectors.py", "compare_capture_days.py", "check_training_size.py",
             "paper_models.py", "run_study.py", "evaluate_extensions.py", "summarize_study.py",
             "prepare_cira_mirror.py", "prepare_external.py", "README.md", "requirements.txt", "rerun_all.sh"):
    files[name] = REPRO / name
for directory in ("cira_full", "external"):
    for file in sorted((REPRO / directory).glob("*")):
        if file.is_file() and file.suffix in (".gz", ".json", ".csv"):
            files[str(file.relative_to(REPRO))] = file
for file in sorted(STUDY.rglob("*")):
    if file.is_file() and file.suffix in (".json", ".npz", ".csv"):
        files[str(file.relative_to(REPRO))] = file
for file in sorted(FIGURES.glob("*")):
    if file.is_file(): files["figures/" + file.name] = file
files["DoH隧道检测课程研究报告.docx"] = OUT / "DoH隧道检测课程研究报告.docx"
files["研究结果速读.txt"] = overview_path
hashes = {}
for name, path in files.items():
    with path.open("rb") as stream:
        hashes[name] = hashlib.file_digest(stream, "sha256").hexdigest()
manifest = {"date": "2026-12-01", "configurations": 276,
            "fitted_models_included": False, "files_sha256": hashes}
(OUT / "package_manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2))
destination = OUT / "DoH课程研究_数据代码与全部结果.zip"
with zipfile.ZipFile(destination, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=5) as bundle:
    for name, path in files.items(): bundle.write(path, "doh_course_study/" + name)
    bundle.write(OUT / "package_manifest.json", "doh_course_study/package_manifest.json")
with zipfile.ZipFile(destination) as bundle:
    assert bundle.testzip() is None
    for name, expected in hashes.items():
        assert hashlib.sha256(bundle.read("doh_course_study/" + name)).hexdigest() == expected
print(json.dumps({"archive": str(destination), "bytes": destination.stat().st_size,
                  "verified_files": len(files), "configurations": 276}, ensure_ascii=False))
