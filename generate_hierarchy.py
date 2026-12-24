"""Generate the legacy clustering baseline. The application uses expert_hierarchy.json."""
import json, os, sys
os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("MKL_NUM_THREADS", "1")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
from collections import Counter
from pathlib import Path
from sklearn.cluster import KMeans
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics import pairwise_distances

ROOT = Path(__file__).resolve().parent
catalog_path = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "catalog.json"
out_path = Path(sys.argv[2]) if len(sys.argv) > 2 else ROOT / "hierarchy.json"
if out_path.resolve() == (ROOT / "expert_hierarchy.json").resolve():
    raise SystemExit("The legacy clustering script cannot write to the expert classification file.")
items = json.loads(catalog_path.read_text(encoding="utf-8"))
counts = Counter(x["category"] for x in items)
raw = {key: 100 * value / len(items) for key, value in counts.items()}
clusters = {key: max(2, round(value)) for key, value in raw.items()}
while sum(clusters.values()) > 100:
    key = max((x for x in clusters if clusters[x] > 2), key=lambda x: clusters[x] - raw[x])
    clusters[key] -= 1
while sum(clusters.values()) < 100:
    key = max(clusters, key=lambda x: raw[x] - clusters[x])
    clusters[key] += 1
result = {"version": 1, "method": "名称、英文名、别名和定义的中文字符 n-gram 聚类，每组选择距中心最近的已有词条作为中间分类名称", "target_groups": 100, "categories": {}}
group_id = 1
for category in sorted(counts):
    group_items = [x for x in items if x["category"] == category]
    text = [" ".join(x.get(key, "") for key in ("name", "english", "aliases", "definition")) for x in group_items]
    matrix = TfidfVectorizer(analyzer="char", ngram_range=(2, 4), sublinear_tf=True).fit_transform(text)
    model = KMeans(n_clusters=clusters[category], random_state=20261218, n_init=20, max_iter=300).fit(matrix)
    groups = []
    for label in range(clusters[category]):
        indices = [i for i, value in enumerate(model.labels_) if value == label]
        distances = pairwise_distances(matrix[indices], model.cluster_centers_[label].reshape(1, -1), metric="cosine").ravel()
        representative = group_items[indices[int(distances.argmin())]]
        groups.append({"id": group_id, "name": representative["name"], "representative_term_id": representative["id"], "term_ids": [group_items[i]["id"] for i in indices], "count": len(indices)})
        group_id += 1
    groups.sort(key=lambda x: (-x["count"], x["id"]))
    result["categories"][category] = {"name": category, "count": len(group_items), "groups": groups}
out_path.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(f"Wrote {group_id - 1} middle groups to {out_path}")
