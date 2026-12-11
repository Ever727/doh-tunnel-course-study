"""Create the course report from verified experiment summaries."""

import json
import os
import re
import statistics
from pathlib import Path

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_CELL_VERTICAL_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.opc.constants import RELATIONSHIP_TYPE
from docx.shared import Inches, Pt, RGBColor


ROOT = Path(__file__).resolve().parents[2]
REPRO = ROOT / "outputs/doh_proposal/reproduction"
OUT = Path(os.environ.get("DOH_REPORT_DIR", ROOT / "outputs/doh_sequence"))
DATA = json.loads((ROOT / "outputs/doh_final/figures/report_data.json").read_text())
SEQ = json.loads((ROOT / "outputs/doh_sequence/tables/summary.json").read_text())
RAW = DATA["records"]
MODELS = ["RandomForest", "XGBoost", "STCR", "Stacked", "MTL"]
NAMES = {"RandomForest": "随机森林", "XGBoost": "XGBoost", "STCR": "STCR 重实现",
         "Stacked": "堆叠重实现", "MTL": "MTL 两任务"}
RESOLVERS = ["AdGuard", "Cloudflare", "Google DNS", "Quad9"]


def subset(**criteria):
    return [r for r in RAW if all(r.get(k) == v for k, v in criteria.items())]


def mean(records, metric):
    return statistics.mean(r[metric] for r in records)


def f(value):
    return f"{value:.3f}"


def pct(value):
    return f"{value:.2%}"


def run_font(run, size=None, bold=None):
    run.font.name = "Times New Roman"
    run._element.get_or_add_rPr().rFonts.set(qn("w:eastAsia"), "Songti SC")
    if size is not None: run.font.size = Pt(size)
    if bold is not None: run.bold = bold


doc = Document()
for fonts in doc.styles.element.iter(qn("w:rFonts")):
    for attribute in list(fonts.attrib):
        if "theme" in attribute.lower():
            del fonts.attrib[attribute]
    fonts.set(qn("w:ascii"), "Times New Roman")
    fonts.set(qn("w:hAnsi"), "Times New Roman")
    fonts.set(qn("w:eastAsia"), "Songti SC")
for language in doc.styles.element.iter(qn("w:lang")):
    language.set(qn("w:eastAsia"), "zh-CN")
for border in list(doc.styles["Title"].element.iter(qn("w:pBdr"))):
    border.getparent().remove(border)
section = doc.sections[0]
section.page_width, section.page_height = Inches(8.5), Inches(11)
section.top_margin, section.bottom_margin = Inches(.75), Inches(.75)
section.left_margin, section.right_margin = Inches(.85), Inches(.85)
for name, size in (("Normal", 11), ("Title", 24), ("Subtitle", 11), ("Heading 1", 16), ("Heading 2", 12.5)):
    style = doc.styles[name]
    style.font.name = "Times New Roman"
    style.font.size = Pt(size)
    style.font.color.rgb = RGBColor(0, 0, 0)
    style._element.get_or_add_rPr().rFonts.set(qn("w:eastAsia"), "Songti SC")
    style.paragraph_format.space_after = Pt(6)
doc.styles["Normal"].paragraph_format.line_spacing = Pt(17)
doc.styles["Normal"].paragraph_format.widow_control = True
grid = OxmlElement("w:snapToGrid"); grid.set(qn("w:val"), "0")
doc.styles["Normal"].element.get_or_add_pPr().append(grid)
doc.styles["Subtitle"].font.italic = False
doc.styles["Heading 1"].paragraph_format.space_before = Pt(16)
doc.styles["Heading 2"].paragraph_format.space_before = Pt(10)
doc.styles["Heading 1"].paragraph_format.line_spacing = Pt(24)
doc.styles["Heading 2"].paragraph_format.line_spacing = Pt(18)
doc.styles["Subtitle"].paragraph_format.line_spacing = Pt(17)
header = section.header.paragraphs[0]
run_font(header.add_run("网络空间安全课程研究报告"), 9)
footer = section.footer.paragraphs[0]
footer.alignment = WD_ALIGN_PARAGRAPH.CENTER
field = OxmlElement("w:fldSimple"); field.set(qn("w:instr"), "PAGE")
footer._p.append(field)


def paragraph(text, style=None):
    p = doc.add_paragraph(text, style)
    for run in p.runs: run_font(run)
    return p


def heading(text, level=1):
    if level == 2:
        text = re.sub(r"^\d+\.\d+\s+", "", text)
    return doc.add_heading(text, level=level)


def table(headers, rows, widths):
    t = doc.add_table(rows=1, cols=len(headers))
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    t.autofit = False
    for col, width in zip(t.columns, widths): col.width = Inches(width)
    borders = OxmlElement("w:tblBorders")
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        item = OxmlElement("w:" + edge)
        for k, v in {"val": "single", "sz": "5", "color": "D9D9D9"}.items(): item.set(qn("w:" + k), v)
        borders.append(item)
    t._tbl.tblPr.append(borders)
    for i, header_text in enumerate(headers): t.rows[0].cells[i].text = str(header_text)
    repeat = OxmlElement("w:tblHeader"); t.rows[0]._tr.get_or_add_trPr().append(repeat)
    for row in rows:
        cells = t.add_row().cells
        for cell, value in zip(cells, row): cell.text = str(value)
    for row_index, row in enumerate(t.rows):
        no_split = OxmlElement("w:cantSplit"); row._tr.get_or_add_trPr().append(no_split)
        for col_index, cell in enumerate(row.cells):
            cell.width = Inches(widths[col_index]); cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
            props = cell._tc.get_or_add_tcPr()
            shading = OxmlElement("w:shd"); shading.set(qn("w:fill"), "DCE7F0" if row_index == 0 else ("F7F9FB" if row_index % 2 == 0 else "FFFFFF")); props.append(shading)
            margins = OxmlElement("w:tcMar")
            for edge in ("top", "left", "bottom", "right"):
                e = OxmlElement("w:" + edge); e.set(qn("w:w"), "80"); e.set(qn("w:type"), "dxa"); margins.append(e)
            props.append(margins)
            for p in cell.paragraphs:
                p.paragraph_format.space_after = Pt(0); p.paragraph_format.line_spacing = Pt(13)
                p.paragraph_format.keep_with_next = row_index < len(t.rows) - 1
                p.alignment = WD_ALIGN_PARAGRAPH.LEFT if col_index == 0 else WD_ALIGN_PARAGRAPH.CENTER
                for run in p.runs: run_font(run, 9.5, row_index == 0)
    doc.add_paragraph().paragraph_format.space_after = Pt(0)


def figure(name, caption):
    p = doc.add_paragraph()
    p.paragraph_format.keep_with_next = True
    p.paragraph_format.line_spacing = 1
    p.add_run().add_picture(str(OUT / "figures" / name), width=Inches(6.6))
    p = paragraph(caption)
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    for run in p.runs: run_font(run, 9)


paragraph("DoH 隧道检测与工具识别复现实验", "Title")
if not DATA.get("all_experiments_complete", False):
    paragraph("内部排版草稿  消融实验尚未全部完成", "Subtitle")
paragraph("课程研究报告  序列实验增补版  小组 A B C  2026 年 12 月 1 日", "Subtitle")
heading("摘要")
best = max(MODELS, key=lambda m: mean(subset(experiment="main", model=m, setting="unseen", rule="fixed"), "macro_f1"))
best_score = mean(subset(experiment="main", model=best, setting="unseen", rule="fixed"), "macro_f1")
best_seen_score = mean(subset(experiment="main", model=best, setting="seen", rule="fixed"), "macro_f1")
paragraph(f"本文研究已知 DNS over HTTPS 流量中的正常通信与隧道通信识别，重点考察训练阶段未见过的解析器。我们整理 CIRA-CIC-DoHBrw-2020 的 269,643 条 DoH 流，核查后保留 268,824 条，并在四家解析器、每家三组采集日期上完成五种方法的统一比较。测试日期在所有训练来源中整体排除，两种训练条件均固定为 5,000 条流。随机森林和 XGBoost 作为基线，另实现 STCR-DoH、循环网络堆叠和 MTL-DoHTA 两任务变体。固定阈值下，{NAMES[best]} 的留出解析器平均 Macro-F1 最高，为 {best_score:.3f}，训练覆盖目标解析器时为 {best_seen_score:.3f}，显示出对训练来源的敏感性。")
paragraph(f"我们进一步检验了验证集选阈值、训练规模、随机种子、留出工具和模块消融，并用 5,258 条去重 HKD 隧道向量与 201 条 DNS.SB 正常流做外部测试。各方法的检出率与误报率随数据来源发生变化。解析器覆盖、采集日期及工具组成共同影响结果。完整实验保留了划分索引、逐流预测、参数与数据指纹，便于检查和重跑。")
paragraph("本次增补从 HKD 原始抓包提取 1,333 条符合保留条件的 TCP 连接，完成 TGM 核心架构的三工具分类重实现、共同样本上的基线比较、三种子重复与模块消融。另依据 AdaDoHTool 公开说明运行 TLS-CNN 与近邻记忆库原型；其原文专用损失和参数尚未获得核实，因此原型结果不称为 AdaDoHTool 完整复现。工具分类与原二分类分别评估，新增 56 组配置。")
paragraph("关键词  DNS over HTTPS  隧道检测  跨解析器  复现实验  数据集偏差")

heading("1 研究背景与问题")
paragraph("DNS 将域名映射为网络地址。DoH 把 DNS 消息放入 HTTPS 连接，保护客户端与递归解析器之间的查询内容。正常网页访问会产生此类流量。隧道工具也能利用 DNS 查询承载额外通信，再经过 DoH 加密。本文中的隧道标签来自公开数据集的受控工具采集，含义是数据集标注的隧道通信。[1–3]")
paragraph("加密以后，观察者仍能看到包长、通信方向、传输字节数和时间分布。统计特征主实验输入为 29 项流级统计量；增补实验直接使用包级与 TLS 记录级序列。解析器、浏览器、工具及采集环境都可能改变这些统计量，因此同一数据来源中的高分能否转移到新解析器，是需要单独检验的问题。")
paragraph("本研究围绕三个问题展开。第一，训练包含目标解析器与完全留出该解析器时，检测表现相差多少。第二，近期论文架构在统一训练规模和划分条件下表现如何。第三，阈值、样本量、工具类型和外部采集来源会怎样影响漏报与误报。课程工作的贡献在于数据审计、可重跑的对照与边界分析。")

heading("2 相关工作与复现范围")
paragraph("STCR-DoH 使用互信息筛选、语义调制、时序卷积及 ReLU 注意力识别隧道流量。[4] Abrahim 等使用两个 GRU、两个 LSTM 的折外预测训练 XGBoost 元分类器，作者公开了实现。[5,6] MTL-DoHTA 通过共享 CNN、任务注意力和 GradNorm 联合处理 DoH 识别、隧道检测及来源分类。[7] 本文分别保留这些工作的核心网络组成，并把数据划分与评估范围统一到课程问题。")
paragraph("近期方法还研究了异常评分集成、测试时适应、包级序列融合和去中心化学习。HERALD 的异常评分集成已用于前期小样本试验。AdaDoHTool 面向未知解析器，其 TLS 记录序列与测试时更新机制具有直接参考价值。TGM 融合包长、方向、时间序列，主要识别隧道工具。CO-DEFEND 考察分布式训练条件。[12–15] 本次已执行 TGM 的 HKD 三工具适配实验；AdaDoHTool 仅依据公开结构建立参考原型，未完成原论文的严格复现。")
table(["方法", "本文实际执行", "与原工作的差异"], [
    ["随机森林与 XGBoost", "29 项统计量的二分类", "统一采集日划分与训练规模"],
    ["STCR 重实现", "19 项输入及完整核心模块", "按互信息取前 19 项，通道宽度等参数固定"],
    ["循环网络堆叠", "四个基模型及 XGBoost 元模型", "PyTorch 实现，内部折按日期分组"],
    ["MTL 两任务", "隧道二分类与工具识别", "采用两个任务，工具损失仅作用于隧道样本"],
    ["TGM", "原始连接序列与统计量三分支", "HKD 三分类；按表 3 采用四层编码器，歧义参数作本地选择"],
    ["AdaDoHTool 参考原型", "TLS-CNN 与近邻记忆库机制对照", "自建替代损失及嵌入；原论文完整复现未完成"],
], [1.35, 2.2, 3.15])
paragraph("本文报告本地重实现的实际结果。STCR 的若干结构参数、MTL 的两任务范围和堆叠的分组方式均有明确调整，论文原始分数与本表的分数对应不同评估条件。")

heading("3 数据来源与审计")
heading("3.1 主数据", 2)
paragraph("主数据由 CIRA-CIC-DoHBrw-2020 的公开镜像获得，保留了五个文件的来源信息。浏览器文件中 DoH 标记为真的记录标为正常，三个工具文件中对应记录标为隧道。源、目的 IP 仅用于匹配解析器。端口、时间戳、浏览器和工具来源用于审计或分组。[1,2]")
table(["解析器", "正常流", "隧道流", "正常采集日", "隧道采集日"], [
    ["AdGuard", "2,920", "22,224", 3, 9], ["Cloudflare", "1,880", "29,346", 7, 9],
    ["Google DNS", "12,012", "41,574", 11, 9], ["Quad9", "2,995", "156,692", 4, 9],
    ["合计", "19,807", "249,836", "按解析器统计", "按解析器统计"],
], [1.5, 1.2, 1.3, 1.35, 1.35])
paragraph("269,643 条记录均可唯一匹配一家解析器。对相同的 29 项模型输入，排除标签或解析器冲突的 341 条记录，并合并 478 条重复特征记录，保留 268,824 条。该规则较保守，会去掉统计行为相同且跨解析器出现的记录，因此结论对应这一清洗后的样本集合。")
paragraph("数据审计发现正常流与隧道流的采集日期完全分离。AdGuard 正常流只有三个采集日，Quad9 的 156,692 条隧道流中有 138,566 条来自 dns2tcp。流量条数较大，同时存在日期和工具组成上的不均衡。因此评估需要按解析器、日期及工具检查分布。")
paragraph("公开统计表的独立采集运行标识不足，日期被用作可核查的近似分组。同一长时间采集可能跨越相邻日期，因此日期隔离仍不能保证不同日期的流量完全独立。")
heading("3.2 外部数据", 2)
paragraph("HKD 使用 Abrahim 等作者发布的预处理表。表中包含 105,160 条隧道记录和 19,746 条正常记录。后者沿用 CIRA 正常来源。本研究提取隧道部分，去除相同统计向量后保留 5,258 条，再核对其与 CIRA 向量的六位小数指纹重叠。工具子类及解析器字段在这一表中缺失，因此外部结果报告整体隧道检出率。[6,10,11]")
paragraph("正常外部数据来自 DoH-Gen-C-DDD 的 Chrome 浏览抓包。下载压缩档案的前 256 MiB，取其中首个 DNS.SB 抓包的完整 pcapng 数据块，得到约 29 分钟、313,555 个包。TLS 握手中的服务名为 doh.dns.sb，目标地址为 185.222.222.222。使用 DoHlyzer 原始统计公式提取流量，排除末尾 120 秒内结束的流，保留 201 条有限值、去重的正常流。[8,9,16]")
paragraph("DoHlyzer 的兼容处理包含枚举引用修正、适配新版 Scapy 的离线回调，以及把时间值转换为浮点数。统计公式保持源码定义，流分段和网络环境仍可能产生跨来源差异。DNS.SB 样本代表同一抓包前段，覆盖范围应按这一条件理解。")

heading("4 实验设置")
heading("4.1 测试与验证划分", 2)
paragraph("每家解析器选择三组测试日期，每组包含一个正常日和一个隧道日。正常日需至少有 300 条流，隧道日需至少有 200 条流。按时间顺序在达标日期中等间隔选择，选取过程使用日期与样本数。每组测试日期在全部解析器的训练池中整体排除。")
paragraph("从其他解析器的开发数据中再选择一个正常日和一个隧道日做验证，并在所有训练来源中排除这两个日期。每类验证样本最多 2,500 条。两种训练条件均使用相同的源侧验证集、相同测试流和相同的训练类别数量。填补、缩放、特征筛选和内部折训练均在相应训练子集中完成。")
paragraph("训练覆盖目标解析器时，每类 2,500 条中包含该解析器的 625 条，另外 1,875 条来自其他解析器。留出目标解析器时，两类各 2,500 条全部来自其他三家。训练大小和类别数量匹配，目标数据以等量替换的方式进入训练。每个模型在四家解析器、三组日期、两种条件上共执行 24 组主实验。主随机种子固定为 73。")
test_rows = []
for resolver in RESOLVERS:
    parts = [r for r in DATA["test_counts"] if r["target"] == resolver]
    test_rows.append([resolver, sum(r["test_benign"] for r in parts), sum(r["test_tunnel"] for r in parts), len(parts)])
table(["目标解析器", "三组正常测试流", "三组隧道测试流", "日期组数"], test_rows, [1.8, 1.8, 1.8, 1.3])
paragraph(f"跨解析器的测试记录合计包含 {DATA['unique_test_benign']:,} 条正常流和 {DATA['unique_test_tunnel']:,} 条隧道流。每个目标的三组测试日期互异。不同训练配置复用这些测试记录，重复运行次数不增加独立测试样本数。")
heading("4.2 指标与阈值", 2)
paragraph("Macro-F1 是正常与隧道两个类别 F1 的算术平均值。隧道召回率等于检出的隧道数除以全部隧道数，正常误报率等于被判为隧道的正常流数除以全部正常流数。另保存 ROC AUC 和平均精确率 AP。AP 的基线取决于测试集合的隧道比例，解释时需要同时看类别数量。")
paragraph("主表采用固定阈值 0.5。阈值补充实验在源侧验证集上选择 Macro-F1 最大的阈值，再一次性应用于同一测试集。选择过程不读取目标测试标签。汇总先对每个目标的三组日期取平均，再对四家解析器等权平均。文中标准差描述不同解析器与日期配置间的观测波动，各配置并不满足严格独立同分布条件。")
heading("4.3 模型参数", 2)
table(["方法", "本地配置"], [
    ["随机森林", "100 棵树，默认不限制深度，29 项统计输入"],
    ["XGBoost", "100 棵树，深度 4，学习率 0.1，直方图算法"],
    ["STCR 重实现", "去除 Duration 后按训练互信息选 19 项，7 个残差块，32 通道，卷积核 3，4 个注意力头，50 轮，批量 128"],
    ["堆叠重实现", "GRU 与 LSTM 各采用 32 和 64 单元，隐藏全连接 32 单元，各训 10 轮、批量 64，日期分组 5 折，元模型 300 棵树、深度 3、学习率 0.05"],
    ["MTL 两任务", "随机森林平均重要性选 25 项，5×5 输入，卷积通道 32、64、128，共享层 64，50 轮，批量 128，GradNorm 系数 1.5"],
], [1.45, 5.25])
paragraph("神经网络采用 Adam，学习率 0.001。STCR 使用 Focal Loss，参数 α 为 0.25、γ 为 2，Dropout 为 0.05。STCR 与 MTL 用训练侧 MinMax 缩放并裁剪到训练范围，堆叠采用训练侧标准化。堆叠在每个内部训练折内独立选择 13 项特征，并拟合预处理器，最终基模型在全部外层训练数据上重训。")
paragraph("这些神经网络使用流级统计向量。STCR 的序列位置对应选定统计量，堆叠网络每条流只有一个时间步。MTL 的工具分支采用三类输出，损失只在隧道样本上计算。这里的时序结构学习的是输入表示中的关系。原始包序列模型需要另行准备逐包或逐 TLS 记录输入。")
paragraph("STCR 原文按互信息阈值筛选后得到 19 项特征，本文在各训练集上固定选取前 19 项并保持原字段顺序。其语义调制采用输入通道上的可学习缩放和偏移。MTL 的任务注意力由各任务训练随机森林的重要性生成，GradNorm 每十个批次更新一次。上述选择都保留在实现中，构成与论文原设置的差异。各模型统一使用 5,000 条训练流且未作大规模超参数搜索，比较结果反映这一学习预算下的表现。")
paragraph("MTL 本地变体直接用随机森林的重要性向量进行静态加权。其批量为 128、GradNorm 系数为 1.5，原文实验说明中的对应参数为 32 和 1.9。本地采用第 50 轮模型，没有复现原文的最佳轮次选择与超参数优化流程。[7] 因此其结果应按两任务适配实验理解。")

heading("5 主实验结果")
rows = []
for model in MODELS:
    seen = subset(experiment="main", model=model, setting="seen", rule="fixed")
    unseen = subset(experiment="main", model=model, setting="unseen", rule="fixed")
    rows.append([NAMES[model], f(mean(seen, "macro_f1")), f(mean(unseen, "macro_f1")),
                 pct(mean(unseen, "tunnel_recall")), pct(mean(unseen, "benign_fpr"))])
table(["方法", "覆盖目标 F1", "留出目标 F1", "留出召回率", "留出误报率"], rows, [1.5, 1.25, 1.25, 1.35, 1.35])
figure("main_comparison.png", "图 1  四家解析器及三组日期等权平均的 Macro-F1  阈值为 0.5")
paragraph(f"在这一评估条件下，{NAMES[best]} 的平均留出解析器 Macro-F1 为 {best_score:.3f}。平均值汇总了来源差异，逐家结果能进一步显示模型在哪些解析器上有较高漏报。完整混淆矩阵与预测分数随实验包提供。")
spread = [f"{NAMES[m]} 为 {statistics.stdev(r['macro_f1'] for r in subset(experiment='main', model=m, setting='unseen', rule='fixed')):.3f}" for m in MODELS]
paragraph("留出设置下，12 个解析器与日期配置之间的 Macro-F1 样本标准差分别为" + "，".join(spread) + "。这些波动主要描述不同测试来源和日期的异质性，不能解释为重复随机训练的标准误差。")
figure("resolver_heatmap.png", "图 2  各目标解析器的留出测试 Macro-F1  每格为三个日期组的平均")
cloud = subset(experiment="main", model="XGBoost", target="Cloudflare", setting="unseen", rule="fixed")
cloud_seen = subset(experiment="main", model="XGBoost", target="Cloudflare", setting="seen", rule="fixed")
paragraph(f"以 Cloudflare 为例，固定阈值下 XGBoost 在留出目标设置中检出 {sum(r['tp'] for r in cloud):,}/{sum(r['test_tunnel'] for r in cloud):,} 条隧道流，训练覆盖该解析器时检出 {sum(r['tp'] for r in cloud_seen):,} 条。这一对照使用匹配的训练样本量和相同的测试集合，支持模型对训练来源敏感的观察。解析器差异同时伴随浏览器、工具及采集条件变化，因此无法从此对照单独确定解析器配置的因果效应。")

heading("6 补充实验")
heading("6.1 验证集选择阈值", 2)
rows = []
for model in MODELS:
    fixed = subset(experiment="main", model=model, setting="unseen", rule="fixed")
    calibrated = subset(experiment="main", model=model, setting="unseen", rule="calibrated")
    rows.append([NAMES[model], pct(mean(fixed, "tunnel_recall")), pct(mean(calibrated, "tunnel_recall")),
                 pct(mean(fixed, "benign_fpr")), pct(mean(calibrated, "benign_fpr"))])
table(["方法", "固定召回率", "选阈值召回率", "固定误报率", "选阈值误报率"], rows, [1.5, 1.25, 1.4, 1.25, 1.3])
paragraph("阈值由其他解析器的验证集确定。其在新来源上的变化同时影响召回和误报，表中两项指标需要结合阅读。验证集的类别比例和采集环境会影响最优阈值，因此本实验的阈值迁移结果可用于评价源侧校准的适用范围。")
heading("6.2 训练规模与随机种子", 2)
figure("learning_curve.png", "图 3  固定测试日期下的训练规模实验  每个训练集两类等量")
rows = []
for model in ["RandomForest", "XGBoost"]:
    values = [mean(subset(experiment="size", model=model, train_per_class=size, rule="fixed"), "macro_f1") for size in (500, 1500, 2500)]
    rows.append([NAMES[model], *map(f, values)])
table(["方法", "1,000 条训练流", "3,000 条训练流", "5,000 条训练流"], rows, [1.6, 1.7, 1.7, 1.7])
paragraph("在这三个训练规模上，两种树模型的留出平均 F1 都未呈现持续上升。这个结果只说明，在固定测试日期及当前抽样规则下，增加同源训练流没有消除来源变化带来的困难。它不能证明更多独立采集数据没有价值，也不构成神经网络的样本量结论。")
for model in ["RandomForest", "XGBoost"]:
    vals = []
    for seed in [42, 73, 101]:
        records = subset(experiment="main" if seed == 73 else "seeds", model=model, seed=seed, setting="unseen", rule="fixed")
        vals.append(mean(records, "macro_f1"))
    paragraph(f"{NAMES[model]} 在训练随机种子 42、73、101 下的留出目标平均 Macro-F1 分别为 {'、'.join(f(v) for v in vals)}。该重复实验只改变训练抽样和模型随机性，测试集合保持固定。神经网络主实验采用一个随机种子，其随机初始化波动仍需在更大计算预算下进一步估计。")
heading("6.3 STCR 模块消融", 2)
ablations = subset(experiment="ablation", rule="fixed")
rows = []
for variant, label in [("STCR", "完整核心架构"), ("STCR_no_modulation", "去掉语义调制"), ("STCR_no_attention", "去掉注意力")]:
    selected = subset(experiment="main", model="STCR", setting="unseen", rule="fixed") if variant == "STCR" else [r for r in ablations if r["model"] == variant]
    if selected:
        rows.append([label, f(mean(selected, "macro_f1")), pct(mean(selected, "tunnel_recall")), pct(mean(selected, "benign_fpr"))])
table(["配置", "留出目标 F1", "隧道召回率", "正常误报率"], rows, [2.15, 1.5, 1.5, 1.55])
paragraph("消融沿用相同日期、训练样本、随机种子和训练轮数，只关闭相应模块。该结果检验模块在当前样本规模与来源变化下的作用。论文在其原始划分中的模块收益，需要通过本地对照重新核验。")
if DATA.get("all_experiments_complete"):
    baseline = mean(subset(experiment="main", model="STCR", setting="unseen", rule="fixed"), "macro_f1")
    changes = []
    for variant, label in [("STCR_no_modulation", "去掉语义调制"), ("STCR_no_attention", "去掉注意力")]:
        value = mean(subset(experiment="ablation", model=variant, rule="fixed"), "macro_f1") - baseline
        changes.append(f"{label}后平均 Macro-F1 {'提高' if value >= 0 else '降低'} {abs(value):.3f}")
    paragraph("与完整核心架构相比，" + "，".join(changes) + "。模块是否有稳定收益，仍需要在更多训练种子与采集批次上核验。本次单种子结果只描述这一受控实验条件。")
heading("6.4 留出隧道工具", 2)
rows = []
for tool in ["iodine", "dnscat2", "dns2tcp"]:
    records = subset(experiment="withhold-" + tool, rule="fixed")
    rows.append([tool, len(records), f(mean(records, "macro_f1")), pct(mean(records, "tunnel_recall")), pct(mean(records, "benign_fpr"))])
table(["留出的工具", "测试配置数", "Macro-F1", "召回率", "误报率"], rows, [1.65, 1.15, 1.3, 1.3, 1.3])
paragraph("这项诊断使用 XGBoost，在训练和验证阶段排除相应工具，测试保留目标解析器上的正常流与被留出工具的流量。原数据的测试日期通常对应单个工具，最终每种工具各有四个解析器配置。工具种类与采集日期存在关联，结果体现这两种变化共同作用下的识别表现。")
unknown_dns = subset(experiment="withhold-dns2tcp", rule="fixed")
paragraph(f"其中，留出 dns2tcp 时的平均召回率为 {pct(mean(unknown_dns, 'tunnel_recall'))}，低于另外两个留出工具条件。该结果提示，应分别检查不同工具来源，避免用一个总体高分掩盖局部漏报。这里训练仍包含目标解析器的其他工具和正常流，因此其含义与完全留出解析器的主实验不同。")

heading("7 外部来源验证")
figure("external_validation.png", "图 4  外部测试的隧道检出率与正常误报率  阈值为 0.5")
rows = []
for model in MODELS:
    records = [r for r in DATA["external"] if r["model"] == model and r["threshold_rule"] == "fixed"]
    calibrated = [r for r in DATA["external"] if r["model"] == model and r["threshold_rule"] == "calibrated"]
    rows.append([NAMES[model], pct(mean(records, "hkd_recall")), pct(mean(records, "dnssb_fpr")),
                 pct(mean(calibrated, "hkd_recall")), pct(mean(calibrated, "dnssb_fpr"))])
table(["方法", "HKD 固定召回", "DNS.SB 固定误报", "HKD 选阈值召回", "DNS.SB 选阈值误报"], rows, [1.4, 1.3, 1.35, 1.35, 1.3])
overlap = json.loads((REPRO / "study_complete/external_overlap_audit.json").read_text())
paragraph(f"HKD 向量与 CIRA 在六位小数指纹下发现 {overlap['overlap_with_cira_at_six_decimals']} 条重叠，最终评估 {overlap['hkd_evaluated']:,} 条隧道向量。DNS.SB 使用 {overlap['dnssb_evaluated']} 条正常流。对每个方法，使用 12 个训练覆盖目标解析器的已拟合模型分别预测外部集合，表中为 12 个结果的平均。模型与阈值均在 CIRA 训练侧确定。")
paragraph("两个外部集合的来源、类别和采集环境不同。因此 HKD 用于观察另一采集来源的隧道检出，DNS.SB 用于观察新解析器正常流的误报。两种数据的重复预测仅用于观察源模型变化，201 条 DNS.SB 流与 5,258 条 HKD 向量仍是固定的测试集合。")
ext_fixed = {m: [r for r in DATA["external"] if r["model"] == m and r["threshold_rule"] == "fixed"] for m in MODELS}
paragraph(f"固定阈值下，XGBoost 在 HKD 上的平均检出率为 {pct(mean(ext_fixed['XGBoost'], 'hkd_recall'))}，STCR 重实现为 {pct(mean(ext_fixed['STCR'], 'hkd_recall'))}，MTL 两任务为 {pct(mean(ext_fixed['MTL'], 'hkd_recall'))}。MTL 在 DNS.SB 上同时有 {pct(mean(ext_fixed['MTL'], 'dnssb_fpr'))} 的平均误报率。这种结果表明，较高的外部检出率可能伴随更高误报，主数据上的方法排序也不能直接迁移到这些外部集合。")
paragraph("随机森林和 XGBoost 在这 201 条 DNS.SB 正常流上未产生误报。该观测尚不足以证明真实误报率为零，尤其这些流来自同一抓包前段，存在相关性。外部检出率的差异也混合了采集环境、工具实现和特征提取来源变化，不能单独归因于解析器。")

from sequence_report_section import add_sequence_section
add_sequence_section(globals())

heading("9 研究发现与局限")
paragraph("第一，数据规模扩展使得逐解析器、逐采集日评估成为可能。主数据原始约 26.9 万条，外部 HKD 经审计从约 10.5 万条降为 5,258 种统计向量。采集批次和重复关系应与流条数共同报告，才能判断证据覆盖范围。")
paragraph("第二，训练来源和阈值会影响模型排名及误报、漏报的平衡。按日期隔离与等量替换训练样本，让不同方法可以在相同测试集合上比较。外部结果又说明，新隧道采集来源与新正常来源带来的变化应单独测量。")
paragraph("第三，三类论文架构已完成受控重实现，但本实验调整了原论文的样本规模、划分、部分结构细节与任务范围。普通 CPU 上训练的 5,000 条平衡样本覆盖了部分主数据。统计特征主实验神经网络单一种子、少量正常采集日、流之间的相关性、历史数据环境和统计特征碰撞清理，都限制了结论的推广。")
paragraph("当前成果可支持课程报告中的方法比较、数据偏差分析和复现讨论。进一步评价部署效果需要增加独立采集批次，补足同一新解析器的成对正常与隧道标签，扩大训练规模并重复神经网络种子。TGM 增补已执行三个随机种子，但仅覆盖 HKD 三种工具和一个实验服务器；AdaDoHTool 仍缺少可核实的完整方法与跨解析器序列数据。自建原型的高分不能替代其未知解析器实验。现有 DNS.SB 正常抓包仍可用于进一步构建二分类序列测试。")
paragraph("因此，对数据是否足够的回答应区分用途。现有数据已支持本文固定学习预算下的课程比较，但独立来源与正常流采集批次仍不足以支撑部署级结论。继续扩充时，应优先获得不同日期、同一解析器上成对的正常和隧道采集，而单纯增加重复记录只能增加表面条数。")

heading("10 团队安排与复现交付")
paragraph("按照小组既定安排，A 负责背景调研、参考文献、材料整理和报告撰写，B 负责展示材料与汇报，C 负责实验和绘图。本文提供的脚本、结果、图表和报告作为共同验收材料。实际人工投入时数与成员贡献应由团队根据工作记录确认。")
paragraph(f"本次主比较完成 {DATA['verified_main_fits']} 组模型配置，连同补充实验共核验 {DATA['verified_fits']} 组配置记录。逐流预测重新计算的混淆矩阵与保存指标一致，训练、验证和测试的索引与日期隔离检查通过。外部统计表、数据来源审计和四张原实验结果图随实验包提供。本次另完成并核验 56 组序列配置，共保留 332 组配置记录。新增结果保存 44 个神经网络检查点，并已重新加载核对预测。配置数量不能当作独立采集批次。")
paragraph("训练规模实验的 5,000 条端点与主实验中树模型的留出设置相同，保留为曲线端点的重复运行记录。配置记录数量反映执行和核验工作量，独立证据的规模仍应按数据来源、采集批次和去重后的测试流来判断。")
paragraph("实验包保留 run_study.py、paper_models.py、evaluate_extensions.py 和 summarize_study.py 等入口。主实验重新训练并保存各配置的结果与预测，扩展入口执行外部测试和留出工具测试，汇总入口核对记录并生成表格与图。README 给出依赖版本、命令、输入路径及数据指纹。")
manifest = json.loads((REPRO / "study_complete/manifest.json").read_text())
paragraph(f"运行环境为 Python {manifest['python']}、PyTorch {manifest['torch']}、scikit-learn {manifest['sklearn']}、XGBoost {manifest['xgboost']}，平台为 ARM64 CPU。每个训练进程使用两个 PyTorch 线程。计算库共存需要设置 KMP_DUPLICATE_LIB_OK=TRUE 与 OMP_NUM_THREADS=1。卷积实现经过输出与梯度等价核验。并行运行时的墙钟耗时受资源共享影响，报告中的方法比较以识别指标为主。")

heading("参考文献")
references = [
    "[1] Canadian Institute for Cybersecurity. CIRA-CIC-DoHBrw-2020 数据说明. https://www.unb.ca/cic/datasets/dohbrw-2020.html",
    "[2] Peter Friedrich. CIRA-CIC-DoHBrw-2020 CSV 公开镜像. Kaggle. https://www.kaggle.com/datasets/peterfriedrich1/dns-test-traffic-dohbrw2020",
    "[3] MontazeriShatoori M, Davidson L, Kaur G, Lashkari A H. Detection of DoH Tunnels using Time-series Classification of Encrypted Traffic. IEEE, 2020. https://doi.org/10.1109/DASC-PICom-CBDCom-CyberSciTech49142.2020.00026",
    "[4] Chen J, Liu D, Jin X, et al. Traffic analysis for secure communication: robust DoH tunnel detection via temporal convolutional network with semantic modulation and ReLU attention. Journal on Wireless Communications and Networking, 2026, 30. https://doi.org/10.1186/s13638-026-02577-x",
    "[5] Abrahim H, Hou W, Zhuang Y, Rahman H U. Enhancing intrusion detection in encrypted DoH traffic through a robust ensemble learning framework. PLOS ONE, 2026, 21(4), e0345880. https://doi.org/10.1371/journal.pone.0345880",
    "[6] Abrahim H. Stacked-ensemble-meta-learning-IDS-for-DoH-network-traffic 作者代码与预处理数据. https://github.com/soreettihussein/Stacked-ensemble-meta-learning-IDS-for-DoH-network-traffic. 版本指纹见外部数据审计。",
    "[7] Jung W K, Kwak B I. MTL-DoHTA: Multi-Task Learning-Based DNS over HTTPS Traffic Analysis for Enhanced Network Security. Sensors, 2025, 25(4), 993. https://doi.org/10.3390/s25040993",
    "[8] Jeřábek K, Hynek K, Čejka T, Ryšavý O. Collection of datasets with DNS over HTTPS traffic. Data in Brief, 2022, 43, 108310. https://doi.org/10.1016/j.dib.2022.108310",
    "[9] Jeřábek K, Hynek K, Čejka T, Ryšavý O. DoH-Gen-C-DDD. Zenodo, 2022. https://zenodo.org/records/5957677",
    "[10] Mitsuhashi R, Jin Y, Iida K, Shinagawa T, Takai Y. Malicious DNS Tunnel Tool Recognition Using Persistent DoH Traffic Analysis. IEEE TNSM, 2023, 20, 2086–2095. https://doi.org/10.1109/TNSM.2022.3215681",
    "[11] DoH-Tunnel-Traffic-HKD 作者数据说明. https://github.com/doh-traffic-dataset/DoH-Tunnel-Traffic-HKD",
    "[12] Yi Y, Hu X, Miao Y, et al. AdaDoHTool: A test-time adaptive framework for identifying DoH tunneling tools with unknown resolvers. Computer Networks, 2026, 112645. https://doi.org/10.1016/j.comnet.2026.112645",
    "[13] Li Y, Liu Q, Shen L, et al. TGM: A fine-grained classification method for DoH tunneling tools based on Transformer-GRU-MLP. Electronic Research Archive, 2026, 34(1), 173–195. https://doi.org/10.3934/era.2026009",
    "[14] Sa’ad U, Lakew D S, Dao N N, Cho S. HERALD: Hybrid Ensemble Approach for Robust Anomaly Detection in encrypted DNS traffic. Journal of Network and Computer Applications, 2025, 244, 104342. https://doi.org/10.1016/j.jnca.2025.104342",
    "[15] Cajaraville-Aboy D, Moure-Garrido M, Beis-Penedo C, et al. CO-DEFEND: Continuous decentralized federated learning for secure DoH-based threat detection. Computer Networks, 2026, 276, 111961. https://doi.org/10.1016/j.comnet.2025.111961",
    "[17] Hokkaido University. DoH-Tunnel-Traffic-HKD 原始抓包数据. https://eprints.lib.hokudai.ac.jp/repo/huscap/all/88092/",
    "[16] Lashkari A H. DoHlyzer. https://github.com/ahlashkari/DoHlyzer. 本次提取源码版本与各文件 SHA256 见外部数据审计。",
]
references.sort(key=lambda text: int(re.match(r"\[(\d+)\]", text).group(1)))
for text in references:
    p = doc.add_paragraph()
    position = 0
    for match in re.finditer(r"https?://[^\s]+", text):
        p.add_run(text[position:match.start()])
        url = match.group().rstrip(".")
        link = OxmlElement("w:hyperlink")
        link.set(qn("r:id"), p.part.relate_to(url, RELATIONSHIP_TYPE.HYPERLINK, is_external=True))
        run = OxmlElement("w:r")
        props = OxmlElement("w:rPr")
        font = OxmlElement("w:rFonts")
        font.set(qn("w:ascii"), "Times New Roman"); font.set(qn("w:hAnsi"), "Times New Roman")
        props.append(font)
        size = OxmlElement("w:sz"); size.set(qn("w:val"), "19"); props.append(size)
        color = OxmlElement("w:color"); color.set(qn("w:val"), "1F4E79"); props.append(color)
        run.append(props)
        content = OxmlElement("w:t"); content.text = url; run.append(content)
        link.append(run); p._p.append(link)
        if match.group().endswith("."): p.add_run(".")
        position = match.end()
    p.add_run(text[position:])
    for run in p.runs: run_font(run, 9.5)
    p.paragraph_format.line_spacing = Pt(13)
    p.paragraph_format.keep_together = True
doc.core_properties.title = "DoH 隧道检测与工具识别复现实验"
doc.core_properties.author = "课程小组 A B C"
doc.core_properties.subject = "网络空间安全课程研究报告"
OUT.mkdir(parents=True, exist_ok=True)
path = OUT / "DoH课程研究报告_序列实验增补版.docx"
doc.save(path)
print(path)
