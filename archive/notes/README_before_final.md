# DoH 隧道检测方法调研与预实验

课程任务为已知 DoH 流量中的正常与隧道二分类，关注训练阶段未见过的解析器。已整理完整 CIRA-CIC Layer 2 镜像，并在按采集日隔离的设置下完成随机森林和 XGBoost 基线。近期论文模型尚未在完整数据的分组设置下训练。前期五组预实验分数保留在下文。

## 完整数据与正式对照

[Kaggle 公开镜像](https://www.kaggle.com/datasets/peterfriedrich1/dns-test-traffic-dohbrw2020) 包含按浏览器和隧道工具拆分的五个 CSV。从五个文件中筛选 DoH 标记为真的流量，根据文件来源生成二分类标签并保留来源字段 `CaptureOrigin`。整理结果见 `cira_full/cira_layer2.csv.gz`，文件来源和哈希见 `cira_full/cira_layer2_audit.json`。[UNB 原始数据说明](https://www.unb.ca/cic/datasets/dohbrw-2020.html)

| 解析器 | 正常流 | 隧道流 | 正常采集日 | 隧道采集日 |
| --- | ---: | ---: | ---: | ---: |
| AdGuard | 2,920 | 22,224 | 3 | 9 |
| Cloudflare | 1,880 | 29,346 | 7 | 9 |
| Google DNS | 12,012 | 41,574 | 11 | 9 |
| Quad9 | 2,995 | 156,692 | 4 | 9 |
| 合计 | 19,807 | 249,836 | | |

269,643 条记录均能唯一匹配到一家解析器。沿用预实验的保守特征去重策略会排除 341 条标签或解析器有冲突的记录，并合并 478 条相同特征记录，得到 268,824 条。正常与隧道两类的采集日完全分开。Quad9 的 156,692 条隧道流中有 138,566 条来自 dns2tcp，因此还应报告每个解析器、每个工具的检测表现。IP、时间戳、端口和采集来源字段仅用于核查、分组和分层统计。

正式实验沿用同一测试集对比训练包含与未包含目标解析器的设置，匹配训练样本量与类别数量。按采集日划分开发、验证和测试，选择同时有两类的测试集合，每类分别由完整的采集日组成。对照训练也使用相同的日期隔离条件。固定划分后在训练子集内部完成重采样、特征筛选和模型选择。报告留出各解析器的隧道召回率、正常误报率、宏 F1、AUPRC，以及这些指标的分母和采集日数。记录各折测试类别比例，用于解释 AUPRC。可再做留一工具对照，固定测试中该工具的隧道记录和同解析器的正常记录，训练只使用其他工具的隧道流。

```bash
python prepare_cira_mirror.py /path/to/downloaded/cira-mirror.zip cira_full
```

[北海道大学发布的合并档案](https://eprints.lib.hokudai.ac.jp/repo/huscap/all/88092/) 的 Layer 2 据作者统计有 374,803 条，其中 19,807 条正常、354,996 条隧道。其 105,160 条新增隧道记录由三个 HKD 工具的数据增强而来。沿用同一批 CIRA 正常记录，跨来源检验宜单独报告 HKD 隧道召回，并在独立留出的正常样本上报告误报。[合并数据说明](https://github.com/doh-traffic-dataset/CIRA-CIC-DoHBrw-2020-and-DoH-Tunnel-Traffic-HKD) · [HKD 增强说明](https://github.com/doh-traffic-dataset/DoH-Tunnel-Traffic-HKD)

### 按采集日隔离的基线

每家解析器采用三组互不重复的测试日期。每组包括一个至少有 300 条正常流的采集日和一个至少有 200 条隧道流的采集日。从样本数达标的日期中按时间等间隔选取，模型分数未参与日期选择。每组训练排除所有解析器在这两个日期的记录。两种训练设置均使用 2,500 条正常流和 2,500 条隧道流。训练覆盖目标解析器时，每类用该解析器的 625 条记录替换其他解析器的同类记录。两种设置共用同一测试集，分类阈值固定为 0.5。

| 模型 | 训练覆盖目标 Macro-F1 | 留出目标 Macro-F1 | 留出目标隧道召回率 | 留出目标正常误报率 |
| --- | ---: | ---: | ---: | ---: |
| 随机森林 | 0.962 | 0.699 | 74.03% | 7.41% |
| XGBoost | 0.983 | 0.766 | 74.83% | 0.98% |

表中对四家解析器及各三组日期等权平均。XGBoost 留出 Cloudflare 时，在 12,842 条隧道测试流中检出 2 条。训练覆盖 Cloudflare 时，在同一批流中检出 12,781 条。该差异在三组日期均出现。后续比较保留固定阈值结果，并加入只用训练侧独立验证数据选择阈值的对照，报告召回率和误报率，区分打分与分类阈值的影响。

```bash
python compare_capture_days.py cira_full/cira_layer2.csv.gz cira_capture_day_baselines
```

### 外部数据优先级

- [DoH-Gen](https://pmc.ncbi.nlm.nih.gov/articles/PMC9168479/) 的公开浏览抓包覆盖 Cloudflare、Google、Quad9 等已有服务商，也覆盖 OpenDNS、Comcast、Switch 等额外服务商。有同口径特征后，可用已有服务商检查换采集来源时的正常误报，用额外服务商检查新解析器上的正常误报。发布的浏览抓包未提供可配对的隧道样本。
- [DoH-Mobile-Traffic](https://zenodo.org/records/14839650) 提供移动端正常流量与 DoH 流量，覆盖 360 DNS、阿里 DNS 与腾讯 DNSPod，适合作为移动端扩展。公开说明没有同一解析器的成对隧道标签，档案约 38 GB。
- [BCCC-CIRA-CIC-DoHBrw-2020](https://www.yorku.ca/research/bccc/ucs-technical/cybersecurity-datasets-cds/dns-over-https-bccc-cira-cic-dohbrw-2020/) 基于 CIRA 的数据用 SMOTE 生成额外训练样本。独立跨来源或跨解析器测试还需要新增采集来源。
- 正式二分类扩展优先找同一个额外解析器下两类都带标签、能定位采集批次的公开数据。保留独立外部数据做测试，按其实际标签分别报告指标。

## 新增论文与复现优先级

| 论文 | 可复现的方法 | 所需数据和评测范围 |
| --- | --- | --- |
| [STCR-DoH，Chen 等，2026](https://link.springer.com/article/10.1186/s13638-026-02577-x) | 互信息筛出 19 项流量特征，语义调制、TCN 和 ReLU 注意力，使用 Focal Loss | 与本项目同属正常和隧道二分类，现有统计表可开始按文重实现。特征筛选须在训练折内完成。可以额外比较关闭语义调制或注意力后的变化 |
| [堆叠集成，Abrahim 等，PLOS ONE，2026](https://journals.plos.org/plosone/article?id=10.1371/journal.pone.0345880) | 完整模型有 2 个 LSTM、2 个 GRU，用四个基模型的折外预测训练 XGBoost 元模型 | 同一二分类任务，现有统计表可用。核对了[作者 GRU1 Notebook](https://github.com/soreettihussein/Stacked-ensemble-meta-learning-IDS-for-DoH-network-traffic/blob/main/CIC-DoH-IDS/GRU1.ipynb)，一条流对应一个时间步。对比完整堆叠与预实验中的 RFE + XGBoost，可测量堆叠的贡献 |
| [MTL-DoHTA，Jung 和 Kwak，2025](https://www.mdpi.com/1424-8220/25/4/993) | 注意力 2D-CNN 共享表示，GradNorm 平衡 DoH 识别、隧道二分类和工具分类三项任务 | 完整镜像包含非 DoH 和工具来源。扩展实验可先用二分类与工具识别测试联合训练的影响，工具分支只在隧道样本上计算损失。复现三项任务时保留原镜像的非 DoH 流 |
| [Contrastive Sequence Learning，2026](https://www.mdpi.com/2073-431x/15/9/617) | 对比预训练后用 Transformer、双向 GRU 和注意力编码每条记录的统计描述符 | 可借用架构做隧道检测。原文分别评估 DoH 与非 DoH、工具分类等任务，改用正常与隧道标签后的分数应作为任务迁移实验 |
| [AdaDoHTool，Yi 等，Computer Networks，2026](https://www.sciencedirect.com/science/article/abs/pii/S1389128626006572) | 单向 TLS 应用数据记录长度序列编码、TextCNN、测试时更新特征与标签记忆库 | 与留出解析器设定最接近。完整复现需从原始抓包提取 TLS 记录序列，并按论文的测试时适应条件单独报告 |
| [TGM，Li 等，2026](https://doi.org/10.3934/era.2026009) | Transformer 编码包长与方向，GRU 编码相对时间，MLP 融合统计量 | 需要包级序列，原论文任务为工具多分类。适合作为后续序列方法对照 |

正式主表可先做随机森林、XGBoost、STCR-DoH 和完整堆叠集成四种方法。多任务学习是一项独立扩展，优先验证现有标签和划分以后再加入主表。普通电脑可先固定按解析器与类别分层的训练子集，调通实现后用更大的训练集复核，测试集保持固定。

## 前期论文调研（六篇）

| 近期论文 | 方法与输入 | 与本项目的关系 |
| --- | --- | --- |
| [HERALD，JNCA，2025 年 12 月](https://doi.org/10.1016/j.jnca.2025.104342) | 用孤立森林、单类 SVM、LOF 产生异常评分，再用随机森林分类 | 已按核心架构重实现，统一采用训练折外评分、平均精确率筛选检测器和本项目的测试划分，[作者全文第 5 节](https://uclab.re.kr/publications_openaccesspdf/umar_jnca2025_open.pdf) |
| [Abrahim 等，PLOS ONE，2026 年 4 月](https://journals.plos.org/plosone/article?id=10.1371/journal.pone.0345880) | XGBoost 递归特征消除保留 13 个 CIC 特征，完整模型用 2 个 LSTM 和 2 个 GRU 进行堆叠 | 已实现 RFE 与 XGBoost 子实验。完整堆叠可从[作者代码](https://github.com/soreettihussein/Stacked-ensemble-meta-learning-IDS-for-DoH-network-traffic)单独验证 |
| [MFS-DoH，JCVHT，2026 年 5 月](https://link.springer.com/article/10.1007/s11416-026-00626-z) | LightGBM 排序、ANOVA/Lasso 与互信息筛选，将 29 个统计特征压到 5 个，再用投票集成 | 第二层与本项目二分类最接近。公开页面有摘要和算法图，完整实现参数待从全文核验 |
| [CO-DEFEND，Computer Networks，2026 年 2 月](https://doi.org/10.1016/j.comnet.2025.111961) | 把 CIRA-CIC 样本按四家解析器划为不同客户端，做持续去中心化联邦学习 | 可用于参照解析器的分组和数据分布。完整联邦框架考察不同的训练条件 |
| [AdaDoHTool，Computer Networks，2026 年 10 月](https://doi.org/10.1016/j.comnet.2026.112645) | 输入 TLS 应用数据记录长度序列，在未知解析器上识别正常类和不同隧道工具类 | 紧贴跨解析器问题。当前整流统计 CSV 缺少所需序列和工具子类标签 |
| [Sammour 等，Frontiers in Computer Science，2026 年 1 月](https://doi.org/10.3389/fcomp.2025.1728980) | 强化学习指导的灰狼优化筛选特征，再使用随机森林识别正常与不同隧道工具 | [作者 Notebook](https://github.com/MahmoudSamour/Enhanced_detection_of_DNS_tunnelling-) 的输入含浏览器与工具来源，可作为工具标签齐备后的扩展 |

## 已运行方法

逻辑回归、随机森林和 XGBoost 是统一设定中的三个基线。其中随机森林对应 [2020 年原始论文表 IV](https://conferences.computer.org/dasc/pdfs/DASC-PICom-CBDCom-CyberSciTech2020-2UWbBjTopBmrRfcxvYY1Gc/660900a063/660900a063.pdf) 的模型家族。RFE-13 + XGBoost 用来比较删减统计特征的影响。HERALD 重实现保留三种异常检测器、0.9 相对筛选阈值与随机森林元模型，采用 3 折训练评分、按平均精确率筛选、统一样本分配。原论文的训练重采样、参数和结果对应其独立评测设置。

## 数据与验证

`pilot_580_flows.csv` 是从[公开镜像的样本文件](https://github.com/df-DNS-Tunneling-Detection/DNS_Tunneling_Detection/blob/main/data/sample/doh_sample.csv)中实际完整接收到的 580 条记录。镜像说明列出的完整文件有 10,000 条，本地本轮下载未完成。原始数据、采集方式和引用要求见 [UNB CIRA-CIC-DoHBrw-2020](https://www.unb.ca/cic/datasets/dohbrw-2020.html)。数据使用请引用 [DoHMeter / DoHLyzer](https://github.com/ahlashkari/DoHlyzer) 与 [MontazeriShatoori 等，IEEE 2020](https://doi.org/10.1109/DASC-PICom-CBDCom-CyberSciTech49142.2020.00026)。

解析器由两端 IP 与数据集官方地址表匹配。模型输入为 29 项统计量。全局合并两条重复统计记录后得到 578 条流量。每个解析器按类别固定留出约 20% 的测试记录。混合测试将四组测试记录汇总。跨解析器实验固定每组测试记录，从训练集中等量替换部分记录，使两种训练设置的样本量和类别数量完全相同。填补、标准化、特征筛选和元模型训练均在训练数据内完成。

| 配置 | 混合测试 F1 | 训练覆盖目标平均 F1 | 留出目标平均 F1 |
| --- | ---: | ---: | ---: |
| 逻辑回归 | 0.873 | 0.782 | 0.568 |
| 随机森林 | 0.992 | 0.949 | 0.598 |
| XGBoost | 0.983 | 0.974 | 0.680 |
| RFE-13 + XGBoost | 0.983 | 0.959 | 0.661 |
| HERALD 重实现 | 0.518 | 0.660 | 0.493 |

混合测试共有 55 条正常记录和 59 条隧道记录。跨解析器值按四家解析器等权平均，每家解析器重复三个训练随机种子，测试样本固定。Cloudflare 和 Quad9 各有 6 条正常测试记录，一次误报会改变约 16.7 个百分点。预实验用于确认流程和提出待验证的问题，样本量限制了模型排名和误报率的解释。随机森林与 XGBoost 的分值变化也可能受浏览器、工具和采集条件的影响。

## 重跑

在本目录用 Python 3.12 创建虚拟环境。依赖为 `numpy`、`pandas`、`scikit-learn` 和 `xgboost`。本轮准确版本、输入 SHA256 和样本量见 `pilot/audit.json`。

```bash
python -m pip install numpy pandas scikit-learn xgboost
python compare_detectors.py pilot_580_flows.csv --output-dir rerun
```

可将完整 Layer 2 CSV 传给同一脚本，检查原有按行划分的设定对数据规模的敏感性。下列命令将每组测试样本的门槛设为每类 200 条。按采集日隔离的正式对照需要另建分组划分。

```bash
python compare_detectors.py cira_full/cira_layer2.csv.gz --min-test-per-class 200 --output-dir full_row_split
```

`runs.csv` 包含每次训练的样本数、混淆矩阵、指标与耗时。`summary.csv` 对固定测试集合上的三个训练种子取平均。`audit.json` 保存来源文件指纹、类别计数、字段和版本。论文中的混合测试分数和跨解析器分数应分别报告，正式报告以重新核验的数据为准。

## 训练样本量与采集日期核查

固定四家解析器的 114 条测试流量，按 20、40、80 条每类逐步增加其他解析器的训练样本。每个目标和随机种子下的较小训练集合包含于较大集合。随机森林平均 F1 依次为 0.526、0.458、0.584，XGBoost 为 0.397、0.475、0.607。取四家解析器及三个训练种子的等权平均。这组预实验显示模型对训练规模敏感，曲线还未给出稳定的样本量上限。

按 CSV 时间戳核查，正常流量覆盖 13 个日期，隧道流量覆盖 15 个日期，两类日期完全分离。混合测试的 24 个测试日期均在开发池出现。正式实验优先按采集文件、运行批次或会话分组。仅有时间戳时，可补充按日期分组的敏感性分析，并在每侧保留两类流量。只有同一来源的样本时，应把结论限定为该数据集的跨解析器表现。

按单家解析器估计低误报率时，分母是该解析器的正常测试流量。在独立样本的二项模型下，零误报的单侧 95% 上界是 `1 - 0.05^(1/n)`。6 条正常测试记录对应 39.3% 的上界。若希望零误报时上界低于 1%，每家至少需要 299 条独立正常测试流量。流量同属采集批次时，这个计算只用于参考。 [NIST 二项比例置信限](https://www.itl.nist.gov/div898/software/dataplot/refman2/auxillar/exacbici.htm)

```bash
python check_training_size.py pilot_580_flows.csv --output-dir pilot_sensitivity
```
