"""MySQL storage and first-run catalogue import."""
from __future__ import annotations

import json
import os
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from dotenv import dotenv_values
from sqlalchemy import URL, create_engine

ROOT = Path(__file__).resolve().parent
CATALOG_PATH = Path(os.getenv("CATALOG_PATH", ROOT / "catalog.json"))
HIERARCHY_PATH = Path(os.getenv("HIERARCHY_PATH", ROOT / "expert_hierarchy.json"))
HIERARCHY = json.loads(HIERARCHY_PATH.read_text(encoding="utf-8"))


def mysql_url():
    cfg = os.environ if os.getenv("MYSQL_HOST") else dotenv_values(ROOT / "data/mysql-local/local.env")
    if not all(cfg.get(k) for k in ("MYSQL_HOST","MYSQL_DATABASE","MYSQL_USER","MYSQL_PASSWORD")):
        raise RuntimeError("Configure MYSQL_HOST, MYSQL_DATABASE, MYSQL_USER and MYSQL_PASSWORD or run local_mysql.py")
    return URL.create("mysql+pymysql", username=cfg["MYSQL_USER"], password=cfg["MYSQL_PASSWORD"],
                      host=cfg["MYSQL_HOST"], port=int(cfg.get("MYSQL_PORT",3306)),
                      database=cfg["MYSQL_DATABASE"], query={"charset":"utf8mb4"})


engine = create_engine(mysql_url(), pool_size=5, max_overflow=10, pool_pre_ping=True,
                       pool_recycle=1800, hide_parameters=True,
                       connect_args={"connect_timeout":8,"init_command":"SET time_zone = '+00:00'"})


def now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


class Database:
    def __init__(self, conn):
        self.conn = conn

    def execute(self, sql, args=()):
        result = self.conn.exec_driver_sql(sql, tuple(args))
        return result.mappings() if result.returns_rows else result

    def many(self, sql, rows):
        if rows:
            self.conn.exec_driver_sql(sql, rows)

    def scalar(self, sql, args=()):
        return self.conn.exec_driver_sql(sql, tuple(args)).scalar_one()

    def commit(self):
        self.conn.commit()


@contextmanager
def connect():
    with engine.begin() as conn:
        yield Database(conn)


@contextmanager
def bootstrap():
    # MySQL DDL implicitly commits. Hold the named lock across DDL and the data transaction.
    with engine.connect() as conn:
        db = Database(conn)
        if db.scalar("SELECT GET_LOCK(CONCAT('wiki:',LEFT(DATABASE(),55)),30)") != 1:
            raise RuntimeError("Another catalogue import is in progress")
        try:
            statements = (ROOT / "schema.sql").read_text(encoding="utf-8").split(";")
            for sql in statements:
                if sql.strip():
                    db.execute(sql)
            conn.commit()
            with conn.begin():
                yield db
        finally:
            db.scalar("SELECT RELEASE_LOCK(CONCAT('wiki:',LEFT(DATABASE(),55)))")


def reference_rows(term_id, value):
    return [(term_id, i, line) for i, line in enumerate(value.split("\n"),1)] if value else []


def references(db, ids):
    values = {i: [] for i in ids}
    if ids:
        for row in db.execute("""SELECT term_id,content FROM term_references
                WHERE term_id IN %s ORDER BY term_id,line_no""", (tuple(ids),)):
            values[row["term_id"]].append(row["content"])
    return {i: "\n".join(lines) for i, lines in values.items()}


def store_fields(db, revision_id, before, changes):
    db.many("""INSERT INTO revision_fields(revision_id,field_name,old_value,new_value)
               VALUES (%s,%s,%s,%s)""",
            [(revision_id, key, val, changes.get(key)) for key,val in before.items()])


def load_catalog(db, records):
    categories = HIERARCHY["categories"]
    members = {}
    for name, category in categories.items():
        for g in category["groups"]:
            for i in g["term_ids"]:
                if i in members:
                    raise ValueError(f"Duplicate topic assignment for #{i}")
                members[i] = (name, g["id"])
    if set(members) != {t["id"] for t in records} or len(members)!=len(records):
        raise ValueError("Catalogue and topic assignments differ")
    branches, parents = {}, {}
    terms, sources, refs = [], [], []
    stamp = now()
    for t in records:
        i = t["id"]
        category, group_id = members[i]
        if category != t["category"]:
            raise ValueError(f"Category mismatch for #{i}")
        code, name = t["branch"].split(" ",1)
        if branches.setdefault(code,name)!=name or parents.setdefault(category,code)!=code:
            raise ValueError("Invalid category parent")
        terms.append((i,group_id,t["name"],t["english"],t["aliases"],t["definition"],
                      t.get("active",1),t.get("version",1),t.get("updated_at",stamp)))
        sources.append((i,t["source_row"],t.get("source_json") or json.dumps(t,ensure_ascii=False)))
        refs.extend(reference_rows(i,t["refs"] if "refs" in t else t["references"]))
    db.many("INSERT INTO branches(code,name) VALUES(%s,%s)",list(branches.items()))
    db.many("INSERT INTO categories(code,name,branch_code) VALUES(%s,%s,%s)",
            [(*k.split(" ",1),parents[k]) for k in categories])
    db.many("""INSERT INTO topics(id,category_code,topic_key,name,scope,kind,sort_order)
               VALUES(%s,%s,%s,%s,%s,%s,%s)""",
            [(g["id"],k.split(" ",1)[0],g["key"],g["name"],g["scope"],g["kind"],pos)
             for k,c in categories.items() for pos,g in enumerate(c["groups"])])
    db.many("""INSERT INTO terms(id,topic_id,name,english,aliases,definition,active,version,updated_at)
               VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s)""",terms)
    db.many("INSERT INTO term_sources(term_id,source_row,source_json) VALUES(%s,%s,%s)",sources)
    db.many("INSERT INTO term_references(term_id,line_no,content) VALUES(%s,%s,%s)",refs)
    db.many("INSERT INTO classification_reviews(term_id,reason,suggestion) VALUES(%s,%s,%s)",
            [(int(k),r["reason"],r["suggestion"]) for k,r in HIERARCHY["review_items"].items()])
