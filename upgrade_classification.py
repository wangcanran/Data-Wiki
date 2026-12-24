"""Apply the reviewed v5 topic names and splits to an existing v3 or v4 Wiki."""
import hashlib
import json
from pathlib import Path

from dotenv import load_dotenv

# Exact v3 topics, membership and review notes. Refuse to overwrite local edits.
V3 = "7a0235bc8e5b8c58bb5b967320189d9ac3fcbefe6de2afac911446b3f0b6ffdf"
V4 = "06cd52dc7876c475f9f2078ef80795e2abce7c65d0360b9f22ddd3eb30c27baf"


def snapshot(db):
    topics = {r["id"]: tuple(r.values())[1:] for r in db.execute(
        "SELECT id,category_code,topic_key,name,scope,kind,sort_order FROM topics ORDER BY id FOR UPDATE")}
    members = {r["id"]: r["topic_id"] for r in db.execute(
        "SELECT id,topic_id FROM terms ORDER BY id FOR UPDATE")}
    reviews = {str(r["term_id"]): dict(reason=r["reason"], suggestion=r["suggestion"])
               for r in db.execute("SELECT * FROM classification_reviews ORDER BY term_id FOR UPDATE")}
    return topics, members, reviews


def upgrade(db, hierarchy):
    if hierarchy["version"] != 5 or hierarchy["review_items"]:
        raise ValueError("Expected reviewed hierarchy v5")
    topics, members = {}, {}
    for category, data in hierarchy["categories"].items():
        for pos, g in enumerate(data["groups"]):
            topics[g["id"]] = (category.split()[0], g["key"], g["name"], g["scope"], g["kind"], pos)
            for term_id in g["term_ids"]:
                if term_id in members:
                    raise ValueError(f"Duplicate assignment for #{term_id}")
                members[term_id] = g["id"]
    before = snapshot(db)
    target = (topics, members, {})
    if before == target:
        return "Already at v5"
    source_hash = hashlib.sha256(json.dumps(before, sort_keys=True).encode()).hexdigest()
    if source_hash not in (V3, V4):
        raise ValueError("Not the standard v3 or v4 classification. Check local changes before migrating.")
    old_topics, old_members, notes = before
    additions = set(topics) - set(old_topics)
    if set(old_members) != set(members) or not old_topics.keys() <= topics.keys() or additions != set(range(139,145)):
        raise ValueError("Term and topic IDs must be preserved")
    if any(old_topics[old_members[i]][0] != topics[g][0] for i, g in members.items()):
        raise ValueError("Changing a source category is not allowed")
    decisions = hierarchy["classification_decisions"]
    moves = {i: g for i, g in members.items() if old_members[i] != g}
    if source_hash == V3 and set(decisions) != set(notes):
        raise ValueError("Review records differ")
    for key, decision in decisions.items():
        i = int(key)
        original = decision["from_topic"] if source_hash == V3 else decision["to_topic"]
        if (old_members[i], members[i]) != (original, decision["to_topic"]):
            raise ValueError(f"Invalid topic change for #{i}")
    split_from = {139:33,140:61,141:84,142:132,143:103,144:112}
    for i, dest in moves.items():
        if (i, old_members[i], dest) in {(496,33,27), (1580,123,6)}:
            continue
        if split_from.get(dest) != old_members[i]:
            raise ValueError(f"Unexpected reassignment for #{i}")
    db.many("INSERT INTO topics(id,category_code,topic_key,name,scope,kind,sort_order) VALUES(%s,%s,%s,%s,%s,%s,%s)",
            [(i,*topics[i]) for i in sorted(additions)])
    db.many("UPDATE terms SET topic_id=%s WHERE id=%s", [(g, i) for i, g in moves.items()])
    db.many("UPDATE topics SET topic_key=%s,name=%s,scope=%s,kind=%s WHERE id=%s",
            [(*row[1:5], i) for i, row in topics.items() if i in old_topics and row != old_topics[i]])
    if notes:
        db.execute("DELETE FROM classification_reviews WHERE term_id IN %s", (tuple(map(int, notes)),))
    if snapshot(db) != target:
        raise ValueError("Classification validation failed, rolling back")
    return f"Added {len(additions)} topics. {len(members)} terms in {len(topics)} topics."


if __name__ == "__main__":
    load_dotenv(Path(__file__).with_name(".env"))
    from database import connect, HIERARCHY

    with connect() as db:
        result = upgrade(db, HIERARCHY)
    print(result)
