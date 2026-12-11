from pathlib import Path
import json
from docx import Document
from docx.shared import Inches, Pt, RGBColor
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_CELL_VERTICAL_ALIGNMENT

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / 'outputs' / 'doh_proposal'
BUILD = Path(__file__).parent
OUT.mkdir(parents=True, exist_ok=True)

refs = [
 ('1', 'Hoffman P, McManus P. DNS Queries over HTTPS (DoH). RFC 8484, 2018.', 'https://www.rfc-editor.org/rfc/rfc8484.html'),
 ('2', 'MontazeriShatoori M, Davidson L, Kaur G, Lashkari A H. Detection of DoH Tunnels using Time-series Classification of Encrypted Traffic. IEEE CyberSciTech, 2020, 63–70. DOI 10.1109/DASC-PICom-CBDCom-CyberSciTech49142.2020.00026.', 'https://conferences.computer.org/dasc/pdfs/DASC-PICom-CBDCom-CyberSciTech2020-2UWbBjTopBmrRfcxvYY1Gc/660900a063/660900a063.pdf'),
 ('3', 'Canadian Institute for Cybersecurity. CIRA-CIC-DoHBrw-2020 数据集官方说明.', 'https://www.unb.ca/cic/datasets/dohbrw-2020.html'),
 ('4', 'Jeřábek K, Hynek K, Ryšavý O. Comparative Analysis of DNS over HTTPS Detectors. Computer Networks, 2024, 247: 110452. DOI 10.1016/j.comnet.2024.110452.', 'https://www.fit.vut.cz/research/result/c188647/.en'),
 ('5', 'Xie R, Cao J, Dong E, et al. Rosetta: Enabling Robust TLS Encrypted Traffic Classification in Diverse Network Environments with TCP-Aware Traffic Augmentation. USENIX Security, 2023, 625–642.', 'https://www.usenix.org/conference/usenixsecurity23/presentation/xie'),
 ('6', 'Yi Y, Hu X, Miao Y, et al. AdaDoHTool: A test-time adaptive framework for identifying DoH tunneling tools with unknown resolvers. Computer Networks, 2026, 288: 112645. DOI 10.1016/j.comnet.2026.112645.', 'https://doi.org/10.1016/j.comnet.2026.112645'),
 ('7', 'Lashkari A H et al. DoHLyzer 与 DoHMeter 项目代码.', 'https://github.com/ahlashkari/DoHlyzer'),
]

pages = []
def page(title, intro=None):
    p={'title':title, 'blocks':[]}; pages.append(p)
    if intro: p['blocks'].append(('p',intro))
    return p['blocks']
def para(b,t): b.append(('p',t))
def sub(b,t): b.append(('h',t))
def table(b,headers,rows,widths=None): b.append(('table',{'headers':headers,'rows':rows,'widths':widths}))

b=page('DoH 隧道检测方法调研与基线复现', '期中开题报告详细版与后续工作指南\n研究重点为数据划分方式和统计特征选择对检测结果的影响。')
para(b,'团队成员为 A、B、C。开题汇报日期为2026年11月9日，材料编制日期为2026年11月5日。项目以公开流量数据和普通电脑上的传统分类模型为基础，核心实验按4周安排。')
sub(b,'项目概述')
para(b,'我们拟区分浏览器正常查询产生的 DoH 流量与实验工具生成的 DoH 隧道流量。先建立随机森林基线，再检验训练数据是否包含目标解析器对检测结果的影响，并比较包长、时间等统计特征。研究重点是形成可复查的评测流程和适用范围分析。')
table(b,['课程要求','本项目对应内容'],[
 ['选题背景与问题意义','加密通信下的隧道识别及检测结果的可靠性'],
 ['挑战与难点','数据可得性、标签与分组、环境线索、评测可比性'],
 ['大体方案与已有准备','公开数据基线、受控分组实验及初步文献核对'],
 ['团队分工与时间安排','A 文献与报告，B PPT 与汇报，C 实验与绘图'],
 ['期末衔接','论文形式书面报告、10分钟展示及2分钟问答']
],[1.55,4.95])
sub(b,'当前工作状态')
para(b,'已完成初步文献与官方资源入口核对、任务边界定义、实验方案和分工设计。官方说明提供 CSV 和原始流量，但实际数据文件尚未取得和审计，分类模型尚未训练。本报告中的效果数值均注明为文献报告结果，不代表我们的实验结果。')
para(b,'期中采用前5页幻灯片完成3分钟汇报，随后3分钟问答。期末展示日期依据课件为12月21日或28日，具体批次由课程安排确定。')

b=page('一 研究背景与基本概念')
para(b,'DNS 解析器帮助客户端查询域名对应的地址。DoH 将 DNS 查询与响应放入 HTTPS 传输，以保护通信内容。对于路径上的观察者，内容更难直接读取，但流量的长度、方向和时间等外部信息仍可用于统计分析。[1]')
table(b,['概念','在本项目中的含义'],[
 ['解析器','提供 DNS 查询服务的服务器或服务商，如 Cloudflare、Google DNS'],
 ['正常 DoH','数据集实验中，浏览器正常访问产生的加密 DNS 查询'],
 ['DoH 隧道','借 DNS 请求与响应承载其他数据，再经 DoH 传输的通信方式'],
 ['流量特征','一条通信流的发送接收字节数、包长度统计和时间统计等'],
 ['标签','采集实验中已知的类别，是训练目标和评估答案'],
 ['跨解析器测试','训练数据不含某解析器，使用该解析器的数据检验模型']
],[1.3,5.2])
sub(b,'安全问题与研究边界')
para(b,'DNS 隧道可被用于隐蔽通信和数据外传，也可能有正常用途。本项目使用数据集中正常与隧道流量的实验标签。模型输出表示对这些实验类别的预测，不能独立证明某次真实通信具有恶意意图。[2][3]')
para(b,'研究对象限定为 DoH 内部的正常与隧道二分类。DoH 与普通 HTTPS 的区分、不同隧道工具之间的多分类、访问网页推断属于相关但不同的任务，文献调研中分别记录，避免混合比较分数。')
sub(b,'选题意义')
para(b,'公开数据使我们能够在有限时间和计算资源下复现基础检测流程。改变训练数据是否覆盖目标解析器，可以检验模型在特定数据条件下的适用范围。对于课程作业，可复查的实验设计和对结果的解释，比预设模型必须达到某个高分更有实际意义。')

b=page('二 相关工作与项目定位')
table(b,['参考工作','已核对内容','本项目用途'],[
 ['原始检测论文 2020 [2]','公开采集方案与检测基线。表 IV 报告随机森林 F-score 为0.999','优先阅读数据与评测章节，核对基线实现条件'],
 ['对比研究 2024 [4]','复现并评估7种 DoH 检测方案，讨论迁移与长期效果','学习统一评测方法，注意其主要任务为 DoH 检测'],
 ['Rosetta 2023 [5]','研究不同网络环境对 TLS 流量分类的影响','作为跨环境评测的背景，暂不复现其完整框架'],
 ['AdaDoHTool 2026 [6]','研究未知解析器下的隧道工具识别和测试时适应','确认跨解析器已有相关工作，记录与二分类的差别']
],[1.3,2.9,2.3])
para(b,'0.999 是作者在原论文设置下的报告值。原文按流划分80%训练与20%测试，整流统计特征基线与早期时间序列检测使用不同输入。我们首先复现统计特征基线流程，原论文未充分披露或本地实现不同的参数逐项说明，不承诺严格数值重现。[2]')
sub(b,'本项目定位')
para(b,'本项目属于方法调研与复现实证分析。跨解析器评测和特征选择均已有相关研究，暂不将其表述为首次提出的方法。课程工作的具体贡献是整理可比的任务定义，在统一数据和测试条件下复现基线，并提供训练来源、特征与误判之间的证据。')
sub(b,'后续调研方法')
para(b,'A 以[2]和[4]为起点，沿参考文献及后续引用扩展检索。关键词包括 DoH tunnel detection、encrypted DNS traffic classification、cross-resolver generalization、evaluation bias。每篇记录任务、数据版本、输入特征、划分单位、模型、指标、代码和局限。第一周精读5至8篇核心文献，逐步建立约30篇候选文献表，筛除不直接相关内容。')
para(b,'当前核对深度不同：[2]已核对方法和表 IV，[4][5]已核对官方摘要，[6]已核对出版信息与公开摘要。对未核对的实验细节保留待查标记。')

b=page('三 研究问题与预期成果')
sub(b,'研究问题')
para(b,'RQ1 在清理标识字段和重复记录后，随机森林在公开数据上能取得怎样的检测表现，复现流程与原文存在哪些差异？')
para(b,'RQ2 对同一目标解析器的同一批测试样本，训练数据包含或不包含该解析器时，检测表现是否发生变化？训练规模与正常隧道比例尽量保持一致。')
para(b,'RQ3 包长特征和时间特征分别支持怎样的检测表现，组合后是否更稳定？该问题作为核心实验顺利完成后的扩展。')
sub(b,'需要检验的假设')
para(b,'训练中未见过的解析器可能导致特征分布变化，检测表现可能下降。包长与时间特征可能具有不同的跨环境稳定性。两者均为待检验假设，实验也可能观察到表现稳定或某些解析器更易识别。')
table(b,['层次','完成标准'],[
 ['最小完成范围','可用数据审计、随机森林基线、重复运行记录、误判分析、相关工作总结'],
 ['核心评测范围','在分组可信且样本充足时完成留一解析器测试及配对对照'],
 ['可选扩展','逻辑回归参照、包长与时间特征对照、训练样本量敏感性'],
 ['期末交付物','论文形式报告、实验配置和处理脚本、结果表、主要图表、10分钟展示']
],[1.4,5.1])
sub(b,'完成标准与解释范围')
para(b,'成功标准是他人能依据记录重新得到相近的结果，并能判断结论适用于什么数据和划分条件。F1 大幅提高、跨解析器一定下降、发现此前未知漏洞均不作为预先承诺。')
para(b,'整流 CSV 支持离线检测评估。由完整通信流计算的时间与包长统计已经使用后续包的信息，因此不能据此声称完成实时或早期检测。实验范围也不包括解密内容和真实网络中的自动阻断。')

b=page('四 数据获取与审计流程')
para(b,'首选 CIRA-CIC-DoHBrw-2020 的正常 DoH 与隧道 DoH CSV。官方说明涉及4类解析器与3种隧道工具；实际可用文件、标签名称、记录数量和服务器地址映射都以下载版本审计为准。[3]')
table(b,['检查项','具体操作与记录'],[
 ['来源与版本','保存官方链接、取得日期、许可与引用要求、文件名、大小和 SHA256'],
 ['标签','列出所有标签值及数量，确认正常与隧道映射，不混入非 DoH 类别'],
 ['解析器分组','用采集说明和服务器地址交叉核对，不能将隧道工具名当作解析器'],
 ['特征与元数据','统计量作为输入。IP、标签、来源文件名、绝对时间戳保留供审计和分组'],
 ['重复与冲突','以输入统计量构建重复组，冲突标签单列；同组样本不得跨训练与测试'],
 ['缺失与异常','统计 NaN、无穷值和异常范围，记录清理前后各类样本量'],
 ['样本覆盖','输出解析器乘类别计数表；能取得工具信息时再输出解析器乘工具表']
],[1.3,5.2])
sub(b,'继续开展跨解析器实验的条件')
para(b,'必须能够可靠识别解析器，并在训练与目标测试组中同时保留正常和隧道样本。目标测试组每类优先保留至少200条，若正常样本更多则增加其数量以改善误报估计。200条只作为小规模探索的最低工作门槛，不代表足够估计很低的误报率。')
sub(b,'数据不足时的调整')
para(b,'截至材料编制，尚未完成实际 CSV 下载。官方入口此前出现过错误，需要优先确认。若11月8日前不能取得可信文件，则开题如实说明状态；若11月12日前仍无法完成来源核验和分组，暂停跨解析器承诺，调整为可信 CSV 上的特征与数据规模分析。镜像文件只有在来源、字段和标签经核验后才采用。')
para(b,'无可验证数据时，及时改成方法与评测综述，并与教师核对课程要求。不能用随机生成的数据替代真实实验，也不能把文件名直接用作检测特征。')

b=page('五 实验设计与可比性控制')
table(b,['编号','实验设置','主要作用'],[
 ['E0 基线','按重复组划分训练测试，尽量保持类别比例，约80%训练20%测试','跑通流程并记录与原文设置的差别'],
 ['E1 配对评测','固定目标解析器测试集，对比训练中包含和不包含该解析器','检验训练来源覆盖与检测表现的关系'],
 ['E2 特征扩展','在完全相同划分下，对比包长、时间和全部统计特征','检查信息来源与跨组稳定性']
],[1.2,3.0,2.3])
sub(b,'E1 的具体做法')
para(b,'第一步，全局建立重复组并分配开发池与封存测试池，同一重复组在全部解析器中只能属于一侧，尽量为各解析器保留约20%的测试记录。若存在可追溯的采集批次或会话，优先按这些更高层分组，并检查各组类别覆盖。')
para(b,'第二步，选定解析器 r。两种训练方式都使用 r 的同一个封存测试池。方式 A 从全部解析器的开发池采样，包含 r；方式 B 仅从其余解析器开发池采样，不包含 r。两种方式使用相同训练总量及正常隧道比例，来源构成和工具覆盖另行记录。')
para(b,'第三步，仅在开发池中选择参数和阈值，测试池不参与清理规则调整、调参或特征选择。方式 B 的验证也不使用 r 的数据。按可用解析器轮换，并以3个预先固定种子重复采样。')
para(b,'第四步，逐解析器比较同模型在同测试样本上的 F1、召回率和误报率。报告差值与波动，明确这反映训练分布覆盖的关联，不能据此把全部变化归因于某一种协议机制。')
sub(b,'需要避免的比较')
para(b,'E0 的混合测试集与 E1 的目标测试集难度可能不同，因此不能把两者分数之差直接解释成泛化损失。不同论文使用的任务、标签、样本和指标口径也可能不同，只作带条件的文献参照。')

b=page('六 实施步骤与评估口径')
sub(b,'C 的最小实施顺序')
para(b,'1 以 pandas 分块读取 CSV，生成标签与解析器计数表。保存原始文件不变，清理结果另存。\n2 建立排除字段清单、特征字典与重复组，保存固定划分索引。\n3 先用2万至5万条以内的分层样本跑通流程，再依据内存和类别覆盖调整规模。\n4 用 scikit-learn 实现随机森林，先固定100棵树和种子。参数与依赖版本完整记录。\n5 如需补缺失值，仅在训练池拟合补值规则；逻辑回归扩展的标准化同样仅在训练池拟合。\n6 导出逐条测试预测、概率、真实标签、解析器、运行时间和完整配置。')
para(b,'原文参数不充分披露时，明确列出本地设定。初始分类阈值固定为0.5；若调整阈值，只使用开发池并预先确定选择规则。若添加逻辑回归，只作为低成本参照，不扩大模型搜索范围。')
table(b,['指标','统一解释'],[
 ['隧道召回率','真实隧道记录中被正确检出的比例，反映漏检情况'],
 ['误报率','真实正常记录中被错误判成隧道的比例，同时列出误报数量与正常样本数'],
 ['隧道类 F1','使用隧道作为正类，综合精确率与召回率，不与宏平均混写'],
 ['PR 曲线与混淆矩阵','结合概率输出和实际类别比例展示，避免只报准确率'],
 ['运行开销','记录相同电脑上的训练时间、测试总耗时和样本数，不等同网络检测延迟']
],[1.4,5.1])
sub(b,'统计与复现记录')
para(b,'至少保留3个固定种子，报告各次结果、均值和标准差，逐解析器展示而不只给总体均值。重复种子的波动不代表对所有真实网络的不确定性。样本允许时给误报率和召回率补充置信区间；若按流抽样不能保证独立性，说明估计局限。')

b=page('七 结果分析与风险应对')
sub(b,'结果如何解释')
para(b,'如果 E1 的未覆盖训练方式表现下降，先核对样本数、类别比例和隧道工具覆盖，再检查包长和时间特征的分布差异。如果两种训练方式相近，报告该公开数据和特征设置下的稳定性，并考虑采集条件相似或任务较容易的可能性。')
para(b,'若某个解析器效果明显异常，单独列出其正常误报与隧道漏检样本。通过类别和特征分布寻找解释线索，特征重要性仅表明模型依赖，不能证明该特征是流量恶意的原因。结果与文献不同，先对齐任务、特征、采样、阈值和指标，保留差异说明。')
table(b,['风险或难点','处理方案'],[
 ['来源或解析器标签不清','先做数据审计，无法核验时收缩题目和结论范围'],
 ['训练测试出现相同记录','以重复组划分，报告去重前后数量及残余近重复风险'],
 ['模型记住环境标识','从输入排除 IP、文件名、标签和绝对时间戳'],
 ['解析器之间类别与工具不均','控制训练规模和类别比例，记录工具分布，保留混杂因素说明'],
 ['普通电脑内存不足','分块读取、限定行数和树规模，保存采样规则'],
 ['C 的实验任务集中','先完成审计与RF核心实验，E2和第二模型作为扩展；A/B承担核对与排版']
],[1.55,4.95])
sub(b,'期末图表清单')
para(b,'表1 数据来源和解析器乘类别计数。表2 模型配置与划分方式。图1 各解析器配对评测的 F1 与召回率。图2 误报率及对应样本数。图3 特征组对照或典型混淆矩阵。所有图注明模型、数据子集、正类、重复次数和误差线含义。')
para(b,'图表仅填入实际运行结果。开题可展示研究流程和预期交付物，实验结果栏保留待完成状态。完整流统计实验不生成伪装成实时检测曲线的结果图。')

b=page('八 团队分工与时间安排')
table(b,['成员','主责与交付物','协作接口'],[
 ['A','背景调研、参考文献、材料整理、报告撰写；交付文献矩阵与论文初稿','根据 C 的配置和结果写方法与讨论，和 B 统一表述'],
 ['B','PPT制作与汇报；交付3分钟开题、10分钟期末展示和讲稿','将 C 的图表转成展示内容，核对 A 的引文与口径'],
 ['C','数据审计、模型实验、绘图；交付脚本、配置、预测结果和原始图表','先向 A/B 提供数据可行性结论，再逐批交付结果']
],[0.5,3.5,2.5])
table(b,['阶段','主要安排','检查点'],[
 ['11月5日至8日','A整理核心文献，C优先核验数据，B完成开题材料与计时练习','确认题目范围，明确已完成和待完成事项'],
 ['11月9日','3分钟开题展示和3分钟问答','记录教师意见并修订实验范围'],
 ['11月10日至16日','完成文献矩阵、数据审计与预处理','数据可追溯，标签和分组可核验'],
 ['11月17日至23日','跑通RF基线并固定实验配置','可重复运行，输出预测和混淆矩阵'],
 ['11月24日至30日','完成E1配对评测与逐组分析','训练规模对齐，测试池封存'],
 ['12月1日至6日','视进度完成E2，整理核心结果','核心实验收尾，形成方法与结果初稿'],
 ['12月7日至20日','报告复核、图表整理、10分钟展示排练','核对引文和结论，按课程要求提交'],
 ['12月21日或28日','按课程安排完成期末展示','10分钟展示与2分钟问答']
],[1.35,3.35,1.8])
para(b,'每周一次短会。C先提交结果表和配置，A补充解释与限制，B核对图表是否能够支撑汇报中的说法。任何题目收缩或指标调整都写入变更记录。')

b=page('九 下一步任务与期末报告结构')
sub(b,'开题前的具体任务')
para(b,'A：精读原始论文的数据与实验章节，完成至少5篇核心材料的任务对照表。检查“正常隧道二分类”和“DoH识别”是否分别标注，准备研究意义与已有工作的说明。')
para(b,'B：使用前5页主汇报幻灯片，按15秒、40秒、55秒、35秒、35秒分配时间，总计180秒。备用页仅在问答时使用。更新11月8日以前的数据状态，若尚无结果，继续使用初步方案表述。')
para(b,'C：首先取得可信 CSV 样本，列出字段与标签，生成解析器乘类别计数。先确认分组能否开展，再建立完整训练流程。开题前若只完成数据审计，也如实展示审计结论。')
sub(b,'建议保存的工作材料')
table(b,['材料','必要字段或内容'],[
 ['文献矩阵','编号、任务、数据版本、输入、划分单位、模型、指标、代码、局限'],
 ['数据清单','来源、许可、日期、文件、哈希、行数、标签、解析器映射依据'],
 ['实验配置','特征列表、排除字段、采样规则、划分索引、种子、阈值、模型与依赖版本'],
 ['结果记录','真实标签、预测、概率、解析器、配置编号、运行时间'],
 ['图表与讨论','原始结果表、绘图参数、图注、误判案例和结论适用范围']
],[1.3,5.2])
sub(b,'期末论文形式报告建议结构')
para(b,'摘要说明任务、设置和真实发现。引言解释问题与范围。相关工作按检测任务和评测方式分类。方法部分介绍数据审计、特征、模型和配对实验。实验部分报告设置、指标、逐组结果与误判。讨论部分解释可能因素及局限，最后总结证据支持的结论并列出参考文献。')
para(b,'如果需要缩减工作量，优先保留数据审计、RF基线和可信的核心评测。第二个模型和额外参数搜索可以取消；若分组条件不成立，则更新题目和汇报内容，不继续使用跨解析器结论。')

scripts=[
 '各位老师好，我们的题目是 DoH 隧道检测方法调研与基线复现，重点研究数据划分对检测结果的影响。我们计划使用公开数据和普通电脑，完成基线复现与评测分析。',
 'DoH通过HTTPS传输DNS查询，保护通信内容，但也使路径上的安全设备更难直接检查其中的数据。DNS隧道可能借查询通道传输其他数据。我们研究的是公开实验数据中正常查询与隧道通信的区分。原始论文的随机森林F-score已达到0.999，因此我们的重点是核对高分对应的评测条件及适用范围。',
 '研究方案分两步。首先审计数据和标签，使用包长、时间等统计特征训练随机森林。随后固定某一解析器的测试样本，比较训练数据包含该解析器和完全不包含它的两种情况。两种情况尽量对齐训练规模和类别比例，并轮换目标解析器。评价指标包括隧道类F1、召回率和正常流量误报率。',
 '主要难点是数据来源与解析器分组是否可靠，以及模型是否利用了环境线索。我们会排除IP和文件名等输入，按重复组划分数据，避免相同记录出现在训练和测试中。目前已完成初步文献核对与实验设计，实际CSV审计和模型训练尚未完成。跨解析器已有相关研究，我们将据实定位为复现与评测分析。',
 '团队中A负责文献与报告，B负责PPT与汇报，C负责实验与绘图。开题后用四周完成数据审计、基线和核心评测，十二月整理书面报告与期末展示。若分组不可靠，将调整为可信数据上的特征分析。预期交付可重复的实验流程、逐组结果和适用范围说明。谢谢。'
]
b=page('附录一 三分钟汇报讲稿')
para(b,'本讲稿对应展示版前5页。时间为排练分配目标，应以B实际语速计时调整。第6页起为问答备用材料。')
for i,(t,sec) in enumerate(zip(scripts,[15,40,55,35,35]),1):
    sub(b,f'第{i}页 约{sec}秒')
    para(b,t)
para(b,'开题前更新原则：仅当C已经提供可核验文件和计数结果时，才把“数据审计尚未完成”改为“已取得数据并完成初步审计”。新增结果必须同时补充设置与样本数。')

b=page('附录二 提问交流准备')
qas=[
 ('已有论文接近满分 你们为什么还做','我们的任务是复现和评测可靠性分析。原文分数对应特定数据与设置，我们检验训练来源改变后同一测试集上的表现。不能把本项目分数与不同设置的论文分数直接排名。'),
 ('你们的创新点是什么','目前定位为课程实证分析，不宣称提出新检测算法。跨解析器已有相关工作，我们的具体工作是统一任务与控制条件，整理可复查的基线、逐组误判和特征对照。是否存在新的观察以实验和后续调研为准。'),
 ('恶意流量是怎么确定的','使用采集实验提供的正常与隧道标签。标签来自生成场景，不是通过模型反向给出的。隧道工具不自动代表现实中的恶意意图，结论限定于该数据的实验类别。'),
 ('如何切换解析器 是否要更改电脑设置','本阶段在已有数据中按解析器分组，留出某组进行测试。需要根据采集说明和服务器地址核验分组，不需要现场改变电脑DNS。'),
 ('如果不同解析器表现都很好怎么办','如实报告稳定结果，同时核对是否残留标识线索、重复记录或采集条件相似等因素。稳定性也是结果，但只适用于已验证设置。'),
 ('普通电脑能否完成 数据拿不到怎么办','先用有限规模CSV和随机森林。数据可得性是第一项检查；分组不可靠时缩减到可信数据上的特征分析，无可信数据时及时调整为评测综述并核对课程要求。'),
 ('这个模型能实时阻断攻击吗','当前计划使用整流统计特征做离线评估。整流特征使用了后续通信信息，因此本阶段不能声称实时或早期检测，推理耗时也不等于网络检测延迟。'),
]
for q,a in qas:
    sub(b,q); para(b,a)

b=page('附录三 参考文献与阅读顺序')
para(b,'建议先读[2]的采集与评测章节，再读[4]了解比较研究的设计。[1]用于协议定义，[3][7]用于核对数据和字段，[5][6]用于扩展环境变化与未知解析器背景。链接核对日期为2026年11月5日。')
for num,desc,url in refs:
    b.append(('ref',{'n':num,'desc':desc,'url':url}))
para(b,'课件要求来源为用户提供的期中开题与期末报告截图。期中11月9日，3分钟展示与3分钟问答；期末12月21日或28日，10分钟展示与2分钟问答，并提交论文形式书面报告。')

doc=Document()
sec=doc.sections[0]
sec.page_width=Inches(8.5);sec.page_height=Inches(11)
sec.top_margin=Inches(.7);sec.bottom_margin=Inches(.65)
sec.left_margin=Inches(.85);sec.right_margin=Inches(.85)
sec.footer_distance=Inches(.3)
styles=doc.styles
for name,size in [('Normal',11),('Title',22),('Heading 1',17),('Heading 2',12)]:
    s=styles[name];s.font.name='Arial';s.font.size=Pt(size);s.font.color.rgb=RGBColor(0,0,0)
    rf=s.element.get_or_add_rPr().get_or_add_rFonts()
    for a in list(rf.attrib):
        if 'theme' in a.lower(): del rf.attrib[a]
    for a in ['ascii','hAnsi','eastAsia','cs']:rf.set(qn('w:'+a),'Arial Unicode MS')
    s.paragraph_format.space_after=Pt(6)
    s.paragraph_format.line_spacing=1.15
styles['Heading 1'].paragraph_format.space_before=Pt(0)
styles['Heading 1'].paragraph_format.space_after=Pt(13)
styles['Heading 2'].paragraph_format.space_before=Pt(10)
styles['Heading 2'].paragraph_format.space_after=Pt(5)
styles['Title'].paragraph_format.space_after=Pt(12)
for sty in styles:
    for border in list(sty.element.iter(qn('w:pBdr'))):border.getparent().remove(border)

def cellformat(cell, header, rowidx):
    tcPr=cell._tc.get_or_add_tcPr()
    shd=OxmlElement('w:shd');shd.set(qn('w:fill'),'174F72' if header else ('F2F6F8' if rowidx%2==0 else 'FFFFFF'));tcPr.append(shd)
    borders=OxmlElement('w:tcBorders')
    for side in ['top','left','bottom','right']:
        e=OxmlElement('w:'+side);e.set(qn('w:val'),'single');e.set(qn('w:sz'),'4');e.set(qn('w:color'),'D9D9D9');borders.append(e)
    tcPr.append(borders)
    mar=OxmlElement('w:tcMar')
    for side,amt in [('top','85'),('bottom','85'),('left','100'),('right','100')]:
        e=OxmlElement('w:'+side);e.set(qn('w:w'),amt);e.set(qn('w:type'),'dxa');mar.append(e)
    tcPr.append(mar);cell.vertical_alignment=WD_CELL_VERTICAL_ALIGNMENT.CENTER
    for p in cell.paragraphs:
        p.paragraph_format.line_spacing=1.1;p.paragraph_format.space_after=Pt(0)
        for r in p.runs:
            r.font.size=Pt(10);r.font.bold=header;r.font.color.rgb=RGBColor.from_string('FFFFFF' if header else '000000')

def hyperlink(p,text,url):
    rel=p.part.relate_to(url,'http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink',is_external=True)
    h=OxmlElement('w:hyperlink');h.set(qn('r:id'),rel)
    r=OxmlElement('w:r');pr=OxmlElement('w:rPr')
    c=OxmlElement('w:color');c.set(qn('w:val'),'174F72');pr.append(c)
    r.append(pr);t=OxmlElement('w:t');t.text=text;r.append(t);h.append(r);p._p.append(h)

for idx,pdata in enumerate(pages):
    ph=doc.add_paragraph(pdata['title'],style='Title' if idx==0 else 'Heading 1')
    if idx:ph.paragraph_format.page_break_before=True
    for typ,data in pdata['blocks']:
        if typ=='p': doc.add_paragraph(data)
        elif typ=='h': doc.add_paragraph(data,style='Heading 2')
        elif typ=='table':
            t=doc.add_table(rows=1, cols=len(data['headers']));t.alignment=WD_TABLE_ALIGNMENT.CENTER;t.autofit=False
            for j,txt in enumerate(data['headers']):t.rows[0].cells[j].text=txt
            for rr in data['rows']:
                cells=t.add_row().cells
                for j,txt in enumerate(rr):cells[j].text=txt
            if data['widths']:
                for j,w in enumerate(data['widths']):t.columns[j].width=Inches(w)
                for row in t.rows:
                    for j,w in enumerate(data['widths']):row.cells[j].width=Inches(w)
            repeat=OxmlElement('w:tblHeader');t.rows[0]._tr.get_or_add_trPr().append(repeat)
            for ri,row in enumerate(t.rows):
                cant=OxmlElement('w:cantSplit');row._tr.get_or_add_trPr().append(cant)
                for ci,cell in enumerate(row.cells):
                    cellformat(cell,ri==0,ri)
                    if ci==0 and len(cell.text)<12:
                        for pp in cell.paragraphs:pp.alignment=WD_ALIGN_PARAGRAPH.CENTER
            spacer=doc.add_paragraph();spacer.paragraph_format.space_after=Pt(2);spacer.paragraph_format.line_spacing=Pt(3)
        elif typ=='ref':
            p=doc.add_paragraph(f"[{data['n']}] {data['desc']} ")
            hyperlink(p,'查看来源',data['url'])
            p.paragraph_format.space_after=Pt(10)
footer=sec.footer.paragraphs[0];footer.alignment=WD_ALIGN_PARAGRAPH.CENTER
rr=footer.add_run();fld=OxmlElement('w:fldSimple');fld.set(qn('w:instr'),'PAGE');rr._r.addnext(fld)
doc.core_properties.title='DoH 隧道检测方法调研与基线复现'
doc.core_properties.subject='期中开题报告与后续工作指南'
doc.core_properties.author='A B C'
path=OUT/'DoH开题报告_详细工作版.docx';doc.save(path)
(BUILD/'report_content.json').write_text(json.dumps(pages,ensure_ascii=False,indent=2))
(BUILD/'references.json').write_text(json.dumps(refs,ensure_ascii=False,indent=2))
(BUILD/'talk_scripts.json').write_text(json.dumps(scripts,ensure_ascii=False,indent=2))
md=[]
for p in pages:
    md.append('# '+p['title'])
    for kind,data in p['blocks']:
        if kind in ('p','h'):md.append(('## ' if kind=='h' else '')+data)
        elif kind=='table':
            md.append('| '+' | '.join(data['headers'])+' |')
            md.append('| '+' | '.join(['---']*len(data['headers']))+' |')
            md.extend('| '+' | '.join(r)+' |' for r in data['rows'])
        elif kind=='ref':md.append(f"[{data['n']}] {data['desc']} [{data['url']}]({data['url']})")
    md.append('')
(BUILD/'详细工作版.md').write_text('\n\n'.join(md))
print(json.dumps({'docx':str(path),'planned_pages':len(pages),'script_chars':sum(len(x) for x in scripts)},ensure_ascii=False))
