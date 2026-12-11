"""Package the frozen binary study and verified sequence extension."""
import hashlib
import json
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / 'outputs/doh_sequence'
OLD = ROOT / 'outputs/doh_final/DoH课程研究_数据代码与全部结果.zip'
DEST = OUT / 'DoH课程研究_更新实验包.zip'

readme = '''DoH 课程研究更新交付包（2026-12-01）

先读根目录的《DoH课程研究报告_序列实验增补版.docx》。这是当前 15 页报告，已整合原二分类研究和新序列实验。

目录说明
doh_course_study/：原 276 组二分类配置的数据、代码与结果，逐文件原样保留。里面的旧报告和速读文件是历史版本；TGM/AdaDoHTool 状态以根目录新报告为准。
sequence_study/：本次新增的 56 组序列配置、数据、44 个神经网络模型、预测、图表及复跑说明。请先读其中 README.txt。
新增实验汇报要点.txt：适合 A/B/C 分工使用的结果解释和答辩问题。
package_manifest.json：所有随包文件的 SHA256，可用于核查材料完整性。该清单自身不列入自己的哈希表。

复现状态必须准确表述
TGM 已完成核心架构的 HKD 三工具适配实验，未完成论文原数据六分类的严格复现。
AdaDoHTool 原论文完整复现仍未完成；当前结果来自基于公开结构的自建 TLS-CNN/KNN 原型，损失和部分更新细节是本地选择，不能冒充原论文方法。

新增数据为同一实验服务器的 1,333 条 TCP 连接，不是新增解析器，也不是 1,333 次独立采集。原始 HKD ZIP（509 MB）未重复放进包内；来源链接、摘要和提取脚本在 sequence_study 中。训练重跑可直接使用已提取数据，无需重新下载 PCAP。

原二分类与新工具分类的任务、测试集不同，不能把两部分的 F1 排成同一排行榜。共 332 组配置是执行记录数量，不是独立样本数。
'''

files = {}


def add(archive, name, data):
    assert not name.startswith('/') and '..' not in Path(name).parts
    assert name not in files
    archive.writestr(name, data)
    files[name] = {'bytes': len(data), 'sha256': hashlib.sha256(data).hexdigest()}


with ZipFile(DEST, 'w', ZIP_DEFLATED, compresslevel=5) as archive:
    with ZipFile(OLD) as old:
        assert sum(n.endswith('/result.json') for n in old.namelist()) == 276
        for info in old.infolist():
            if not info.is_dir():
                add(archive, info.filename, old.read(info))
    for directory in ('code', 'data', 'results', 'tables', 'figures'):
        for path in sorted((OUT / directory).rglob('*')):
            if path.is_file() and '__pycache__' not in path.parts and path.suffix != '.pyc':
                add(archive, 'sequence_study/' + path.relative_to(OUT).as_posix(), path.read_bytes())
    for name in ('README.txt', 'requirements.txt'):
        add(archive, 'sequence_study/' + name, (OUT / name).read_bytes())
    for name in ('DoH课程研究报告_序列实验增补版.docx', '新增实验汇报要点.txt'):
        add(archive, name, (OUT / name).read_bytes())
    add(archive, 'README.txt', readme.encode('utf-8'))
    assert sum(n.startswith('sequence_study/results/') and n.endswith('/result.json') for n in files) == 56
    assert sum(n.startswith('sequence_study/results/') and n.endswith('/weights.pt') for n in files) == 44
    manifest = {'date': '2026-12-01', 'binary_configurations': 276, 'sequence_configurations': 56,
                'total_configuration_records': 332, 'sequence_neural_checkpoints': 44,
                'latest_report_pages': 15, 'TGM_original_six_class_replication': False,
                'TGM_HKD_three_class_core_reimplementation': True,
                'AdaDoHTool_full_replication': False,
                'AdaPublic_status': 'Self-built public-structure-inspired prototype; not original paper method',
                'original_bundle_sha256': hashlib.sha256(OLD.read_bytes()).hexdigest(), 'files': files}
    data = json.dumps(manifest, ensure_ascii=False, indent=2).encode('utf-8')
    archive.writestr('package_manifest.json', data)
    (OUT / 'package_manifest.json').write_bytes(data)

with ZipFile(DEST) as archive:
    assert archive.testzip() is None
    for name, metadata in files.items():
        data = archive.read(name)
        assert len(data) == metadata['bytes']
        assert hashlib.sha256(data).hexdigest() == metadata['sha256'], name
    file_count = len(archive.namelist())

verification = {'zip': DEST.name, 'bytes': DEST.stat().st_size,
                'sha256': hashlib.sha256(DEST.read_bytes()).hexdigest(), 'files': file_count,
                'CRC_and_all_payload_SHA256_verified': True,
                'configurations': 332, 'AdaDoHTool_full_replication': False}
(OUT / 'package_verification.json').write_text(json.dumps(verification, ensure_ascii=False, indent=2))
print(json.dumps(verification, ensure_ascii=False, indent=2))
