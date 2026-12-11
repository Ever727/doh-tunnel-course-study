DoH 课程研究：序列实验增补
2026-12-01

先阅读的结论
TGM 已完成依据全文的核心结构重实现，以及 HKD 三工具上的适配实验；没有复现原论文的 CIRA+HKD 六分类原表。AdaDoHTool 全文和作者代码未取得，原论文专用损失与更新细节无法核对，严格复现仍未完成。代码中的 AdaPublic 是自建 TLS-CNN/KNN 参考原型，不能把它的分数标成原 AdaDoHTool 的结果。

本次增加 56 组训练配置：7 种方法 × 2 种连接划分 × 3 个训练种子 = 42 组；TGM 4 项模块消融 × 3 种子 = 12 组；长度 8/32、固定种子 73 = 2 组。长度 16 的参照已计入主比较。6 个原型骨干各评估冻结、0% 标签在线、约 10% 标签支持加在线三种记忆条件，共 18 个机制结果；这不是额外 18 次骨干训练。

实验问题
给定一条来自受控 DoH 隧道采集的 TCP 连接，区分 dnstt、tcp-over-dns、tuns。这里没有正常类别，不测正常/隧道二分类的误报率。原有二分类实验与本实验的 F1 不能排成同一排行榜。

数据与单位
来源：https://eprints.lib.hokudai.ac.jp/repo/huscap/all/88092/DoH-Tunnel-Traffic-HKD.zip
作者说明：https://github.com/doh-traffic-dataset/DoH-Tunnel-Traffic-HKD
下载的完整 ZIP 为 509,239,055 字节，仅用三个整段 PCAP，不重复加入逐小时拆分副本。
观察到 1,370 条起始连接，保留 1,333 条：dnstt 1,120，tcp-over-dns 135，tuns 78。
这些是三个相关抓包中的连接，不是 1,333 次独立采集，也不是新增解析器。三个文件的服务器地址均为 192.168.11.16。类别继承作者采集条件，不证明每条连接都成功传输了隧道应用内容。
连接要求：观察到初始 SYN 及 FIN/RST，TCP 字节流重组无缺口或冲突，双向有 TLS 外层类型 23 记录。排除 30 条时间不单调连接和 7 条未关闭连接。
序列输入包含 TCP/TLS 握手包和重传包，未解密。TLS 1.3 加密握手也可能使用类型 23。包前缀可能反映协议握手及采集环境，不能直接解释为工具业务载荷的语义特征。

固定划分
按时间：训练 796、验证 259、测试 264；14 条因边界缓冲或跨界排除。每工具分别按开始时间排序，在约 60%/80% 边界两侧留出 60 秒，跨界连接不拆分。
随机连接：训练 799、验证 267、测试 267；分层划分种子 20261201。
两种协议的划分固定。42、73、101 是训练种子，不能把重复测试计作新增样本。
按时间测试三类数量为 223/26/15，tuns 错一条会改变该类召回率约 6.67 个百分点。
各方法在相同划分上比较，输入信息不同：RF/XGB/MLP 用 8 项完整连接统计量，CNN/GRU 用包序列，TGM 同时使用两者，参考原型用客户端方向 TLS 记录长度。
主序列长度 16 来自 TGM 论文设定；统计量仍来自完整连接，不能宣称仅等 16 包便可完成全部判断。

结果概要（三种子均值 ± 样本标准差，Macro-F1）
方法                         按时间                 随机连接
随机森林                     1.000 ± 0.000          0.989 ± 0.000
XGBoost                      1.000 ± 0.000          0.989 ± 0.000
统计量 MLP                   0.749 ± 0.219          0.746 ± 0.213
包序列 CNN                   0.401 ± 0.166          0.398 ± 0.163
包序列 GRU                   0.592 ± 0.000          0.591 ± 0.004
TGM 重实现                   0.864 ± 0.236          0.876 ± 0.196
自建 TLS-CNN 线性头          1.000 ± 0.000          0.989 ± 0.000

TGM 按时间三个种子为 0.592/1.000/1.000，不能只汇报最好一次。
自建原型的三种记忆条件使用同一评分连接集合，三种子结果均相同：按时间 1.000、随机连接约 0.988。支持池约占原测试集 10%，三条件均不对支持池计分；只有 10% 条件提前获得支持标签。按时间评分 238 条、随机评分 241 条。测试流按各工具各自经过小时交错构造，不是真实共同时间轴，无法据此评价跨解析器适应能力。

文件导航
code/extract_sequences.py：从三个 PCAP 提取连接、包序列、TLS 记录和完整连接统计量。
code/sequence_models.py：模型、训练选择规则与原型记忆库，CONFIG 记录本地参数。
code/run_sequences.py：统一划分、训练、预测与保存。
code/verify_and_summarize.py：重算指标、验证划分、重载 44 个神经网络模型核对预测、重放记忆更新，并生成图表。
code/reproduce.py：在新目录中重跑 56 组或只核查交付结果，不覆盖原结果。
code/prepare_raw.py：核验作者 ZIP 并仅解出三份整段 PCAP。
data/sequences.npz 与 sessions.csv：已提取的 1,333 条连接，普通训练重跑不需要下载原始 PCAP。
data/raw_provenance.json：原始 ZIP 与 PCAP 的地址、字节数、SHA256。
data/extraction_audit.json：连接保留条件、各类计数及统计量名称。
data/access_and_fidelity_audit.json：全文、代码、CIRA 原始抓包的实际获取状态。
results/：56 份 result.json、56 份 scores.npz、44 个 weights.pt，及代码/数据指纹。
tables/：共同对照、消融/长度逐次结果、原型机制结果、核验记录和完整汇总。
figures/sequence_comparison.png、tgm_ablation.png：本次两张新图；其余四张来自原二分类报告。

重跑环境与步骤
本次为 ARM64 CPU，Python 3.12.13。requirements.txt 保存实际安装版本。不同平台或库版本可能造成数值和早停差异，需一并记录。
以下命令在仓库 experiments/sequence 目录执行；Python 指向已经安装依赖的解释器。

1. 安装依赖（建议单独环境）
   python3 -m venv .venv
   .venv/bin/python -m pip install -r requirements.txt

2. 只核对已交付的预测、模型和汇总，不重新训练
   .venv/bin/python code/reproduce.py --verify-only --output verification_run

3. 重新训练全部 56 组，并生成独立结果/表格/图
   .venv/bin/python code/reproduce.py --output reproduced
   输出到 reproduced/results、reproduced/tables、reproduced/figures。再次运行相同命令可跳过已有配置；修改核心代码后应使用全新结果目录。

原始数据可选流程
训练可直接使用随包的 data/，以下只在核查从抓包到连接的提取过程时需要。
先从上方作者网址下载完整 DoH-Tunnel-Traffic-HKD.zip，再运行：
   .venv/bin/python code/prepare_raw.py /实际路径/DoH-Tunnel-Traffic-HKD.zip raw_pcaps
   .venv/bin/python code/extract_sequences.py raw_pcaps extracted_check
原始 ZIP 在本仓库 Release 的 hkd_complete.zip 附件；文件来源、大小和摘要仍见 data/raw_provenance.json。
NPZ 是 ZIP 容器，重新生成后的文件摘要可能因时间戳变化而不同；核对数组内容与 session_id，不应仅据容器字节判定提取变化。不要直接用 extracted_check 覆盖已核验的 data/。

NPZ 字段
spatial：每连接前 32 包的 [IPv4 总长度，方向]；temporal：相对时间；lengths：有效前缀长度；stats：8 项完整连接统计量；tls：两个方向各前 32 条外层记录长度加 1，0 为补齐；y：0=dnstt，1=tcp-over-dns，2=tuns；session_id：连接标识。实际训练的标准化只拟合训练集。

文献与复现边界
TGM：https://doi.org/10.3934/era.2026009
全文：https://www.aimspress.com/aimspress-data/era/2026/1/PDF/era-34-01-009.pdf
论文算法段写两层 Transformer，参数表及实验段写四层；本实现采用四层。分支对齐、前馈宽度、标准化、验证 Macro-F1 早停等本地选择见代码与报告。
AdaDoHTool：https://doi.org/10.1016/j.comnet.2026.112645
当前只取得出版社预览。可训练词嵌入、批内软近邻替代损失、KNN 参数与 FIFO 更新均为本地原型选择，未经原论文核实。严格复现仍需全文/作者代码及同标签空间下跨解析器的原始序列。

这批结果适合支持课程中的受控比较、训练稳定性与复现边界讨论；不支持真实网络部署效果、未知解析器适应收益或对原论文效果的否定结论。
