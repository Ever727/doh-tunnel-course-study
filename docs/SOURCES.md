# 来源、引用与材料状态

## 数据

| 数据或工具 | 来源与版本信息 | 本研究实际使用 |
| --- | --- | --- |
| CIRA-CIC-DoHBrw-2020 | [UNB 说明](https://www.unb.ca/cic/datasets/dohbrw-2020.html)、[Kaggle CSV 镜像](https://www.kaggle.com/datasets/peterfriedrich1/dns-test-traffic-dohbrw2020) | 五个 CSV 来源中的 DoH 统计记录；原始 ZIP 摘要与成员信息在二分类数据审计中 |
| HKD 原始抓包 | [作者说明](https://github.com/doh-traffic-dataset/DoH-Tunnel-Traffic-HKD)、[北海道大学数据页](https://eprints.lib.hokudai.ac.jp/repo/huscap/all/88092/) | 三份整段 PCAP，提取 1,333 条连接；完整原始 ZIP 保存在 Release |
| HKD 预处理表 | [堆叠论文作者仓库](https://github.com/soreettihussein/Stacked-ensemble-meta-learning-IDS-for-DoH-network-traffic)，版本 `39470c4f354ff252857c3b353a12561f60cfe0fd` | 105,160 条隧道记录去重为 5,258 种统计向量，用于外部二分类检出测试 |
| DoH-Gen-C-DDD | [Zenodo 5957677](https://zenodo.org/records/5957677) | 压缩档案前 256 MiB 中首个 DNS.SB 抓包的完整数据块；最终 201 条正常流 |
| DoHlyzer | [作者代码](https://github.com/ahlashkari/DoHlyzer)，版本 `86bd1dc970b919a04f12eeda679893beee32ec8d` | 外部特征提取，源码快照与本地兼容处理记录随附件提供 |

## 论文方法

- STCR-DoH：[论文](https://doi.org/10.1186/s13638-026-02577-x)。本地为固定学习预算下的核心架构重实现。
- GRU/LSTM 堆叠：[论文](https://doi.org/10.1371/journal.pone.0345880)。本地改用 PyTorch 并采用按日期分组的内部折。
- MTL-DoHTA：[论文](https://doi.org/10.3390/s25040993)。本地仅保留隧道检测与工具识别两个任务，具体参数差异见报告。
- TGM：[论文](https://doi.org/10.3934/era.2026009)、[开放全文](https://www.aimspress.com/aimspress-data/era/2026/1/PDF/era-34-01-009.pdf)。作者为 Youwen Li、Qin Liu、Lejun Shen、Tao Wang、Jiangtao Zhai、Guangjie Liu。全文注明 © 2026 the Author(s)，AIMS Press，[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)。`references/tgm.pdf` 保留原 PDF，`tgm.txt` 为文本提取；本地 TGM 仅做 HKD 三工具适配。
- AdaDoHTool：[出版社论文页](https://doi.org/10.1016/j.comnet.2026.112645)。截至本次保存的检索记录，未取得全文和作者代码。原型的嵌入、替代损失、近邻与更新参数均有本地选择，不能当作原文严格复现。

完整参考文献在最新报告中。`references/ada_*.json` 与 XML 保存本次查找所获得的元数据或访问结果，并不证明论文全文或代码永远不可获得。

第三方论文、数据和代码保留其原作者及原有使用条件；本仓库没有给第三方内容重新指定统一许可证。数据来源链接、版本和 SHA256 用于归因与复核。
