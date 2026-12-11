"""Report section built entirely from verified sequence results."""
import statistics


def add_sequence_section(context):
    heading,paragraph,table,figure=(context[x] for x in ('heading','paragraph','table','figure'))
    data=context['SEQ'];records=data['all_records']
    names={'RF':'随机森林','XGB':'XGBoost','MLP':'统计量 MLP','CNN':'包序列 CNN','GRU':'包序列 GRU',
           'TGM':'TGM 重实现','AdaPublic':'自建 TLS-CNN 线性头'}
    summary={(r['protocol'],r['model']):r for r in data['method_summary']}
    heading('8 基于原始连接的序列实验')
    paragraph('本节补充序列方法的实际训练与测试。TGM 按全文重建核心三分支结构，使用 HKD 中三种工具进行适配比较。AdaDoHTool 的完整方法和作者代码在本次检索中未取得；我们只实现公开说明支持的结构原型，替代损失和参数均由本地指定。该原型不能算作 AdaDoHTool 完整复现，也不能用其分数代表原论文方法。')
    heading('原始抓包与连接单位',2)
    paragraph('从北海道大学作者数据页取得 509,239,055 字节的原始 ZIP，使用其中 dnstt、tcp-over-dns 和 tuns 三份整段抓包。[10,11,17] ZIP 同时提供逐小时拆分副本；本实验未把这些副本当作新增样本。原始文件 CRC 和 SHA256 均已核对。三个抓包的服务器地址均为同一个实验内网地址，因此本节没有构成新的四解析器数据集。')
    paragraph('按双向五元组重组 TCP 连接；同一端口组合出现新的初始序列号时建立新连接。只保留观察到客户端 SYN、后续 FIN 或 RST、双向 TLS 外层应用记录且载荷重组无缺口或冲突的连接。TLS 记录由重组后的字节流解析，避免把跨 TCP 分段的记录错误拆开。保留条件不等同于证明每条连接的应用请求均成功执行；类别标签继承数据作者的工具采集条件。')
    table(['工具','观察到起始连接','保留连接','排除说明'],[
        ['dnstt',1152,1120,'30 条包时间不单调，2 条未观察到关闭'],
        ['tcp-over-dns',138,135,'3 条未观察到关闭'],
        ['tuns',80,78,'2 条未观察到关闭'],
        ['合计',1370,1333,'37 条被排除；保留输入未发现重复或冲突'],
    ],[1.3,1.2,1.0,3.2])
    paragraph('1,333 条连接与前文 5,258 种统计向量是不同的计数单位。连接可被特征提取工具分成多个流窗口；预处理表又可能增广相同统计向量。因此不能把预处理行数当作独立 TCP 连接数。保留连接仍来自三份相关抓包，也不能据此声称有 1,333 次独立实验。')
    paragraph('TGM 使用前 16 包的 IPv4 总长度、方向与相对连接起点的时间，不足长度补零，同时保留有效长度掩码。八项统计量为下行间隔均值、上行间隔标准差、上下行包长均值和标准差、上下行连续同向突发字节数标准差。统计量使用完整连接，因此本节不作“仅观察 16 包即可完成检测”的时延结论。包长除以 1,500，时间先取 log1p 再按训练集标准化；统计量也仅按训练集标准化。IP、端口、绝对时间及文件名均不进入分类输入。')
    heading('划分方式与共同对照',2)
    paragraph('按时间划分在每种工具内排序连接，以约 60% 和 80% 位置为边界；训练连接必须在第一边界前 60 秒结束，验证连接须在两个边界之间且两侧留出 60 秒，测试连接在第二边界后 60 秒开始。跨边界连接整体排除，不拆到不同集合。文件名中的“48h”不表示连续 48 小时墙钟时间，实际抓包存在间隔，因此采用连接排序边界。另做固定的分层随机连接划分，作为同来源对照。')
    rows=[]
    for protocol,label in [('chronological','按时间'),('random_session','随机连接')]:
        for split,slabel in [('train','训练'),('validation','验证'),('test','测试')]:
            counts=data['splits'][protocol][split]
            rows.append([label+slabel,*counts,sum(counts)])
    table(['划分','dnstt','tcp-over-dns','tuns','合计'],rows,[1.4,1.2,1.6,1.1,1.4])
    paragraph('每种划分使用相同的训练、验证和测试连接比较各方法，固定划分不随训练种子改变。随机森林、XGBoost 与 MLP 使用八项统计量；CNN 和 GRU 使用包长、方向、相对时间三维序列；TGM 同时使用序列和统计量。三种子为 42、73、101。表中误差范围描述训练随机性，不能当作跨独立采集环境的置信区间。')
    heading('TGM 结构与复现差异',2)
    paragraph('按原文表 3 设置四层 Transformer、64 维嵌入、四个注意力头、两层 128 单元 GRU、64 单元统计量 MLP、0.5 dropout、256 批量、Adam 学习率 0.001、最多 100 轮及连续 10 轮无改进早停，采用 0.1 标签平滑。[13] 原文算法和部分结构说明写两层 Transformer，而表 3 及实验段写四层；本实现以实验参数表为准。')
    paragraph('原文没有充分明确各分支维度对齐、前馈层宽度、全部归一化细节和具体验证指标。本地使用 256 维 Transformer 前馈层，将 GRU 输出投影至 64 维，再以加性注意力融合三个分支，并按验证集 Macro-F1 选择最早最优轮次。这些属于公开记录的实现选择。原文使用 CIRA 与 HKD 六工具，本节仅有 HKD 三工具，未复现六分类原表、原数据划分或超参数搜索，分数不能与原文 98.02% 直接比较。')
    heading('共同测试集上的结果',2)
    rows=[]
    for method,name in names.items():
        a=summary['chronological',method];b=summary['random_session',method]
        rows.append([name,f"{a['mean_f1']:.3f} ± {a['sd_f1']:.3f}",f"{b['mean_f1']:.3f} ± {b['sd_f1']:.3f}",f"{a['mean_accuracy']:.2%}"])
    table(['方法','按时间 Macro-F1','随机连接 Macro-F1','按时间准确率'],rows,[1.8,1.75,1.75,1.4])
    paragraph('表中为三个种子的均值 ± 样本标准差。自建 TLS-CNN 行使用训练后的线性分类头；它是结构参考基线，不是原 AdaDoHTool。其近邻记忆库结果见本节后续独立对照。所有方法都在同一划分内使用相同测试连接，但使用的信息类型不同，因此该表比较完整输入与方法组合。')
    figure('sequence_comparison.png','图 5 HKD 三工具对照  误差线为三个训练种子的标准差')
    a=summary['chronological','TGM']
    paragraph(f"TGM 在按时间划分上的平均 Macro-F1 为 {a['mean_f1']:.3f}，种子 42、73、101 分别为 0.592、1.000、1.000。种子 42 将 15 条 tuns 测试连接全部归为 tcp-over-dns，说明仅展示一次满分会掩盖训练不稳定性。相同划分下树模型均达到 1.000。当前数据的工具时序与统计模式较易区分，不能据此推出树模型在未知解析器上优于所有序列方法。")
    paragraph('按时间测试仅含 15 条 tuns 连接；该类别错一条即改变召回率约 6.67 个百分点。随机连接测试中，多种方法都错误识别同一条短 tuns 连接。较高的准确率还受 dnstt 数量占优影响，应同时阅读 Macro-F1、逐类召回和混淆矩阵。验证 Macro-F1 平台期可能触发早停，当前结果包括这一训练选择规则的影响。')
    heading('模块消融与序列长度',2)
    choices={'TGM':'完整 TGM','TGM:no_spatial':'去掉空间分支','TGM:no_temporal':'去掉时间分支',
             'TGM:no_stats':'去掉统计分支','TGM:no_attention':'平均融合替代注意力'}
    rows=[]
    for method,label in choices.items():
        subset=sorted([r for r in records if r['protocol']=='chronological' and r['length']==16 and r['model']==method],key=lambda r:r['seed'])
        vals=[r['macro_f1'] for r in subset]
        rows.append([label,*[f'{x:.3f}' for x in vals],f'{statistics.mean(vals):.3f}'])
    table(['配置','种子 42','种子 73','种子 101','均值'],rows,[2.3,1.1,1.1,1.1,1.1])
    figure('tgm_ablation.png','图 6 TGM 模块消融  使用相同连接划分并保留各训练种子')
    paragraph('去掉统计分支的三个种子均为 0.592，提示完整连接统计量对当前样本具有明显作用。完整网络没有稳定超过所有删减版本，各模块是否带来可推广收益仍需更多采集环境与训练重复。此处消融只改变对应分支或融合方式，不改变测试连接。')
    length_rows=sorted([r for r in records if r['protocol']=='chronological' and r['seed']==73 and r['model']=='TGM'],key=lambda r:r['length'])
    table(['前缀包数','Macro-F1','说明'],[[r['length'],f"{r['macro_f1']:.3f}",'固定种子 73，完整连接统计量保持不变'] for r in length_rows],[1.25,1.25,4.2])
    paragraph('长度试验用于观察本地输入设定的敏感性，未据测试分数重新选择主配置，主配置仍采用论文推荐的 16 包。长度试验只有一个种子，不能给出普遍最优长度。')
    heading('AdaDoHTool 公开结构原型的机制对照',2)
    paragraph('出版社预览公开了 TLS 记录词嵌入、TextCNN、近邻表示学习、特征与标签记忆库、置信度筛选更新等组成。[12] 本次未取得原文专用损失、词嵌入训练细节、记忆更新规则和完整参数；公开全文接口要求授权，精确名称检索未发现作者代码。为避免把推测当作论文实现，以下统一称为自建 TLS-CNN 与 KNN 原型，AdaDoHTool 完整复现状态保持为未完成。')
    paragraph('原型取客户端至服务器方向的前 32 条 TLS 外层应用记录长度，通过可训练的 64 维嵌入、核长 3/4/5 的 TextCNN 和 128 维归一化特征编码。训练使用交叉熵加 0.1 倍批内有监督软近邻负对数损失，温度 0.1；这是本地替代损失，未经原论文核对。测试采用 K=5 的余弦相似度加权投票，记忆容量 1,024，置信度阈值 0.9，FIFO 替换，骨干参数冻结。TLS 1.3 的加密握手也可能采用外层类型 23，本提取未作解密区分。')
    paragraph('每个原测试集先固定随机抽取约 10% 连接作为支持池。冻结记忆库、0% 标签在线更新、10% 标签在线更新三个条件均只对剩余相同连接计分：按时间划分为 238 条，随机划分为 241 条。只有 10% 条件可访问支持池标签，且假定这些标注在评分开始前已经取得；评分连接标签仅用于计算指标。每条评分连接先预测，再按置信度选择是否加入伪标签记忆库，不允许用未来评分连接更新当前预测。三份抓包按各自经过小时排序并交错形成虚拟测试流，该顺序不是现实网络的共同时间轴。')
    rows=[]
    for mode,label in [('frozen','冻结源记忆库'),('online0','0% 标签在线更新'),('online10','约 10% 标签支持加在线更新')]:
        values=[]
        for protocol in ('chronological','random_session'):
            selected=[r['macro_f1'] for r in data['adaptation'] if r['protocol']==protocol and r['mode']==mode]
            values.append(statistics.mean(selected))
        rows.append([label,*[f'{v:.3f}' for v in values]])
    table(['机制条件','按时间划分 Macro-F1','随机划分 Macro-F1'],rows,[3.0,1.85,1.85])
    paragraph('三个机制条件的分类分数一致：在这批同一实验服务器的工具样本上，在线更新没有带来可测的分类提升。该结果仅说明原型在本数据和虚拟输入顺序下的行为，既不能证实，也不能否定原 AdaDoHTool 在未知解析器上的收益。完成其严格复现仍需要可核查的原方法全文或代码，以及同一工具标签空间下跨解析器的原始序列；若扩展到隧道二分类，还需配套正常序列。')
