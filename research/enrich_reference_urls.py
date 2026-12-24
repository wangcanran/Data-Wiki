from __future__ import annotations
import json, re, shutil
from datetime import datetime
from pathlib import Path
import requests
ROOT = Path(__file__).resolve().parents[1]
CATALOG = ROOT / "catalog.json"
RESEARCH = ROOT / "research"
STAMP = datetime.now().strftime("%Y%m%d-%H%M%S")
BACKUP = ROOT / "backups" / f"reference-url-enrichment-before-{STAMP}"
BACKUP.mkdir(parents=True, exist_ok=True)
shutil.copy2(CATALOG, BACKUP / "catalog.json")
data = json.loads(CATALOG.read_text(encoding="utf-8"))
SOURCE_URLS = {
    "DAMA-DMBOK": "https://dama.org/learning-resources/dama-data-management-body-of-knowledge-dmbok/",
    "ISO/IEC 29134:2017": "https://www.iso.org/standard/62289.html",
    "ISO/IEC 27001:2022": "https://www.iso.org/standard/27001.html",
    "ISO/IEC 38505-1:2017": "https://www.iso.org/standard/56639.html",
    "ISO 8000-61:2016": "https://www.iso.org/standard/50798.html",
    "ISO/IEC 25012:2008": "https://www.iso.org/standard/35736.html",
    "ISO/IEC 5259-1:2024": "https://www.iso.org/standard/81230.html",
    "NIST SP 800-53 Rev.5": "https://csrc.nist.gov/pubs/sp/800/53/r5/upd1/final",
    "UNESCO. Recommendation on the Ethics of Artificial Intelligence": "https://unesdoc.unesco.org/ark:/48223/pf0000381137",
    "关于构建数据基础制度更好发挥数据要素作用的意见": "https://www.gov.cn/zhengce/2022-12/19/content_5732695.htm",
    "政府信息公开条例": "https://www.gov.cn/zhengce/content/2019-04/15/content_5382991.htm",
    "FAIR Guiding Principles": "https://doi.org/10.1038/sdata.2016.18",
}
PAPER_URLS = {
    "HoloClean: Holistic Data Repairs with Probabilistic Inference": "https://doi.org/10.14778/3137628.3137631",
    "Truth Discovery with Multiple Conflicting Information Providers on the Web": "https://doi.org/10.1145/1281192.1281309",
    "Resolving Conflicts in Heterogeneous Data by Truth Discovery and Source Reliability Estimation": "https://doi.org/10.1145/2588555.2610509",
    "End-to-End Entity Resolution for Big Data: A Survey": "https://doi.org/10.1145/3418896",
    "Profiling Relational Data: A Survey": "https://doi.org/10.1007/s00778-015-0389-y",
    "Conditional Functional Dependencies for Capturing Data Inconsistencies": "https://doi.org/10.1145/1366102.1366103",
    "Discovering Denial Constraints": "https://doi.org/10.14778/2536258.2536262",
    "Federated Machine Learning: Concept and Applications": "https://doi.org/10.1145/3298981",
    "What is data ethics?": "https://doi.org/10.1098/rsta.2016.0360",
    "How to Sell a Data Set? Pricing Policies for Data Monetization": "https://doi.org/10.2139/ssrn.3333296",
    "Hidden Technical Debt in Machine Learning Systems": "https://papers.nips.cc/paper_files/paper/2015/hash/86df7dcfd896fcaf2674f757a2463eba-Abstract.html",
}
standard_numbers = sorted(set(re.findall(r"GB/T\s+\d{4,5}-\d{4}", "\n".join(x.get("references", "") for x in data))))
# The search URL is stable even when the public platform temporarily rate-limits detail requests.
std_urls = {
    number: "https://openstd.samr.gov.cn/bzgk/std/std_list?p.p1=0&p.p90=circulation_date&p.p91=desc&p.p2=" + requests.utils.quote(number)
    for number in standard_numbers
}
added = []
for item in data:
    refs = item.get("references", "")
    candidates = []
    for key, url in SOURCE_URLS.items():
        if key in refs:
            candidates.append((f"公开来源链接（{key}）：{url}", url))
    for key, url in PAPER_URLS.items():
        if key in refs:
            candidates.append((f"论文 DOI 链接：{url}", url))
    for number, url in std_urls.items():
        if number in refs:
            candidates.append((f"国家标准全文公开平台：{number}，{url}", url))
    for doi in re.findall(r"(?i)(?:DOI\s*:\s*|doi\.org/)(10\.\d{4,9}/[-._;()/:A-Z0-9]+)", refs):
        doi = doi.rstrip(".,;)")
        candidates.append((f"论文 DOI 链接：https://doi.org/{doi}", f"https://doi.org/{doi}"))
    for line, url in candidates:
        if url not in refs:
            refs += "\n" + line
            added.append({"term_id": item["id"], "term": item["name"], "url": url, "line": line})
    item["references"] = refs
CATALOG.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
(RESEARCH / "reference_url_enrichment_20261224.json").write_text(json.dumps({
    "verified_at": "2026-12-24", "standard_urls_found": std_urls,
    "added_count": len(added), "added": added,
}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print("terms", len(data))
print("standard urls", len(std_urls), std_urls)
print("added url lines", len(added))
print("backup", BACKUP)
