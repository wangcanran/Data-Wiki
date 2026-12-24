"""One-way, verified migration. Reads a consistent SQLite snapshot; requires an empty target."""
from __future__ import annotations

import argparse
import json
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv

TABLES = ("users","sessions","invites","terms","revisions","ballots","votes","audit","login_failures")


def utc(value):
    dt = datetime.fromisoformat(value)
    return dt.astimezone(timezone.utc).replace(tzinfo=None) if dt.tzinfo else dt


def read_source(path):
    with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro",uri=True)) as src:
        src.row_factory = sqlite3.Row
        src.execute("BEGIN")
        if src.execute("PRAGMA integrity_check").fetchone()[0]!="ok" or src.execute("PRAGMA foreign_key_check").fetchone():
            raise ValueError("SQLite integrity check failed")
        records = {}
        for table in TABLES:
            records[table] = [
                {k:utc(v) if k.endswith("_at") and isinstance(v,str) else v for k,v in dict(row).items()}
                for row in src.execute(f"SELECT * FROM {table} ORDER BY rowid")]
        return records


def migrate(path):
    from database import bootstrap, load_catalog, references, store_fields
    records = read_source(path)
    if not any(u["role"]=="admin" and u["active"] for u in records["users"]):
        raise ValueError("No active administrator in the source")
    with bootstrap() as db:
        for table in TABLES+("branches","categories","topics"):
            if db.scalar(f"SELECT EXISTS(SELECT 1 FROM {table})"):
                raise RuntimeError(f"Migration requires an empty database. {table} already contains data.")
        load_catalog(db, records["terms"])
        for table in TABLES:
            rows = records[table]
            if not rows or table=="terms":
                continue
            columns = [k for k in rows[0] if k not in {"before_json","changes_json"}]
            allowed = {r["Field"] for r in db.execute(f"SHOW COLUMNS FROM {table}")}
            if set(columns)-allowed:
                raise ValueError(f"Unsupported fields in {table}")
            sql = f"INSERT INTO {table} ({','.join(columns)}) VALUES ({','.join(['%s']*len(columns))})"
            db.many(sql,[tuple(r[k] for k in columns) for r in rows])
            if table=="revisions":
                for row in rows:
                    store_fields(db,row["id"],json.loads(row["before_json"]),json.loads(row["changes_json"]))
        for table, data in records.items():
            if db.scalar(f"SELECT COUNT(*) FROM {table}") != len(data):
                raise ValueError(f"{table} count mismatch")
        refs = references(db,[r["id"] for r in records["terms"]])
        stored = db.execute("""SELECT t.*,s.source_row,s.source_json,CONCAT(c.code,' ',c.name) category,
            CONCAT(b.code,' ',b.name) branch FROM terms t JOIN term_sources s ON t.id=s.term_id
            JOIN topics g ON t.topic_id=g.id JOIN categories c ON g.category_code=c.code
            JOIN branches b ON b.code=c.branch_code ORDER BY t.id""")
        for original,target in zip(records["terms"],stored,strict=True):
            i = original["id"]
            if (any(target[k]!=v for k,v in original.items() if k not in ("refs","source_json"))
                or refs[i]!=original["refs"] or json.loads(target["source_json"])!=json.loads(original["source_json"])):
                raise ValueError(f"Term #{i} differs after migration")
        for row in records["revisions"]:
            fields = db.execute("SELECT * FROM revision_fields WHERE revision_id=%s",(row["id"],)).all()
            if ({x["field_name"]:x["old_value"] for x in fields} != json.loads(row["before_json"]) or
                {x["field_name"]:x["new_value"] for x in fields if x["new_value"] is not None} != json.loads(row["changes_json"])):
                raise ValueError("Revision fields differ after migration")
    print("Migration committed:", {k:len(v) for k,v in records.items()})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source",type=Path)
    args = parser.parse_args()
    load_dotenv(Path(__file__).with_name(".env"))
    migrate(args.source)
