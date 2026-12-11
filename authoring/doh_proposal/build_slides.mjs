import fs from 'node:fs/promises';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { Presentation, PresentationFile } from '@oai/artifact-tool';

const build=path.dirname(fileURLToPath(import.meta.url));
const root=path.resolve(build,'../..');
const out=path.join(root,'outputs/doh_proposal');
const qa=path.join(build,'slide_qa');
await fs.mkdir(qa,{recursive:true});
const scripts=JSON.parse(await fs.readFile(path.join(build,'talk_scripts.json'),'utf8'));
const refs=JSON.parse(await fs.readFile(path.join(build,'references.json'),'utf8'));
const urls=Object.fromEntries(refs.map(r=>[r[0],r[2]]));
const SKILL='/Users/ever727/.codex/plugins/cache/openai-primary-runtime/presentations/26.1026.10807/skills/presentations';
const PY='/Users/ever727/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3';
const font='Heiti SC';
const C={blue:'#07517A',ink:'#122C3D',muted:'#526774',light:'#EAF1F5',line:'#CEDAE1'};
const p=Presentation.create({slideSize:{width:1280,height:720}});

function text(s,txt,x,y,w,h,size=30,color=C.ink,bold=false){
 const sh=s.shapes.add({geometry:'textbox',position:{left:x,top:y,width:w,height:h},fill:'none',line:{fill:'none',width:0}});
 sh.text=txt;sh.text.style={typeface:font,fontSize:size,color,bold,verticalAlignment:'middle',wrap:true};return sh;
}
function slide(title,num,backup=false){
 const s=p.slides.add();s.background.fill='#FFFFFF';
 text(s,title,64,43,1150,65,43,C.blue,true);
 text(s,backup?'问答备用':'期中开题',64,665,350,25,18,C.muted);
 text(s,String(num).padStart(2,'0'),1150,661,65,30,20,C.muted);
 return s;
}
function note(s,txt,refIds=[]){s.speakerNotes.text=txt+'\n\n来源\n'+refIds.map(id=>`[${id}] ${urls[id]}`).join('\n');}
function table(s,values,x,y,w,h,widths,size=27){
 const t=s.tables.add({rows:values.length,columns:values[0].length,left:x,top:y,width:w,height:h,columnWidths:widths,values});
 t.borders.assign({fill:C.line,width:1,style:'solid'});
 for(let r=0;r<values.length;r++)for(let c=0;c<values[0].length;c++){
  const ce=t.getCell(r,c);ce.fill=r===0?C.blue:(r%2===0?'#F3F7F9':'#FFFFFF');
  ce.text.style={typeface:font,fontSize:size,color:r===0?'#FFFFFF':C.ink,bold:r===0};
 }
 t.cells.block({row:0,column:0,rowCount:values.length,columnCount:values[0].length}).assign({margins:{top:13,bottom:13,left:18,right:18},anchor:'center'});
 return t;
}

// 1 主汇报 15秒
{
 const s=p.slides.add();s.background.fill='#FFFFFF';
 text(s,'网络空间安全课程期中开题',70,65,1120,42,24,C.muted);
 text(s,'DoH 隧道检测方法调研\n与基线复现',70,155,1120,180,58,C.blue,true);
 text(s,'数据划分方式对检测结果的影响',73,382,1090,65,34,C.ink);
 text(s,'A  文献与报告     B  PPT与汇报     C  实验与绘图',73,535,1120,45,25,C.muted);
 text(s,'2026年11月9日',73,606,650,38,25,C.muted);
 note(s,'建议用时15秒\n'+scripts[0]);
}
// 2 背景 意义 40秒
{
 const s=slide('研究背景与问题意义',2);
 text(s,'加密后的通信仍有可观察的统计特征',65,139,1130,60,33,C.ink,true);
 text(s,'正常查询\n浏览器通过 DoH 查询域名',65,233,540,110,30,C.ink);
 text(s,'隧道通信\n借 DNS 查询通道承载其他数据',665,233,540,110,30,C.ink);
 text(s,'0.999',65,383,380,100,86,C.blue,true);
 text(s,'原始论文随机森林的 F-score\n正常 DoH 与隧道 DoH 二分类',465,394,740,92,29,C.ink);
 text(s,'本项目关注高分对应的评测条件与适用范围',65,545,1140,60,33,C.ink,true);
 text(s,'0.999 为原论文表 IV 的报告值，本项目实验尚未开展',65,614,1140,30,20,C.muted);
 note(s,'建议用时40秒\n'+scripts[1]+'\n\n实验类别来自采集场景，隧道工具本身不代表现实中的恶意意图。0.999仅对应原文设置，不能直接用于评价本项目或其他任务。',[1,2,3]);
}
// 3 方案 55秒
{
 const s=slide('研究问题与实验方案',3);
 text(s,'训练中未见过的解析器，检测表现是否变化？',65,136,1150,65,34,C.ink,true);
 text(s,'公开 CSV 统计特征与随机森林基线',65,219,1150,48,29,C.muted);
 table(s,[['对照方式','训练来源','测试数据'],['包含目标解析器','全部解析器的开发池','同一目标解析器\n同一批封存样本'],['留出目标解析器','其余解析器的开发池','同一目标解析器\n同一批封存样本']],65,290,1150,245,[305,420,425],27);
 text(s,'控制训练规模与类别比例，按解析器轮换测试',65,557,1150,45,29,C.ink);
 text(s,'评价指标  隧道类 F1、召回率、正常流量误报率',65,611,1150,35,25,C.muted);
 note(s,'建议用时55秒\n'+scripts[2]+'\n\n先从各解析器封存约20%的测试数据。两种训练方式对齐样本量与类别比例，模型仅用统计特征，测试样本不参与调参。跨解析器条件需经实际CSV审计确认。',[2,3,6]);
}
// 4 准备及挑战 35秒
{
 const s=slide('已有准备与关键难点',4);
 text(s,'已有准备',65,143,530,48,33,C.blue,true);
 text(s,'初步文献与资源入口核对\n研究问题与实验流程设计',65,205,1130,93,30,C.ink);
 text(s,'下一步',65,315,530,45,33,C.blue,true);
 text(s,'取得可信 CSV，核验标签和解析器分组，再开展训练',65,371,1150,48,29,C.ink);
 table(s,[['关键难点','对应处理'],['数据与分组是否可靠','核对采集说明、标签和服务器地址'],['模型是否依赖环境线索','排除 IP 与文件名，按重复组划分数据']],65,434,1150,180,[390,760],25);
 text(s,'跨解析器已有相关工作，本项目定位为复现与评测分析',65,628,1150,28,22,C.muted);
 note(s,'建议用时35秒\n'+scripts[3]+'\n\n截至2026年11月5日，数据文件尚未实际获取和审计，模型未训练。不得将公开文献结果写成我们已经完成的实验。',[3,4,6]);
}
// 5 分工计划 35秒
{
 const s=slide('团队分工与时间安排',5);
 table(s,[['成员','主要职责'],['A','背景调研、参考文献、材料整理与报告撰写'],['B','PPT 制作、讲稿与汇报'],['C','数据审计、模型实验与结果绘图']],65,145,1150,240,[130,1020],28);
 text(s,'11月9日',65,422,240,42,30,C.blue,true);
 text(s,'开题展示与方案修订',650,422,550,42,29,C.ink);
 text(s,'11月10日至12月6日',65,479,560,42,28,C.blue,true);
 text(s,'四周完成核心实验',650,479,550,42,29,C.ink);
 text(s,'12月7日以后',65,536,520,42,29,C.blue,true);
 text(s,'报告整理与期末展示准备',650,536,550,42,29,C.ink);
 text(s,'预期交付  可复查的实验流程、逐组结果与适用范围说明',65,610,1140,38,27,C.ink,true);
 note(s,'建议用时35秒\n'+scripts[4]+'\n\n核心实验结束后预留两周整理。期末具体批次依课件为12月21日或28日，10分钟展示及2分钟问答。');
}
// 6 备用评测边界
{
 const s=slide('数据与评测边界',6,true);
 table(s,[['问题','执行原则'],['检测对象','正常 DoH 与实验工具生成的 DoH 隧道'],['输入特征','发送接收字节数、包长统计与时间统计'],['排除字段','标签、IP、来源文件名和绝对时间戳'],['样本划分','重复记录不跨训练测试，封存目标测试池'],['解释范围','离线整流评估，实时检测能力需另做实验']],65,151,1150,395,[270,880],27);
 text(s,'分组不可靠时调整为可信数据上的特征与数据规模分析',65,589,1140,48,28,C.ink,true);
 note(s,'本页仅供问答。数据可得性和分组可信度是后续第一项检查。整流统计量包含完整通信的信息，模型推理时间不能当作攻击发现时间。',[2,3,7]);
}
// 7 备用文献
{
 const s=slide('核心参考工作',7,true);
 table(s,[['工作','任务或主题','本项目用途'],['原始论文 2020','DoH 检测与隧道二分类','复现统计特征基线'],['对比研究 2024','7种 DoH 检测方案比较','学习统一评测设计'],['Rosetta 2023','不同网络环境的 TLS 分类','理解环境变化影响'],['AdaDoHTool 2026','未知解析器的隧道工具识别','确认相关研究与任务差异']],65,146,1150,373,[300,440,410],26);
 text(s,'不同检测任务和数据设置下的分数不能直接排名',65,558,1150,52,31,C.ink,true);
 text(s,'完整题名、出版信息与链接见演讲者备注及详细报告',65,619,1150,30,22,C.muted);
 note(s,'本页仅供问答。\n'+refs.filter(r=>['2','4','5','6'].includes(r[0])).map(r=>`[${r[0]}] ${r[1]}\n${r[2]}`).join('\n\n'));
}
// 8 备用问答
{
 const s=slide('提问交流要点',8,true);
 const qs=[['为什么不直接追求更高准确率？','课程工作聚焦可复查的基线和评测条件。'],['创新点是什么？','目前为复现实证分析，新的观察需由实验确认。'],['模型换解析器也很准怎么办？','如实报告稳定性，并检查标识、重复与采集条件。'],['数据分组不能确认怎么办？','及时收缩到可信 CSV 上的特征分析并更新题目。']];
 qs.forEach((r,i)=>{text(s,r[0],65,151+i*117,1140,45,31,C.blue,true);text(s,r[1],65,204+i*117,1140,42,28,C.ink);});
 note(s,'本页仅供问答。更完整问答与对恶意标签、实时检测的解释见详细报告附录二。');
}

const candidate=path.join(build,'candidate.pptx');
await (await PresentationFile.exportPptx(p)).save(candidate);
await fs.writeFile(path.join(build,'deck_structure.json'),JSON.stringify(p.toProto(),null,2));
for(let i=0;i<p.slides.items.length;i++){
 const b=await p.export({slide:p.slides.items[i],format:'png',scale:1.2});
 await fs.writeFile(path.join(qa,`slide-${i+1}.png`),new Uint8Array(await b.arrayBuffer()));
}
const {finalizePresentation}=await import(pathToFileURL(path.join(SKILL,'container_tools/artifact_tool_utils.mjs')).href);
const result=await finalizePresentation({
 workspaceDir:root,candidatePath:candidate,finalPath:path.join(out,'DoH期中开题_展示版.pptx'),
 pythonExecutable:PY,
 integrityValidatorPath:path.join(SKILL,'container_tools/inspect_presentation_package_integrity.py'),
 layoutValidatorPath:path.join(SKILL,'container_tools/inspect_presentation_layout_geometry.py'),
 layoutArgs:['--expected-slide-size-emu','12192000,6858000','--validate-bullet-geometry','--validate-heading-fit',...[3,4,5,6,7].flatMap(n=>['--require-native-table-slide',String(n)])],
 explicitTotalSlideCount:8,requiredNativeTableOwnerSlides:[3,4,5,6,7],requiredNativeChartOwnerSlides:[],
 fontPolicy:{basis:'design',families:[font]},verifyArtifactToolImport:true,
 receiptPath:path.join(build,'presentation.validation.v2.json')
});
console.log(JSON.stringify({final:result,slideCount:p.slides.items.length,renderDir:qa}));
