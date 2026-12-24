from __future__ import annotations
import json, shutil
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CATALOG = ROOT / 'catalog.json'
EVIDENCE = ROOT / 'research' / 'reference_evidence.jsonl'
STAMP = datetime.now().strftime('%Y%m%d-%H%M%S')
BACKUP = ROOT / 'backups' / f'references-before-{STAMP}'
BACKUP.mkdir(parents=True, exist_ok=True)
shutil.copy2(CATALOG, BACKUP / 'catalog.json')
if EVIDENCE.exists():
    shutil.copy2(EVIDENCE, BACKUP / 'reference_evidence.jsonl')

data = json.loads(CATALOG.read_text(encoding='utf-8'))
by_id = {x['id']: x for x in data}

# The source row has no definition or reference. The cited textbook supports the
# related predicate-read/phantom-phenomenon mechanism, so the wording explicitly
# preserves the need for expert confirmation of this label.
phantom_ref = (
    'A. Silberschatz, H. Korth, S. Sudarshan. Database System Concepts, 7th ed. '
    '作者配套课件，第18章 “Concurrency Control”，PDF 第32–36页（predicate read、'
    'phantom phenomenon及防止幻影的索引/next-key locking机制；原词条无定义，术语标签仍需专家核对）. '
    'https://www.db-book.com/slides-dir/PDF-dir/ch18.pdf#page=32'
)
by_id[645]['references'] = phantom_ref

std36073_ids = [1293,1294,1295,1296,1304,1314,1317,1345,1350,1352]
std36344_ids = [1309,1311,1316,1319,1320,1343]
status36073 = (
    '版本核验（国家标准全文公开平台，检索日期 2026-12-24）：GB/T 36073-2018 已废止，'
    '替代标准 GB/T 36073-2025 已于 2026-07-01 实施。此处保留 2018 版作为原始出处，'
    '实际采用时应优先核对 2025 版。https://openstd.samr.gov.cn/bzgk/std/newGbInfo?hcno=22559F9C7BF9EAC6A3927223FE33CE20'
)
status36344 = (
    '版本核验（国家标准全文公开平台，检索日期 2026-12-24）：GB/T 36344-2018 目前仍为现行版本，'
    'GB/T 36344-2026 已发布，将于 2027-05-01 实施。此处保留 2018 版作为当前依据，'
    '并提示新版本生效后切换。https://openstd.samr.gov.cn/bzgk/std/newGbInfo?hcno=8B8C739127B870353053B562260B82A1'
)
for i in std36073_ids:
    x = by_id[i]
    if status36073 not in x['references']:
        x['references'] += '\n' + status36073
for i in std36344_ids:
    x = by_id[i]
    if status36344 not in x['references']:
        x['references'] += '\n' + status36344

# Encode the parenthesized Microsoft URL so it remains a complete URL in plain text.
for x in data:
    x['references'] = x['references'].replace(
        'https://learn.microsoft.com/en-us/previous-versions/iis/6.0-sdk/ms524929(v=vs.90)',
        'https://learn.microsoft.com/en-us/previous-versions/iis/6.0-sdk/ms524929%28v=vs.90%29'
    )

CATALOG.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')

# Append auditable evidence for the previously empty item. Existing evidence rows
# are left intact and duplicate term IDs are avoided on reruns.
existing = []
if EVIDENCE.exists():
    existing = [line for line in EVIDENCE.read_text(encoding='utf-8').splitlines() if line.strip()]
ids = {json.loads(line)['term_id'] for line in existing}
if 645 not in ids:
    row = {
        'term_id': 645,
        'term': by_id[645]['name'],
        'citation': phantom_ref,
        'evidence': 'Database System Concepts 第18章将 predicate read（按谓词扫描关系）与 phantom phenomenon 联系起来，并说明索引锁和 next-key locking 防止该并发现象。原词条没有定义，不能据此断言“phantom predicate”是该机制的规范英文名。',
        'source_quality': '数据库系统教材作者公开课件，直接说明 predicate read、phantom phenomenon 与防止机制',
        'verified_at': '2026-12-24',
        'source_url': 'https://www.db-book.com/slides-dir/PDF-dir/ch18.pdf',
        'locator': 'PDF 第32–36页',
        'scope': '相关机制，术语标签待专家确认',
        'english': by_id[645]['english'],
    }
    existing.append(json.dumps(row, ensure_ascii=False))
    EVIDENCE.write_text('\n'.join(existing) + '\n', encoding='utf-8')

# Version audit for hand-off and future maintenance.
report = ROOT / 'research' / 'standard_version_audit_20261224.md'
report.write_text('''# 参考文献版本核验（2026-12-24）\n\n来源为国家标准全文公开平台，检索日期为 2026-12-24。词条中保留原引用，同时在参考文献末尾增加版本提示。\n\n| 标准 | 平台状态 | 处理 | 受影响词条数 |\n|---|---|---|---:|\n| GB/T 36073-2018 数据管理能力成熟度评估模型 | 已废止。GB/T 36073-2025 已于 2026-07-01 实施 | 保留 2018 版历史出处，提示采用 2025 版 | 10 |\n| GB/T 36344-2018 信息技术 数据质量评价指标 | 目前现行。GB/T 36344-2026 已发布，将于 2027-05-01 实施 | 当前继续引用 2018 版，提示生效后切换 | 6 |\n\n官方详情链接\n\n- GB/T 36073-2025: https://openstd.samr.gov.cn/bzgk/std/newGbInfo?hcno=22559F9C7BF9EAC6A3927223FE33CE20\n- GB/T 36344-2026: https://openstd.samr.gov.cn/bzgk/std/newGbInfo?hcno=8B8C739127B870353053B562260B82A1\n\n## 说明\n\n“已废止”只表示标准状态，原版本仍可作为历史出处。即将实施的 2026 版在 2027-05-01 前不替代当前依据。国家标准状态后续发生变化时，应重新核验并更新词条。\n''', encoding='utf-8')
print('updated catalog', len(data), 'backup', BACKUP)
print('phantom reference', by_id[645]['references'])
