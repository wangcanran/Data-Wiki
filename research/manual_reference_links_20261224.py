from __future__ import annotations
import json, shutil
from datetime import datetime
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
CATALOG=ROOT/'catalog.json'
BACKUP=ROOT/'backups'/f'manual-reference-links-before-{datetime.now():%Y%m%d-%H%M%S}'
BACKUP.mkdir(parents=True,exist_ok=True); shutil.copy2(CATALOG,BACKUP/'catalog.json')
D=json.loads(CATALOG.read_text(encoding='utf-8'))
LINKS={
  1325:[('高等教育出版社图书页（ISBN 978-7-04-065197-3）','https://www.hep.com.cn/book/show/eacba84a-e829-4072-b9bb-c7785aaec0f1')],
  1332:[('论文 DOI 链接','https://doi.org/10.1186/s40537-019-0197-0')],
  1340:[('国家数据局公开文件','https://www.nda.gov.cn/sjj/zwgk/zcfb/1122/20241122164142182915964_pc.html')],
  1359:[('财政部会计司正式通知','http://kjs.mof.gov.cn/zhengcefabu/202308/t20230821_3903354.htm')],
}
city='https://www.nda.gov.cn/sjj/zwgk/zcfb/0830/20240830175752608663956_pc.html'
terms_notice='https://www.nda.gov.cn/sjj/zwgk/tzgg/0407/20260407213420895658136_pc.html'
public_impl='https://www.nda.gov.cn/sjj/zwgk/zcfb/0120/20250120171914419632974_pc.html'
public_reg='https://www.nda.gov.cn/sjj/zwgk/zcfb/0120/20250120171724221513877_pc.html'
iso25012='https://www.iso.org/standard/35736.html'
nist_dataset='https://csrc.nist.gov/glossary/term/dataset'
nist_ml='https://csrc.nist.gov/glossary/term/machine_learning'
nist_llm='https://csrc.nist.gov/glossary/term/large_language_model'
nist_pii='https://csrc.nist.gov/glossary/term/personally_identifiable_information'
nist_raw='https://csrc.nist.gov/glossary/term/raw_data'
nist_rest='https://csrc.nist.gov/glossary/term/data_at_rest'
nist_transit='https://csrc.nist.gov/glossary/term/data_in_transit'
nist_tee='https://csrc.nist.gov/glossary/term/trusted_execution_environment'
nist_deid='https://csrc.nist.gov/pubs/sp/800/188/final'
w3c_rdf='https://www.w3.org/TR/rdf11-concepts/'
w3c_vc='https://www.w3.org/TR/vc-data-model-2.0/'
for i in [1566,1568,1571,1572,1573,1666,1667]: LINKS.setdefault(i,[]).append(('国家数据局城市全域数字化转型指导意见',city))
for i in [1575,1576,1577,1578,1579,1677]: LINKS.setdefault(i,[]).append(('ISO/IEC 25012 数据质量模型',iso25012))
for i in [1582,1599,1603,1605,1606,1618,1622,1623,1624,1634,1635,1636,1671,1672,1674,1675,1676,1677]: LINKS.setdefault(i,[]).append(('国家数据局公开征求意见通知（含标准文本）',terms_notice))
for i in [1598,1645,1646]: LINKS.setdefault(i,[]).extend([('国家数据局公共数据资源登记政策',public_reg),('国家数据局公共数据资源授权运营政策',public_impl)])
for i in [1610,1611]: LINKS.setdefault(i,[]).append(('国家数据局公开征求意见通知（含数据基础设施和数据产品标准文本）',terms_notice))
for i in [1602,1603]: LINKS.setdefault(i,[]).append(('NIST 个人可识别信息术语表',nist_pii))
for i in [1604]: LINKS.setdefault(i,[]).append(('NIST raw data glossary',nist_raw))
for i in [1605]: LINKS.setdefault(i,[]).append(('NIST data in transit glossary',nist_transit))
for i in [1606]: LINKS.setdefault(i,[]).append(('NIST data at rest glossary',nist_rest))
for i in [1611]: LINKS.setdefault(i,[]).append(('NIST dataset glossary',nist_dataset))
for i in [1634]: LINKS.setdefault(i,[]).append(('NIST machine learning glossary',nist_ml))
for i in [1635]: LINKS.setdefault(i,[]).append(('W3C RDF 1.1 Concepts',w3c_rdf))
for i in [1636]: LINKS.setdefault(i,[]).append(('NIST large language model glossary',nist_llm))
for i in [1671]: LINKS.setdefault(i,[]).append(('NIST trusted execution environment glossary',nist_tee))
for i in [1623,1624,1674,1675,1676]: LINKS.setdefault(i,[]).append(('NIST SP 800-188 去标识化指南',nist_deid))
for i in [1672]: LINKS.setdefault(i,[]).append(('W3C Verifiable Credentials Data Model',w3c_vc))
added=[]; by={x['id']:x for x in D}
for tid, rows in LINKS.items():
    x=by[tid]; refs=x.get('references','')
    for label,url in rows:
        if url not in refs:
            refs += f'\n补充公开来源（{label}）：{url}'
            added.append({'term_id':tid,'term':x['name'],'url':url,'label':label})
    x['references']=refs
CATALOG.write_text(json.dumps(D,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
(ROOT/'research'/'manual_reference_links_20261224.json').write_text(json.dumps({'added_count':len(added),'added':added},ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print('added',len(added),'backup',BACKUP)
