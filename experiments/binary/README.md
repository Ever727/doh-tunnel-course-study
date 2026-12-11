# DoH 隧道检测课程研究实验包

本目录对应原二分类研究，结果截至 2026 年 12 月 1 日。最新总报告见 [reports/](../../reports/DoH课程研究报告_序列实验增补版.docx)，序列增补见 [另一组实验](../sequence/README.txt)。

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
- TGM 的 HKD 三工具适配实验与自建 TLS-CNN/KNN 参考原型现已执行，单独保存在 experiments/sequence。AdaDoHTool 原论文严格复现仍未完成。它们与本目录的二分类任务分别评估。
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

本仓库保留 276 个 model.joblib；原始大型抓包在 Release 附件，虚拟环境不随仓库分发。旧离线包曾省略 model.joblib，与本仓库目录不同。不要把 study_complete 作为重训输出，因为入口会跳过已有 result.json 的配置。

## 原始来源与提取

- [UNB CIRA-CIC-DoHBrw-2020](https://www.unb.ca/cic/datasets/dohbrw-2020.html)
- [Kaggle 完整镜像](https://www.kaggle.com/datasets/peterfriedrich1/dns-test-traffic-dohbrw2020)。下载压缩包后可使用 `python prepare_cira_mirror.py 原始压缩包.zip cira_rebuilt`。成员清单和原始压缩包 SHA256 在 cira_layer2_audit.json。
- [堆叠论文作者代码与 HKD 预处理表](https://github.com/soreettihussein/Stacked-ensemble-meta-learning-IDS-for-DoH-network-traffic)。使用版本 39470c4f354ff252857c3b353a12561f60cfe0fd 中 HKD-DoH-IDS/hkddoh.csv。
- [HKD 原作者说明](https://github.com/doh-traffic-dataset/DoH-Tunnel-Traffic-HKD)
- [DoH-Gen-C-DDD](https://zenodo.org/records/5957677)。对 DoH-Gen-C-DDD.tar.gz 请求字节范围 0–268435455，保留首个 pcapng 成员的完整数据块。本地只提取目标地址 185.222.222.222 的流，并去掉末尾 120 秒内结束的记录。抓包时间、包数、原始前缀 SHA256 见 external/audit.json。
- [DoHlyzer](https://github.com/ahlashkari/DoHlyzer)，版本 86bd1dc970b919a04f12eeda679893beee32ec8d。prepare_external.py 保留了特征提取与兼容适配逻辑。重做提取时，reference-dir 需要 hkddoh.csv、dohgen_256m.tar.gz、dohlyzer 源码目录、github_tree.json 与 dohlyzer_tree.json。两个 tree 文件只需提供各自版本的 sha 字段。

数据的原始作者、用途和使用条件以来源页面为准。研究报告已列出相关论文与数据引用。整个实验使用公开离线数据。

## 文件完整性

仓库根目录 metadata/repository_manifest.json 保存当前文件摘要。study_complete/manifest.json 绑定原训练代码与主数据。历史小样本试验和中断运行移入 archive/，不计入 276 组正式配置。
