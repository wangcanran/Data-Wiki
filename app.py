"""Shared Wiki vocabulary collaboration service."""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import secrets
from sqlalchemy.exc import IntegrityError
import time
from contextlib import asynccontextmanager
from database import (CATALOG_PATH, HIERARCHY, bootstrap, connect, engine, load_catalog,
                      now, reference_rows, references, store_fields)
from pathlib import Path
from typing import Any
from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from fastapi import Cookie, Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

ROOT = Path(__file__).resolve().parent


SESSION_TTL = int(os.getenv("SESSION_HOURS", "12")) * 3600
COOKIE_SECURE = os.getenv("COOKIE_SECURE", "false").lower() == "true"
SECRET = os.getenv("SESSION_SECRET", "")
FIELDS = {"name", "english", "aliases", "definition", "references"}
ROLES = {"expert", "reviewer", "admin"}



def pw_hash(password: str, salt: bytes | None = None) -> str:
    salt = salt or secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 310_000)
    return salt.hex() + "$" + digest.hex()

def pw_ok(password: str, stored: str) -> bool:
    salt, _ = stored.split("$", 1)
    return hmac.compare_digest(pw_hash(password, bytes.fromhex(salt)), stored)

def token_hash(token: str) -> str:
    return hmac.new(SECRET.encode(), token.encode(), hashlib.sha256).hexdigest()

def invite_cipher():
    key = HKDF(algorithm=hashes.SHA256(), length=32, salt=None,
               info=b"data-term-wiki/invite-display/v1").derive(SECRET.encode())
    return Fernet(base64.urlsafe_b64encode(key))

def initialize() -> None:
    if not SECRET or len(SECRET) < 32:
        raise RuntimeError("Set SESSION_SECRET to a random value of at least 32 characters.")
    with bootstrap() as db:
        # Keep legacy invitations valid. Their original codes cannot be displayed.
        db.execute("""INSERT INTO invite_details(code_hash)
            SELECT i.code_hash FROM invites i LEFT JOIN invite_details d ON d.code_hash=i.code_hash
            WHERE d.id IS NULL ORDER BY i.created_at,i.code_hash""")
        if not db.scalar("SELECT EXISTS(SELECT 1 FROM terms)"):
            if (ROOT / "data/wiki.sqlite3").is_file() and not os.getenv("WIKI_TEST_INSTANCE"):
                raise RuntimeError("Existing SQLite file detected. Run migrate_sqlite.py before starting MySQL.")
            load_catalog(db,json.loads(CATALOG_PATH.read_text(encoding="utf-8")))

        username, password = os.getenv("ADMIN_USERNAME", "").strip(), os.getenv("ADMIN_PASSWORD", "")
        if username and password and not db.execute("SELECT 1 FROM users WHERE username=%s", (username,)).fetchone():
            if len(password) < 12:
                raise RuntimeError("ADMIN_PASSWORD must contain at least 12 characters.")
            db.execute("INSERT INTO users(username,display_name,role,password_hash,created_at) VALUES(%s,%s,%s,%s,%s)",
                       (username, os.getenv("ADMIN_DISPLAY_NAME", "社区管理员"), "admin", pw_hash(password), now()))
        if not db.execute("SELECT 1 FROM users WHERE role='admin' AND active=1 LIMIT 1").fetchone():
            raise RuntimeError("No active administrator. Set ADMIN_USERNAME and ADMIN_PASSWORD before first start.")

@asynccontextmanager
async def lifespan(_: FastAPI):
    initialize()
    try:
        yield
    finally:
        engine.dispose()

app = FastAPI(title="数知 Wiki 共创平台", version="2.5.0", lifespan=lifespan,
              docs_url=None, redoc_url=None, openapi_url=None)
app.mount("/static", StaticFiles(directory=ROOT / "static"), name="static")

def current_user(session: str | None = Cookie(default=None, alias="wiki_session")):
    if not session:
        return None
    with connect() as db:
        row = db.execute("""SELECT u.id,u.username,u.display_name,u.role
          FROM sessions s JOIN users u ON u.id=s.user_id
          WHERE s.token_hash=%s AND s.expires_at>%s AND u.active=1""",
          (token_hash(session), int(time.time()))).fetchone()
        return dict(row) if row else None

def require_user(user=Depends(current_user)):
    if not user:
        raise HTTPException(401, "请登录后继续")
    return user

def require_reviewer(user=Depends(require_user)):
    if user["role"] not in {"reviewer", "admin"}:
        raise HTTPException(403, "此操作需要审定权限")
    return user

def require_admin(user=Depends(require_user)):
    if user["role"] != "admin":
        raise HTTPException(403, "此操作需要管理员权限")
    return user

@app.middleware("http")
async def security_headers(request: Request, call_next):
    if request.method not in {"GET", "HEAD", "OPTIONS"} and request.headers.get("origin"):
        origin = request.headers["origin"].rstrip("/")
        expected = f"{request.url.scheme}://{request.url.netloc}".rstrip("/")
        if origin != expected:
            return Response("Cross-origin request rejected", status_code=403)
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Content-Security-Policy"] = "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; object-src 'none'; base-uri 'self'; frame-ancestors 'none'; form-action 'self'"
    response.headers["Cache-Control"] = "no-store"
    return response

class LoginBody(BaseModel):
    username: str = Field(min_length=1, max_length=80)
    password: str = Field(min_length=1, max_length=256)

class RegisterBody(BaseModel):
    invite: str = Field(min_length=16, max_length=160)
    username: str = Field(min_length=3, max_length=40)
    display_name: str = Field(min_length=1, max_length=60)
    password: str = Field(min_length=12, max_length=256)

class RevisionBody(BaseModel):
    changes: dict[str, str]
    reason: str = Field(min_length=5, max_length=3000)
    parent_revision_id: int | None = None
    base_version: int | None = Field(default=None, ge=1)

class DecisionBody(BaseModel):
    decision: str
    note: str = Field(min_length=3, max_length=3000)

class BallotBody(BaseModel):
    reason: str = Field(min_length=10, max_length=3000)

class VoteBody(BaseModel):
    choice: str

class ResolveBallotBody(BaseModel):
    decision: str
    note: str = Field(min_length=3, max_length=3000)

class InviteBody(BaseModel):
    role: str = "expert"
    hours: int = Field(default=168, ge=1, le=720)

class UserBody(BaseModel):
    display_name: str | None = Field(default=None, min_length=1, max_length=60)
    role: str | None = None
    active: bool | None = None

def event(db, actor, action, term_id=None, object_id=None, detail=None):
    db.execute("INSERT INTO audit(actor_id,action,term_id,object_id,detail_json,created_at) VALUES(%s,%s,%s,%s,%s,%s)",
               (actor, action, term_id, object_id, json.dumps(detail or {}, ensure_ascii=False), now()))

TERM_JOIN = """ FROM terms t JOIN topics g ON t.topic_id=g.id
    JOIN categories c ON g.category_code=c.code JOIN branches b ON c.branch_code=b.code """
TERM_COLUMNS = """t.id,t.name,t.english,t.aliases,t.definition,t.active,t.version,t.updated_at,
    CONCAT(c.code,' ',c.name) category, CONCAT(b.code,' ',b.name) branch"""


def ensure_term(db, term_id, include_inactive=False, lock=False):
    suffix = " FOR UPDATE" if lock else ""
    row = db.execute("SELECT * FROM terms WHERE id=%s"+suffix,(term_id,)).first()
    if not row or (not row["active"] and not include_inactive):
        raise HTTPException(404,"未找到此词条")
    return row


def annotate_terms(db, records):
    if not records:
        return
    by_id = {r["id"]:r for r in records}
    ids = tuple(by_id)
    refs = references(db,ids)
    for i,t in by_id.items():
        t.update(references=refs[i],pending=0,approved_version=0,ballots=[])
    for row in db.execute("""SELECT term_id,
            COUNT(IF(status='pending',1,NULL)) pending,
            COALESCE(MAX(IF(status='approved',base_version+1,NULL)),0) approved_version
            FROM revisions WHERE term_id IN %s GROUP BY term_id""",(ids,)):
        by_id[row["term_id"]].update(pending=row["pending"],approved_version=row["approved_version"])
    for row in db.execute("""SELECT b.term_id,b.id,b.status,b.reason,b.created_at,
            COUNT(IF(v.choice='remove',1,NULL)) remove_votes, COUNT(IF(v.choice='keep',1,NULL)) keep_votes
            FROM ballots b LEFT JOIN votes v ON v.ballot_id=b.id
            WHERE b.term_id IN %s GROUP BY b.id ORDER BY b.id DESC""",(ids,)):
        by_id[row["term_id"]]["ballots"].append(dict(row))


@app.get("/")
def index():
    return FileResponse(ROOT / "static" / "index.html")

@app.get("/health")
def health():
    with connect() as db:
        db.scalar("SELECT 1")
    return {"status":"ok"}

@app.get("/api/me")
def me(user=Depends(current_user)):
    return {"user":user}

@app.post("/api/auth/login")
def login(body: LoginBody, response: Response, request: Request):
    with connect() as db:
        username_key=body.username.strip().casefold()
        source_key=request.client.host if request.client else "unknown"
        db.execute("DELETE FROM login_failures WHERE failed_at<%s",(int(time.time())-900,))
        attempts=db.scalar("SELECT COUNT(*) FROM login_failures WHERE username_key=%s AND source_key=%s",
                           (username_key,source_key))
        if attempts>=8:raise HTTPException(429,"登录尝试过多，请 15 分钟后再试")
        u=db.execute("SELECT * FROM users WHERE username=%s AND active=1",(body.username.strip(),)).fetchone()
        if not u or not pw_ok(body.password,u["password_hash"]):
            db.execute("INSERT INTO login_failures(username_key,source_key,failed_at) VALUES(%s,%s,%s)",(username_key,source_key,int(time.time())))
            db.commit()
            time.sleep(.35)
            raise HTTPException(401,"账号或密码错误")
        db.execute("DELETE FROM login_failures WHERE username_key=%s AND source_key=%s",(username_key,source_key))
        token=secrets.token_urlsafe(40)
        db.execute("INSERT INTO sessions VALUES(%s,%s,%s,%s)",(token_hash(token),u["id"],int(time.time())+SESSION_TTL,now()))
        event(db,u["id"],"登录",detail={"ip":request.client.host if request.client else ""})
    response.set_cookie("wiki_session",token,max_age=SESSION_TTL,httponly=True,secure=COOKIE_SECURE,samesite="lax",path="/")
    return {"user":{"id":u["id"],"username":u["username"],"display_name":u["display_name"],"role":u["role"]}}

@app.post("/api/auth/logout")
def logout(response: Response, session: str | None=Cookie(default=None,alias="wiki_session")):
    if session:
        with connect() as db: db.execute("DELETE FROM sessions WHERE token_hash=%s",(token_hash(session),))
    response.delete_cookie("wiki_session",path="/",secure=COOKIE_SECURE,httponly=True,samesite="lax")
    return {"ok":True}

@app.post("/api/auth/register")
def register(body:RegisterBody):
    with connect() as db:
        inv=db.execute("SELECT * FROM invites WHERE code_hash=%s AND used_at IS NULL AND expires_at>%s FOR UPDATE",
                       (hashlib.sha256(body.invite.encode()).hexdigest(),int(time.time()))).fetchone()
        if not inv: raise HTTPException(400,"邀请码无效、已使用或已过期")
        try:
            cur=db.execute("INSERT INTO users(username,display_name,role,password_hash,created_at) VALUES(%s,%s,%s,%s,%s)",
                (body.username.strip(),body.display_name.strip(),inv["role"],pw_hash(body.password),now()))
        except IntegrityError:
            raise HTTPException(409,"该账号名已被使用")
        db.execute("UPDATE invites SET used_at=%s WHERE code_hash=%s",(now(),inv["code_hash"]))
        db.execute("UPDATE invite_details SET used_by=%s WHERE code_hash=%s",(cur.lastrowid,inv["code_hash"]))
        event(db,cur.lastrowid,"注册",detail={"role":inv["role"]})
    return {"ok":True,"message":"注册成功，请登录"}

@app.get("/api/terms")
def terms(q:str="",category:str="",status:str="",group_id:int=0,page:int=1,limit:int=50):
    limit=max(1,min(limit,100)); page=max(1,page)
    clauses=["t.active=1"];args=[]
    if category:
        clauses.append("c.code=%s AND c.name=%s")
        args.extend(category.partition(" ")[::2])
    if group_id:
        clauses.append("t.topic_id=%s")
        args.append(group_id)
    if q.strip():
        query=q.strip()
        if query.startswith("#") and query[1:].isascii() and query[1:].isdigit():
            clauses.append("t.id=%s")
            args.append(query[1:])
        else:
            clauses.append("""(LOCATE(%s,t.name)>0 OR LOCATE(%s,t.english)>0 OR LOCATE(%s,t.aliases)>0
                OR LOCATE(%s,t.definition)>0 OR LOCATE(%s,CAST(t.id AS CHAR))>0)""")
            args.extend([query]*5)
    if status in ("missing","complete"):
        clauses.append("t.missing_definition=%s")
        args.append(int(status=="missing"))
    where=" WHERE "+" AND ".join(clauses)
    with connect() as db:
        group=None
        if group_id:
            group=db.execute("""SELECT g.name,g.kind,g.scope,CONCAT(c.code,' ',c.name) category
                FROM topics g JOIN categories c ON c.code=g.category_code WHERE g.id=%s""",(group_id,)).first()
            if not group:
                raise HTTPException(404,"未找到中间分类")
        total=db.scalar("SELECT COUNT(*)"+TERM_JOIN+where,args)
        result=[dict(r) for r in db.execute("SELECT "+TERM_COLUMNS+TERM_JOIN+where+
                " ORDER BY t.id LIMIT %s OFFSET %s",args+[limit,(page-1)*limit])]
        annotate_terms(db,result)
        cats=db.execute("""SELECT CONCAT(c.code,' ',c.name) name, COUNT(*) count
            FROM categories c JOIN topics g ON c.code=g.category_code JOIN terms t ON g.id=t.topic_id
            WHERE t.active=1 GROUP BY c.code ORDER BY c.code""").all()
        reviews=[]
        if group and result:
            reviews=db.execute("""SELECT t.id term_id,t.name,r.reason,r.suggestion
                FROM classification_reviews r JOIN terms t ON t.id=r.term_id
                WHERE t.id IN %s ORDER BY t.id""",(tuple(r["id"] for r in result),)).all()
    return {"items":result,"total":total,"page":page,"limit":limit,"group_id":group_id or None,
            "group_name":group["name"] if group else None,"group_category":group["category"] if group else None,
            "group_scope":group["scope"] if group else None,"group_kind":group["kind"] if group else None,
            "group_reviews":[dict(r) for r in reviews],"categories":[dict(c) for c in cats]}


@app.get("/api/hierarchy")
def hierarchy():
    categories,groups={},{}
    with connect() as db:
        for r in db.execute("""SELECT g.*,CONCAT(c.code,' ',c.name) category
                FROM topics g JOIN categories c ON c.code=g.category_code ORDER BY c.code,g.sort_order"""):
            groups[r["id"]]={k:r[k] for k in ("id","name","scope","kind","category")}
            groups[r["id"]].update(key=r["topic_key"],term_ids=[])
        for r in db.execute("SELECT id,topic_id FROM terms WHERE active=1 ORDER BY id"):
            groups[r["topic_id"]]["term_ids"].append(r["id"])
        reviews={str(r["term_id"]):{"reason":r["reason"],"suggestion":r["suggestion"]}
                 for r in db.execute("SELECT r.* FROM classification_reviews r JOIN terms t ON r.term_id=t.id WHERE t.active=1")}
    topics=0
    for g in groups.values():
        g["count"]=len(g["term_ids"])
        if not g["count"]:
            continue
        key=g.pop("category")
        c=categories.setdefault(key,{"name":key,"count":0,"groups":[]})
        c["groups"].append(g)
        c["count"]+=g["count"]
        topics+=g["kind"]=="topic"
    return {**HIERARCHY,"categories":categories,"total_groups":topics,"review_items":reviews}


@app.get("/api/terms/{term_id}")
def get_term(term_id:int,user=Depends(current_user)):
    with connect() as db:
        row=db.execute("SELECT "+TERM_COLUMNS+",g.id group_id,g.name group_name,g.kind"+TERM_JOIN+
                       " WHERE t.id=%s",(term_id,)).first()
        if not row:
            raise HTTPException(404,"未找到此词条")
        d=dict(row)
        group={"id":d.pop("group_id"),"name":d.pop("group_name"),"kind":d.pop("kind")}
        d["source"]=json.loads(db.scalar("SELECT source_json FROM term_sources WHERE term_id=%s",(term_id,)))
        decision=HIERARCHY.get("classification_decisions",{}).get(str(term_id))
        if decision and group["id"]==decision["to_topic"]:
            d["classification_reason"]=decision["reason"]
        if d["active"]:
            d["group"]=group
            review=db.execute("SELECT reason,suggestion FROM classification_reviews WHERE term_id=%s",(term_id,)).first()
            d["classification_review"]=dict(review) if review else None
        if not user:
            for key in ("author","reviewer","revision_note","review_note"):
                d["source"].pop(key,None)
        annotate_terms(db,[d])
        return d



# Preserve the review decision in storage. Only the most recent returned
# draft can still require action, and only while its base version is current.
REVISION_STATE = """CASE
    WHEN r.status='returned' AND EXISTS (SELECT 1 FROM revisions child WHERE child.parent_revision_id=r.id)
        THEN 'resubmitted'
    WHEN r.status IN ('pending','returned') AND (t.active=0 OR r.base_version<>t.version)
        THEN 'stale'
    ELSE r.status END"""


def revision_list(db,rows):
    if not rows:
        return []
    values={r["id"]:{"before":{},"changes":{}} for r in rows}
    for item in db.execute("SELECT * FROM revision_fields WHERE revision_id IN %s",(tuple(values),)):
        v=values[item["revision_id"]]
        v["before"][item["field_name"]]=item["old_value"]
        if item["new_value"] is not None:
            v["changes"][item["field_name"]]=item["new_value"]
    info={r["id"]:dict(r) for r in db.execute(f"""SELECT r.id,t.name term_name,t.version current_version,
        t.active term_active,{REVISION_STATE} status,r.status recorded_status,
        (SELECT MAX(child.id) FROM revisions child WHERE child.parent_revision_id=r.id) next_revision_id,
        previous.reviewer_note previous_note,
        u.display_name author,v.display_name reviewer FROM revisions r JOIN terms t ON r.term_id=t.id
        LEFT JOIN revisions previous ON previous.id=r.parent_revision_id
        JOIN users u ON u.id=r.author_id LEFT JOIN users v ON v.id=r.reviewer_id WHERE r.id IN %s""",(tuple(values),))}
    return [{**r,**values[r["id"]],**info[r["id"]],
             "stale":info[r["id"]]["status"]=="stale"} for r in rows]


@app.get("/api/terms/{term_id}/revisions")
def term_revisions(term_id:int, _user=Depends(require_user)):
    with connect() as db:
        ensure_term(db,term_id,True)
        rows=db.execute("SELECT * FROM revisions WHERE term_id=%s ORDER BY created_at DESC,id DESC",(term_id,)).fetchall()
        return {"items":revision_list(db,rows)}

@app.get("/api/terms/{term_id}/history")
def history(term_id:int,_user=Depends(require_user)):
    with connect() as db:
        t=ensure_term(db,term_id,True);source=json.loads(db.scalar("SELECT source_json FROM term_sources WHERE term_id=%s",(term_id,)))
        initial={"version":1,"source":"Excel 导入","created_at":None,
          "name":source["name"],"english":source["english"],"aliases":source["aliases"],
          "definition":source["definition"],"references":source["references"],
          "type":source["type"],"author":source["author"],"revision_note":source["revision_note"],
          "reviewer":source["reviewer"],"review_note":source["review_note"],"red_marks":source["red_marks"]}
        approved=revision_list(db,db.execute("""SELECT * FROM revisions WHERE term_id=%s AND status='approved'
            ORDER BY base_version""",(term_id,)).all())
        return {"items":[initial]+[{"version":r["base_version"]+1,"source":"共创审定","created_at":r["decided_at"],
          "author":r["author"],"reviewer":r["reviewer"],"reason":r["reason"],"review_note":r["reviewer_note"],
          **r["changes"]} for r in approved],"active":bool(t["active"])}


@app.get("/api/revisions")
def revisions(status:str="pending",page:int=1,limit:int=50,mine:bool=False,user=Depends(require_user)):
    if status not in {"pending","returned","resubmitted","approved","rejected","stale","all"}:
        raise HTTPException(400,"无效状态")
    limit=max(1,min(limit,100))
    page=max(1,page)
    source=" FROM revisions r JOIN terms t ON t.id=r.term_id"
    filters=[]
    params=[]
    if status!="all":
        # Keep the queue index usable for the common single-status views.
        if status!="stale":
            filters.append("r.status=%s")
            params.append("returned" if status=="resubmitted" else status)
        if status not in {"approved","rejected"}:
            filters.append(f"({REVISION_STATE})=%s")
            params.append(status)
    if mine:
        filters.append("r.author_id=%s")
        params.append(user["id"])
    where=" WHERE "+" AND ".join(filters) if filters else ""
    with connect() as db:
        rows=db.execute("SELECT r.*"+source+where+" ORDER BY r.created_at DESC,r.id DESC LIMIT %s OFFSET %s",
                        params+[limit,(page-1)*limit]).fetchall()
        total=db.scalar("SELECT COUNT(*)"+source+where,params)
        to_edit=db.scalar("SELECT COUNT(*)"+source+f" WHERE r.author_id=%s AND r.status='returned' AND ({REVISION_STATE})='returned'",(user["id"],))
        return {"items":revision_list(db,rows),"total":total,"to_edit":to_edit}

@app.post("/api/terms/{term_id}/revisions")
def propose_revision(term_id:int,body:RevisionBody,user=Depends(require_user)):
    if user["role"] not in {"expert","reviewer","admin"}:raise HTTPException(403,"当前账号不能提交修订")
    if not body.changes or set(body.changes)-FIELDS:raise HTTPException(400,"仅支持修订 Excel 中已有词条的名称、英文名、别名、定义和参考文献")
    if any(not isinstance(v,str) or len(v)>12000 for v in body.changes.values()):raise HTTPException(400,"字段内容过长")
    if len(body.reason.strip()) < 5:raise HTTPException(400,"修订理由至少填写 5 个字")
    with connect() as db:
        t=ensure_term(db,term_id,lock=True)
        if body.base_version is not None and body.base_version != t["version"]:
            raise HTTPException(409,"编辑期间词条已更新，请复制草稿，刷新后核对最新版本再提交")
        parent=None
        if body.parent_revision_id:
            parent=db.execute("SELECT * FROM revisions WHERE id=%s AND term_id=%s AND author_id=%s AND status='returned'",
                              (body.parent_revision_id,term_id,user["id"])).fetchone()
            if not parent:raise HTTPException(400,"只能基于本人被退回的修订继续提交")
            # The term lock serializes competing submissions of the same draft.
            if db.execute("SELECT id FROM revisions WHERE parent_revision_id=%s LIMIT 1",(parent["id"],)).first():
                raise HTTPException(409,"此稿已重新提交，请刷新查看新稿")
            if int(t["version"])!=parent["base_version"]:raise HTTPException(409,"词条已更新，请基于最新版本重新提出修订")
        changes={k:v.strip() for k,v in body.changes.items()}
        for key in ("name","definition"):
            candidate=changes.get(key,t[key])
            if not candidate:raise HTTPException(400,f"{key} 不能为空")
        before={k:t[k] for k in FIELDS if k!="references"}
        before["references"]=references(db,[term_id])[term_id]
        changes={k:v for k,v in changes.items() if v != before[k]}
        if not changes:raise HTTPException(400,"修订内容与当前版本相同")
        cur=db.execute("""INSERT INTO revisions(term_id,author_id,base_version,reason,status,reviewer_note,created_at,parent_revision_id)
          VALUES(%s,%s,%s,%s,'pending','',%s,%s)""",(term_id,user["id"],t["version"],body.reason.strip(),now(),body.parent_revision_id))
        store_fields(db,cur.lastrowid,before,changes)

        event(db,user["id"],"提交修订",term_id,cur.lastrowid,{"fields":list(changes)})
        row=db.execute("SELECT * FROM revisions WHERE id=%s",(cur.lastrowid,)).fetchone()
        return revision_list(db,[row])[0]

@app.post("/api/revisions/{revision_id}/decision")
def decide_revision(revision_id:int,body:DecisionBody,user=Depends(require_reviewer)):
    if body.decision not in {"approve","return","reject"}:raise HTTPException(400,"无效审定结果")
    if len(body.note.strip()) < 3:raise HTTPException(400,"审定意见至少填写 3 个字")
    with connect() as db:
        # All publishing paths lock the term before its revisions.
        target=db.execute("SELECT term_id FROM revisions WHERE id=%s",(revision_id,)).first()
        if not target:raise HTTPException(404,"未找到修订稿")
        t=ensure_term(db,target["term_id"],True,lock=True)
        r=db.execute("SELECT * FROM revisions WHERE id=%s FOR UPDATE",(revision_id,)).fetchone()
        if not r:raise HTTPException(404,"未找到修订稿")
        if r["author_id"]==user["id"]:raise HTTPException(403,"不能审定自己提交的修订")
        if r["status"]!="pending":raise HTTPException(409,"该修订稿已处理")
        if not t["active"]:raise HTTPException(409,"该词条已移出目录")
        if int(t["version"])!=r["base_version"]:
            db.execute("UPDATE revisions SET status='stale' WHERE id=%s",(revision_id,))
            db.commit()
            raise HTTPException(409,"词条已有其他修订获批。该稿已过期，请重新核对后提交")
        status={"approve":"approved","return":"returned","reject":"rejected"}[body.decision]
        if status=="approved":
            fields={x["field_name"]:x["new_value"] for x in db.execute(
                "SELECT field_name,new_value FROM revision_fields WHERE revision_id=%s AND new_value IS NOT NULL",(revision_id,))}
            if "references" in fields:
                db.execute("DELETE FROM term_references WHERE term_id=%s",(r["term_id"],))
                db.many("INSERT INTO term_references(term_id,line_no,content) VALUES(%s,%s,%s)",
                        reference_rows(r["term_id"],fields.pop("references")))
            if set(fields)-FIELDS:
                raise RuntimeError("Unknown revision field")
            assignments=[f"{key}=%s" for key in fields]+["version=version+1","updated_at=%s"]
            db.execute("UPDATE terms SET "+",".join(assignments)+" WHERE id=%s",
                       list(fields.values())+[now(),r["term_id"]])

            db.execute("UPDATE revisions SET status='stale' WHERE term_id=%s AND status='pending' AND id<>%s",
                       (r["term_id"], revision_id))
        db.execute("UPDATE revisions SET status=%s,reviewer_id=%s,reviewer_note=%s,decided_at=%s WHERE id=%s",
                   (status,user["id"],body.note.strip(),now(),revision_id))
        db.execute("INSERT INTO revision_notifications(revision_id) VALUES(%s)",(revision_id,))
        event(db,user["id"],"审定"+status,r["term_id"],revision_id,{"note":body.note.strip()})
        return revision_list(db,[db.execute("SELECT * FROM revisions WHERE id=%s",(revision_id,)).fetchone()])[0]

@app.get("/api/me/notifications")
def notifications(user=Depends(require_user)):
    with connect() as db:
        unread=db.scalar("""SELECT COUNT(*) FROM revisions r JOIN revision_notifications n ON n.revision_id=r.id
                            WHERE r.author_id=%s AND n.read_at IS NULL""",(user["id"],))
        rows=db.execute("""SELECT r.id revision_id,r.term_id,t.name term_name,r.status,
                         LEFT(r.reviewer_note,160) note,r.decided_at,u.display_name reviewer,n.read_at
                         FROM revisions r JOIN revision_notifications n ON n.revision_id=r.id
                         JOIN terms t ON t.id=r.term_id JOIN users u ON u.id=r.reviewer_id
                         WHERE r.author_id=%s ORDER BY (n.read_at IS NULL) DESC,r.decided_at DESC,r.id DESC
                         LIMIT 20""",(user["id"],))
        return {"user_id":user["id"],"unread":unread,"items":[dict(row) for row in rows]}


@app.post("/api/me/notifications/{revision_id}/read")
def read_notification(revision_id:int,user=Depends(require_user)):
    with connect() as db:
        result=db.execute("""UPDATE revision_notifications n JOIN revisions r ON r.id=n.revision_id
                  SET n.read_at=COALESCE(n.read_at,%s) WHERE n.revision_id=%s AND r.author_id=%s""",
                  (now(),revision_id,user["id"]))
        if not result.rowcount:
            raise HTTPException(404,"未找到该通知")
    return {"ok":True}


@app.post("/api/terms/{term_id}/ballots")
def open_ballot(term_id:int,body:BallotBody,user=Depends(require_user)):
    if len(body.reason.strip()) < 10:raise HTTPException(400,"删除理由至少填写 10 个字")
    with connect() as db:
        ensure_term(db,term_id,lock=True)
        active=db.execute("SELECT id FROM ballots WHERE term_id=%s AND status='open'",(term_id,)).fetchone()
        if active:raise HTTPException(409,"该词条已有待表决删除提议")
        cur=db.execute("INSERT INTO ballots(term_id,creator_id,reason,status,created_at,close_note) VALUES(%s,%s,%s,'open',%s,'')",
                       (term_id,user["id"],body.reason.strip(),now()))
        db.execute("INSERT INTO votes VALUES(%s,%s,'remove',%s)",(cur.lastrowid,user["id"],now()))
        event(db,user["id"],"发起删除表决",term_id,cur.lastrowid)
        return {"id":cur.lastrowid,"status":"open"}

@app.post("/api/ballots/{ballot_id}/vote")
def vote(ballot_id:int,body:VoteBody,user=Depends(require_user)):
    if body.choice not in {"remove","keep"}:raise HTTPException(400,"请选择支持删除或保留")
    with connect() as db:
        b=db.execute("SELECT * FROM ballots WHERE id=%s FOR UPDATE",(ballot_id,)).fetchone()
        if not b or b["status"]!="open":raise HTTPException(404,"此表决已结束")
        stamp=now()
        db.execute("""INSERT INTO votes VALUES(%s,%s,%s,%s) ON DUPLICATE KEY
          UPDATE choice=%s,updated_at=%s""",(ballot_id,user["id"],body.choice,stamp,body.choice,stamp))
        event(db,user["id"],"投票"+body.choice,b["term_id"],ballot_id)
        tally=db.execute("SELECT choice,COUNT(*) n FROM votes WHERE ballot_id=%s GROUP BY choice",(ballot_id,)).fetchall()
        return {"remove_votes":next((x["n"] for x in tally if x["choice"]=="remove"),0),
                "keep_votes":next((x["n"] for x in tally if x["choice"]=="keep"),0),"my_vote":body.choice}

@app.post("/api/ballots/{ballot_id}/resolve")
def resolve_ballot(ballot_id:int,body:ResolveBallotBody,user=Depends(require_admin)):
    if body.decision not in {"approve","reject"}:raise HTTPException(400,"无效处理结果")
    if len(body.note.strip()) < 3:raise HTTPException(400,"处理说明至少填写 3 个字")
    with connect() as db:
        b=db.execute("SELECT * FROM ballots WHERE id=%s FOR UPDATE",(ballot_id,)).fetchone()
        if not b or b["status"]!="open":raise HTTPException(404,"此表决已结束")
        status="approved" if body.decision=="approve" else "rejected"
        if status=="approved":
            db.execute("UPDATE terms SET active=0,updated_at=%s WHERE id=%s",(now(),b["term_id"]))
            db.execute("UPDATE revisions SET status='stale' WHERE term_id=%s AND status='pending'",(b["term_id"],))
        db.execute("UPDATE ballots SET status=%s,closed_at=%s,closed_by=%s,close_note=%s WHERE id=%s",
                   (status,now(),user["id"],body.note.strip(),ballot_id))
        event(db,user["id"],"删除表决"+status,b["term_id"],ballot_id,{"note":body.note.strip()})
        return {"id":ballot_id,"status":status,"active":status!="approved"}

@app.get("/api/admin/users")
def admin_users(user=Depends(require_admin)):
    with connect() as db:
        return {"items":[dict(r) for r in db.execute("SELECT id,username,display_name,role,active,created_at FROM users ORDER BY id")]}

@app.patch("/api/admin/users/{user_id}")
def patch_user(user_id:int,body:UserBody,user=Depends(require_admin)):
    changes=body.model_dump(exclude_none=True)
    if not changes or set(changes)-{"display_name","role","active"}:raise HTTPException(400,"无效用户修改")
    if "role" in changes and changes["role"] not in ROLES:raise HTTPException(400,"无效角色")
    with connect() as db:
        if user_id==user["id"] and changes.get("active") is False:raise HTTPException(400,"不能停用当前账号")
        if not db.execute("SELECT 1 FROM users WHERE id=%s",(user_id,)).fetchone():raise HTTPException(404,"未找到用户")
        # Column names are restricted above. Build assignments from validated keys.
        db.execute("UPDATE users SET "+",".join(f"{k}=%s" for k in changes)+" WHERE id=%s",list(changes.values())+[user_id])
        if changes.get("active") is False:db.execute("DELETE FROM sessions WHERE user_id=%s",(user_id,))
        event(db,user["id"],"管理账号",detail={"user_id":user_id,"fields":list(changes)})
        return {"ok":True}

@app.post("/api/admin/invites")
def create_invite(body:InviteBody,user=Depends(require_admin)):
    if body.role not in {"expert","reviewer"}:raise HTTPException(400,"邀请码只能授予编写者或审定者")
    code=secrets.token_urlsafe(32)
    digest=hashlib.sha256(code.encode()).hexdigest()
    encrypted=invite_cipher().encrypt(code.encode())
    with connect() as db:
        db.execute("""INSERT INTO invites(code_hash,role,created_by,expires_at,created_at)
                      VALUES(%s,%s,%s,%s,%s)""",
                   (digest,body.role,user["id"],int(time.time())+body.hours*3600,now()))
        invite_id=db.execute("""INSERT INTO invite_details(code_hash,code_hint,encrypted_code)
                                VALUES(%s,%s,%s)""",(digest,code[-6:],encrypted)).lastrowid
        event(db,user["id"],"创建邀请码",object_id=invite_id,detail={"role":body.role,"hours":body.hours})
    return {"id":invite_id,"invite":code,"role":body.role,"expires_in_hours":body.hours}


def read_invite_code(cipher, encrypted, digest):
    code=cipher.decrypt(encrypted)
    if not hmac.compare_digest(hashlib.sha256(code).hexdigest(),digest):
        raise InvalidToken
    return code.decode()


@app.get("/api/admin/invites")
def list_invites(status:str="all",page:int=1,limit:int=10,include_codes:bool=False,user=Depends(require_admin)):
    if status not in {"all","unused","used","expired"}:
        raise HTTPException(400,"无效的邀请码状态")
    limit=max(1,min(limit,100))
    stamp=int(time.time())
    state="""CASE WHEN i.used_at IS NOT NULL THEN 'used'
                  WHEN i.expires_at<=%s THEN 'expired' ELSE 'unused' END"""
    with connect() as db:
        counts={"unused":0,"used":0,"expired":0}
        for row in db.execute(f"SELECT {state} state,COUNT(*) n FROM invites i GROUP BY state",(stamp,)):
            counts[row["state"]]=row["n"]
        counts["all"]=sum(counts.values())
        total=counts[status]
        page=max(1,min(page,(total+limit-1)//limit))
        code_columns="d.encrypted_code,d.code_hash," if include_codes else ""
        rows=db.execute(f"""SELECT d.id,d.code_hint,{code_columns}i.role,{state} status,
            UNIX_TIMESTAMP(i.created_at) DIV 1 created_at,i.expires_at,
            UNIX_TIMESTAMP(i.used_at) DIV 1 used_at,creator.display_name created_by,
            member.display_name used_by,member.username used_username
            FROM invites i JOIN invite_details d ON d.code_hash=i.code_hash
            JOIN users creator ON creator.id=i.created_by LEFT JOIN users member ON member.id=d.used_by
            HAVING %s='all' OR status=%s
            ORDER BY i.created_at DESC,d.id DESC LIMIT %s OFFSET %s""",
            (stamp,status,status,limit,(page-1)*limit)).all()
        items=[dict(r) for r in rows]
        if include_codes:
            cipher=invite_cipher()
            displayed=[]
            for item in items:
                encrypted=item.pop("encrypted_code")
                digest=item.pop("code_hash")
                item["invite"]=None
                if encrypted is None:
                    continue
                try:
                    item["invite"]=read_invite_code(cipher,encrypted,digest)
                    displayed.append(item["id"])
                except InvalidToken:
                    # A rotated key must not hide the other records on this page.
                    continue
            if displayed:
                event(db,user["id"],"查看邀请码列表",detail={"invite_ids":displayed})
    return {"items":items,"page":page,"limit":limit,"total":total,"counts":counts}


@app.get("/api/admin/invites/{invite_id}/code")
def reveal_invite(invite_id:int,user=Depends(require_admin)):
    with connect() as db:
        row=db.execute("""SELECT d.encrypted_code,d.code_hash,i.role,i.used_at,i.expires_at
            FROM invite_details d JOIN invites i ON i.code_hash=d.code_hash WHERE d.id=%s""",
            (invite_id,)).first()
        if not row:
            raise HTTPException(404,"未找到邀请码")
        if row["encrypted_code"] is None:
            raise HTTPException(409,"旧版邀请码未保存原码，无法再次查看")
        try:
            code=read_invite_code(invite_cipher(),row["encrypted_code"],row["code_hash"])
        except InvalidToken:
            raise HTTPException(409,"无法读取原码，请检查服务密钥或重新生成邀请码")
        event(db,user["id"],"查看邀请码",object_id=invite_id)
        status="used" if row["used_at"] else "expired" if row["expires_at"]<=int(time.time()) else "unused"
        return {"invite":code,"role":row["role"],"status":status,"expires_at":row["expires_at"]}

@app.get("/api/ballots")
def list_ballots():
    with connect() as db:
        ballots=db.execute("""SELECT b.id,b.term_id,t.name term_name,b.reason,
            COUNT(IF(v.choice='remove',1,NULL)) remove_votes,COUNT(IF(v.choice='keep',1,NULL)) keep_votes
            FROM ballots b JOIN terms t ON t.id=b.term_id LEFT JOIN votes v ON v.ballot_id=b.id
            WHERE b.status='open' GROUP BY b.id ORDER BY b.created_at DESC,b.id DESC""")
        return {"items":[dict(b) for b in ballots]}


@app.get("/api/admin/audit")
def audit(page:int=1,limit:int=100,user=Depends(require_admin)):
    with connect() as db:
        rows=db.execute("""SELECT a.*,u.display_name actor FROM audit a LEFT JOIN users u ON u.id=a.actor_id
          ORDER BY a.id DESC LIMIT %s OFFSET %s""",(max(1,min(limit,200)),(max(page,1)-1)*max(1,min(limit,200)))).fetchall()
        return {"items":[dict(r) for r in rows]}

@app.get("/api/stats")
def stats():
    with connect() as db:
        return {"total":db.scalar("SELECT COUNT(*) FROM terms WHERE active=1"),
          "missing_definitions":db.scalar("SELECT COUNT(*) FROM terms WHERE active=1 AND missing_definition=1"),
          "categories":db.scalar("SELECT COUNT(DISTINCT g.category_code) FROM terms t JOIN topics g ON g.id=t.topic_id WHERE t.active=1"),
          "pending_revisions":db.scalar("SELECT COUNT(*) FROM revisions WHERE status='pending'"),
          "open_ballots":db.scalar("SELECT COUNT(*) FROM ballots WHERE status='open'")}
