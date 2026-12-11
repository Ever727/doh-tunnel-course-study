# 文件阅读与归档说明

本仓库只整理本次对话的 DoH 课程课题。共享“课程”目录中的睡眠问卷、卫星网络、其他论文作业不属于本仓库。

## 阅读顺序

1. 先看 [最新研究报告](../reports/DoH课程研究报告_序列实验增补版.docx)，其中第 8 节是序列实验增补。
2. 准备汇报时，看 [汇报要点](../reports/新增实验汇报要点.txt)。开题 PPT 是期中版本，早于最终实验，不应直接作为期末结果展示。
3. 查看两组实验的汇总图表：`experiments/binary/figures/` 与 `experiments/sequence/tables/`、`figures/`。
4. 需要核对某一组配置时，打开对应 `result.json`、`scores.npz`。正式结果分别在 `study_complete/` 和 `results/`。
5. 需要运行代码时，使用 [REPRODUCING.md](REPRODUCING.md)。

## 各类材料的地位

| 目录或附件 | 地位与用途 |
| --- | --- |
| `reports/` 中最新报告 | 当前总报告，已将原二分类与新增工具识别分别写明 |
| `reports/proposal/` | 最初开题方案与展示材料，保留研究起点 |
| `reports/previous/` | 序列实验增补前的报告和结果速读；其中“尚未开展 TGM”等状态已经过时 |
| `experiments/binary/study_complete/` | 276 组正式配置，保留预测及 276 个已拟合模型文件 |
| `experiments/sequence/results/` | 56 组正式配置、56 份预测文件和 44 个神经网络模型 |
| `archive/early_experiments/` | 小样本、初步划分、中断或被替代的试验；不计入 332 组正式配置 |
| `authoring/` | 原报告/PPT 生成素材；保留原工作区路径和原工具依赖，属于写作过程存档 |
| `references/` | TGM 的开放全文和已保存的 Ada 材料获取证据；不是声称新增获得了 Ada 全文 |
| Release：`doh-course-study-20261201.zip` | 2026-12-01 原交付包的冻结副本；其中旧报告属于历史材料，仓库中的总报告为当前入口 |
| Release：`hkd_complete.zip` | 作者提供的完整 HKD 原始 ZIP；逐小时 PCAP 与整段 PCAP 有重复关系 |
| Release：`external-source-materials.zip` | 外部统计特征重建输入：DNS.SB 压缩档案的前 256 MiB、HKD 预处理原表、提取源码及版本快照 |

## 对“所有文件”的处理

对六个 DoH 工作目录逐文件建立了 [清单](../metadata/file_inventory.tsv)，记录原相对路径、字节数、SHA256、整理去向和处理理由。

- 有效报告、PPT、代码、数据、模型、图表、运行记录与内容素材归入仓库。
- 大型原始数据和既有完整压缩包作为 Release 附件保存，清单在 [release_assets.json](../metadata/release_assets.json)。
- 已包含在完整 ZIP 中的解压 PCAP、副本以及可从保留输入重新生成的抓包不重复上传。
- 缓存、字体测试、排版预览、无关检索命中和中断下载保留在原本机目录；它们不是正式研究数据。
- 原本机文件未被移动、重命名或删除。本仓库是整理后的独立副本。

文件清单记录的是原始文件的摘要。少量 README 在仓库副本中更新了路径和过时状态；原摘要仍用于追溯，仓库当前摘要见 `metadata/repository_manifest.json`。旧交付包清单只描述旧交付包，不是当前目录结构的核验清单。

## 复现边界

早期运行未必保留了当时每一次脚本修改的快照，不能保证用当前正式代码逐字节复现历史草稿结果。正式实验则由各自 manifest 绑定核心代码和输入。TGM 与 Ada 原型的范围以最新报告和序列实验说明为准。
