from __future__ import annotations

import os
import hashlib
import time
import sys
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from mysql_sandbox import setup_mysql
setup_mysql()
os.environ["SESSION_SECRET"] = "unit-test-secret-that-is-at-least-32-characters-long"
os.environ["ADMIN_USERNAME"] = "root"
os.environ["ADMIN_PASSWORD"] = "a-strong-unit-test-password"
os.environ["ADMIN_DISPLAY_NAME"] = "测试管理员"

from fastapi.testclient import TestClient
from app import app, initialize
from database import connect, now


class CollaborationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ctx = TestClient(app)
        cls.ctx.__enter__()
        cls.admin = TestClient(app)
        assert cls.admin.post("/api/auth/login", json={
            "username": "root", "password": "a-strong-unit-test-password"
        }).status_code == 200
        cls.expert = cls.invited_client("writer", "写作者", "expert")
        cls.other = cls.invited_client("peer", "协作者", "expert")
        cls.reviewer = cls.invited_client("reviewer", "审定者", "reviewer")

    @classmethod
    def tearDownClass(cls):
        cls.ctx.__exit__(None, None, None)

    @classmethod
    def invited_client(cls, username, display_name, role):
        result = cls.admin.post("/api/admin/invites", json={"role": role})
        assert result.status_code == 200, result.text
        client = TestClient(app)
        assert client.post("/api/auth/register", json={
            "invite": result.json()["invite"], "username": username,
            "display_name": display_name, "password": "teacher-password-123"
        }).status_code == 200
        assert client.post("/api/auth/login", json={
            "username": username, "password": "teacher-password-123"
        }).status_code == 200
        return client

    def test_all_topic_members_and_filters(self):
        categories = self.expert.get("/api/hierarchy").json()["categories"]
        checked = 0
        self.assertEqual(len(categories), 14)
        for name, category in categories.items():
            for group in category["groups"]:
                with self.subTest(group=group["name"], category=name):
                    response = self.expert.get("/api/terms", params={"group_id": group["id"], "limit": 100})
                    self.assertEqual(response.status_code, 200)
                    data = response.json()
                    self.assertEqual(data["group_category"], name)
                    self.assertEqual(data["total"], group["count"])
                    self.assertEqual([t["id"] for t in data["items"]], sorted(group["term_ids"]))
                    self.assertTrue(all(t["category"] == name for t in data["items"]))
                    checked += 1
        self.assertEqual(checked, 127)
        for category in categories.values():
            names=[g["name"] for g in category["groups"]]
            self.assertEqual(len(names), len(set(names)))
            self.assertFalse(any("与" in name or "、" in name for name in names))
        result = self.expert.get("/api/terms", params={"group_id": 123, "q": "交易笔数"}).json()
        self.assertEqual(result["group_reviews"], [])
        self.assertEqual([x["id"] for x in result["items"]], [1655])
        term = self.expert.get("/api/terms/589").json()
        self.assertTrue(term["classification_reason"])
        self.assertEqual(term["group"]["id"], 126)

    def test_classification_provenance(self):
        targets={530:125,554:127,589:126,590:126,623:127,1200:99,1553:121,
                 1579:87,1580:6,1596:24,1651:123,1655:123,1663:120}
        for i,topic in targets.items():
            term=self.expert.get(f"/api/terms/{i}").json()
            self.assertEqual(term["group"]["id"],topic)
            self.assertTrue(term["classification_reason"])
            self.assertIsNone(term["classification_review"])
            self.assertEqual(term["source"]["category"],term["category"])
        self.assertFalse(self.expert.get("/api/terms/623").json()["definition"])
        with connect() as db:
            self.assertEqual(db.scalar("""SELECT COUNT(*) FROM terms t JOIN topics g ON t.topic_id=g.id
                JOIN categories c ON g.category_code=c.code JOIN term_sources s ON t.id=s.term_id
                WHERE CONCAT(c.code,' ',c.name)=s.source_json->>'$.category'"""),1682)

    def test_catalog_revision_history_ballot_and_permissions(self):
        catalog = self.expert.get("/api/terms?limit=1").json()
        self.assertEqual(catalog["total"], 1682)
        self.assertEqual(len(catalog["categories"]), 14)
        hierarchy = self.expert.get("/api/hierarchy")
        data = hierarchy.json()
        groups = {g["id"]: g for c in data["categories"].values() for g in c["groups"]}
        assigned = [i for g in groups.values() for i in g["term_ids"]]
        self.assertEqual(sorted(assigned), list(range(1, 1683)))
        self.assertEqual(data["total_groups"], sum(g["kind"] == "topic" for g in groups.values()))
        self.assertTrue(all(g["kind"]=="topic" for g in groups.values()))
        self.assertEqual(data["review_items"],{})
        self.assertIn(1000, groups[65]["term_ids"])
        self.assertIn(1478, groups[114]["term_ids"])
        self.assertIn(1361, groups[134]["term_ids"])
        self.assertEqual(groups[123]["term_ids"],[1651,1655])
        self.assertEqual(groups[125]["term_ids"],[530])
        self.assertEqual(groups[127]["term_ids"],[554,623])
        self.assertIn(1580,groups[6]["term_ids"])
        self.assertEqual(groups[65]["kind"], "topic")
        middle = groups[65]
        grouped = self.expert.get(f"/api/terms?group_id={middle['id']}")
        self.assertEqual(grouped.status_code, 200)
        self.assertEqual(grouped.json()["group_id"], middle["id"])
        self.assertEqual(grouped.json()["total"], middle["count"])
        self.assertEqual({t["id"] for t in grouped.json()["items"]}, set(middle["term_ids"]))
        duplicate = self.expert.get("/api/terms?q=数据目录&limit=100").json()["items"]
        self.assertIn(1098, [t["id"] for t in duplicate])
        self.assertIn(1610, [t["id"] for t in duplicate])

        original = self.expert.get("/api/terms/1341").json()
        self.assertEqual(original["version"], 1)
        a = self.expert.post("/api/terms/1341/revisions", json={
            "changes": {"definition": "第一份并行修订，等待审定。"},
            "reason": "第一位专家提出具体修改建议，保留原有含义。"
        })
        b = self.other.post("/api/terms/1341/revisions", json={
            "changes": {"definition": "第二份并行修订，体现另一观点。"},
            "reason": "第二位专家提交独立意见，供共同审阅讨论。"
        })
        self.assertEqual(a.status_code, 200, a.text)
        self.assertEqual(b.status_code, 200, b.text)
        self.assertEqual(self.reviewer.get("/api/terms/1341/revisions").json()["items"].__len__(), 2)
        self.assertEqual(self.reviewer.get("/api/terms/1341").json()["definition"], original["definition"])
        approval = self.reviewer.post(f"/api/revisions/{a.json()['id']}/decision", json={
            "decision": "approve", "note": "已核对出处并通过。"
        })
        self.assertEqual(approval.status_code, 200, approval.text)
        published = self.expert.get("/api/terms/1341").json()
        self.assertEqual(published["version"], 2)
        self.assertEqual(published["definition"], "第一份并行修订，等待审定。")
        self.assertEqual(self.reviewer.get("/api/stats").json()["pending_revisions"], 0)
        self.assertEqual(self.reviewer.get("/api/revisions?status=stale").json()["total"], 1)
        old_draft = self.other.post("/api/terms/1341/revisions", json={
            "base_version": 1, "changes": {"definition": "编辑期间已经有另一稿获批。"},
            "reason": "核验编辑期间发生的并发更新。"
        })
        self.assertEqual(old_draft.status_code, 409)
        stale = self.reviewer.post(f"/api/revisions/{b.json()['id']}/decision", json={
            "decision": "approve", "note": "此稿基于旧版，不予直接发布。"
        })
        self.assertEqual(stale.status_code, 409)
        self.assertEqual(self.reviewer.get("/api/revisions?status=stale").json()["total"], 1)
        history = self.expert.get("/api/terms/1341/history").json()["items"]
        self.assertEqual([x["version"] for x in history], [1, 2])
        self.assertIn("version", history[0])

        returned = self.expert.post("/api/terms/1341/revisions", json={
            "changes": {"aliases": "高质量数据集合（待核对）"},
            "reason": "补充原表中的其他名称并说明采用依据。"
        }).json()
        denied = self.expert.post(f"/api/revisions/{returned['id']}/decision", json={
            "decision": "approve", "note": "不能自行审定此修订。"
        })
        self.assertEqual(denied.status_code, 403)
        self.assertEqual(self.reviewer.post(f"/api/revisions/{returned['id']}/decision", json={
            "decision": "return", "note": "请补充名称对应的来源依据。"
        }).status_code, 200)
        resubmit = self.expert.post("/api/terms/1341/revisions", json={
            "changes": {"aliases": "高质量数据集合（经来源核对）"},
            "reason": "按审定意见补充别名来源。", "parent_revision_id": returned["id"]
        })
        self.assertEqual(resubmit.status_code, 200, resubmit.text)

        ballot = self.expert.post("/api/terms/1610/ballots", json={
            "reason": "此条目与其他数据目录词条重复，需要专家比较条目范围后讨论。"
        })
        self.assertEqual(ballot.status_code, 200, ballot.text)
        tally = self.other.post(f"/api/ballots/{ballot.json()['id']}/vote", json={"choice": "keep"}).json()
        self.assertEqual(tally["keep_votes"], 1)
        rejected = self.admin.post(f"/api/ballots/{ballot.json()['id']}/resolve", json={
            "decision": "reject", "note": "同名词条范围不同，维持原表记录。"
        })
        self.assertEqual(rejected.status_code, 200)
        self.assertEqual(self.expert.get("/api/terms?limit=1").json()["total"], 1682)

    def test_invite_list_and_retrieval(self):
        path="/api/admin/invites"
        issued=self.admin.post(path,json={"role":"reviewer"}).json()
        code=issued["invite"]
        reveal=f"{path}/{issued['id']}/code"
        for client,expected in ((TestClient(app),401),(self.expert,403),(self.reviewer,403)):
            self.assertEqual(client.get(path).status_code,expected)
            self.assertEqual(client.get(path+"?include_codes=true").status_code,expected)
            self.assertEqual(client.get(reveal).status_code,expected)
        page=self.admin.get(path+"?status=unused&limit=1")
        self.assertEqual(page.status_code,200)
        self.assertNotIn(code,page.text)
        self.assertNotIn("code_hash",page.text)
        full=self.admin.get(path+"?status=unused&include_codes=true")
        self.assertEqual(full.json()["items"][0]["invite"],code)
        self.assertEqual(full.headers["Cache-Control"],"no-store")
        self.assertNotIn("code_hash",full.text)
        self.assertNotIn("encrypted_code",full.text)
        item=page.json()["items"][0]
        self.assertEqual((item["id"],item["code_hint"],item["status"]),(issued["id"],code[-6:],"unused"))
        self.assertEqual(self.admin.get(reveal).json()["invite"],code)
        body={"invite":code,"username":"newreview","password":"newreview-password-123","display_name":"新审定者"}
        self.assertEqual(TestClient(app).post("/api/auth/register",json=body).status_code,200)
        self.assertEqual(TestClient(app).post("/api/auth/register",json=body).status_code,400)
        expired=self.admin.post(path,json={"role":"expert"}).json()
        with connect() as db:
            db.execute("""UPDATE invites i JOIN invite_details d ON i.code_hash=d.code_hash
                SET i.expires_at=%s WHERE d.id IN (%s,%s)""",(int(time.time())-1,issued["id"],expired["id"]))
            db.execute("""INSERT INTO invites(code_hash,role,created_by,expires_at,created_at)
                VALUES(%s,'expert',%s,%s,%s)""",(hashlib.sha256(b"legacy-invite-for-test").hexdigest(),
                self.admin.get("/api/me").json()["user"]["id"],int(time.time())+3600,now()))
        initialize()
        initialize()
        used=self.admin.get(path+"?status=used&limit=1").json()
        self.assertEqual(used["items"][0]["used_by"],"新审定者")
        self.assertEqual(used["items"][0]["used_username"],"newreview")
        self.assertEqual(used["items"][0]["status"],"used")
        self.assertIsNotNone(used["items"][0]["used_at"])
        self.assertEqual(self.admin.get(reveal).json()["status"],"used")
        self.assertEqual(self.admin.get(path+"?status=expired").json()["items"][0]["id"],expired["id"])
        self.assertEqual(self.admin.get(path+"?status=used&limit=1&page=2").json()["page"],2)
        legacy=self.admin.get(path+"?status=unused").json()["items"][0]
        self.assertIsNone(legacy["code_hint"])
        records=self.admin.get(path+"?include_codes=true").json()["items"]
        codes={r["id"]:r["invite"] for r in records}
        self.assertIsNone(codes[legacy["id"]])
        self.assertEqual(codes[expired["id"]],expired["invite"])
        self.assertEqual(codes[issued["id"]],code)
        self.assertEqual(self.admin.get(f"{path}/{legacy['id']}/code").status_code,409)
        self.assertNotIn(code,self.admin.get("/api/admin/audit").text)

    def test_noop_and_deletion(self):
        path = "/api/terms/1"
        original = self.expert.get(path).json()
        noop = self.expert.post(path + "/revisions", json={
            "changes": {"name": original["name"]}, "reason": "验证重复修改被拦截。"
        })
        self.assertEqual(noop.status_code, 400)
        pending = self.expert.post(path + "/revisions", json={
            "changes": {"definition": "提交后词条被移除。"}, "reason": "核验移除后的申请状态。"
        })
        self.assertEqual(pending.status_code, 200)
        ballot = self.expert.post(path + "/ballots", json={"reason": "测试移出目录后能否保留各条历史记录。"}).json()
        for decision in ("approve","reject"):
            for client in (self.expert,self.reviewer):
                denied=client.post(f"/api/ballots/{ballot['id']}/resolve",json={"decision":decision,"note":"测试权限。"})
                self.assertEqual(denied.status_code,403)
        self.assertTrue(self.expert.get(path).json()["active"])
        result = self.admin.post(f"/api/ballots/{ballot['id']}/resolve", json={
            "decision": "approve", "note": "测试库确认移除。"
        })
        self.assertEqual(result.status_code, 200)
        self.assertFalse(self.expert.get(path).json()["active"])
        matrix = self.expert.get("/api/hierarchy").json()["categories"]
        db_general = matrix["07.01.01 数据库通论"]
        self.assertEqual(db_general["count"], 234)
        group = next(g for g in db_general["groups"] if g["id"] == 122)
        self.assertNotIn(1, group["term_ids"])
        self.assertEqual(self.expert.get("/api/terms?group_id=122").json()["total"], group["count"])
        self.assertEqual(self.expert.get(path + "/revisions").json()["items"][0]["status"], "stale")

    def test_reference_edits_and_parallel_publish(self):
        path = "/api/terms/2"
        references = "第一条文献 📚\n\n第二条文献"
        for value in (references, ""):
            draft = self.expert.post(path+"/revisions", json={
                "changes":{"references":value}, "reason":"检查参考文献分行保存与清空。"
            })
            self.assertEqual(draft.status_code, 200)
            result = self.reviewer.post(f"/api/revisions/{draft.json()['id']}/decision",
                json={"decision":"approve","note":"参考文献核实通过。"})
            self.assertEqual(result.status_code, 200)
            self.assertEqual(self.expert.get(path).json()["references"], value)
        self.assertEqual(self.expert.get(path+"/history").json()["items"][1]["references"], references)
        barrier = Barrier(2)
        drafts = [client.post(path+"/revisions", json={"changes":{"definition":text},
                  "reason":"并行审定的数据库一致性检查。"}).json()["id"]
                  for client,text in [(self.expert,"第一稿"),(self.other,"第二稿")]]
        def publish(client, draft_id):
            barrier.wait(timeout=10)
            return client.post(f"/api/revisions/{draft_id}/decision",
                               json={"decision":"approve","note":"并行发布演练。"}).status_code
        with ThreadPoolExecutor(max_workers=2) as pool:
            statuses = list(pool.map(publish,[self.admin,self.reviewer],drafts))
        self.assertEqual(sorted(statuses),[200,409])
        self.assertEqual(self.expert.get(path).json()["version"],4)

    def test_vote_update_and_single_open_ballot(self):
        path="/api/terms/3/ballots"
        body={"reason":"检查重复发起表决以及改票后的计数。"}
        ballot=self.expert.post(path,json=body).json()
        self.assertEqual(self.other.post(path,json=body).status_code,409)
        for choice in ("remove","keep","keep"):
            tally=self.other.post(f"/api/ballots/{ballot['id']}/vote",json={"choice":choice}).json()
        self.assertEqual((tally["remove_votes"],tally["keep_votes"]),(1,1))

    def test_personal_revision_notifications(self):
        inbox="/api/me/notifications"
        guest=TestClient(app)
        self.assertEqual(guest.get(inbox).status_code,401)
        author=self.invited_client("noticewriter","审定通知测试","expert")
        term_path="/api/terms/1682/revisions"
        for decision,state in (("return","returned"),("reject","rejected"),("approve","approved")):
            rid=author.post(term_path,json={"changes":{"definition":"修订提醒测试内容"},"reason":"检查审定结果通知"}).json()["id"]
            self.assertEqual(author.get(inbox).json()["unread"],0)
            url=f"/api/revisions/{rid}/decision"
            body={"decision":decision,"note":"通知测试意见。"}
            self.assertEqual(self.reviewer.post(url,json=body).status_code,200)
            self.assertEqual(self.reviewer.post(url,json=body).status_code,409)
            data=author.get(inbox).json()
            self.assertEqual(data["unread"],1)
            item=data["items"][0]
            self.assertEqual((item["revision_id"],item["term_id"],item["status"],item["note"]),
                             (rid,1682,state,body["note"]))
            mark=f"{inbox}/{rid}/read"
            self.assertEqual(guest.post(mark).status_code,401)
            for other in (self.reviewer,self.expert,self.admin):
                self.assertNotIn(rid,[n["revision_id"] for n in other.get(inbox).json()["items"]])
                self.assertEqual(other.post(mark).status_code,404)
            self.assertEqual(author.get(inbox).json()["unread"],1)
            self.assertEqual(author.post(mark).status_code,200)
            self.assertEqual(author.post(mark).status_code,200)
            self.assertEqual(author.get(inbox).json()["unread"],0)
        self.assertEqual(len(author.get(inbox).json()["items"]),3)

    def test_return_resubmit_and_reject(self):
        path="/api/terms/1341/revisions"
        body={"changes":{"definition":"第一稿，补充定义。"},"reason":"请审定本次修改。"}
        original=self.expert.get("/api/terms/1341").json()
        first=self.expert.post(path,json=body).json()["id"]
        def decide(rid,decision):
            return self.reviewer.post(f"/api/revisions/{rid}/decision",
                                      json={"decision":decision,"note":"修改建议或依据。"})
        self.assertEqual(decide(first,"return").json()["status"],"returned")
        def drafts(client,status):
            return client.get("/api/revisions",params={"mine":True,"status":status}).json()
        self.assertEqual(drafts(self.expert,"returned")["to_edit"],1)
        self.assertEqual(drafts(self.other,"returned")["total"],0)
        body.update(parent_revision_id=first,changes={"definition":"第二稿，按意见已核对。"})
        self.assertEqual(self.other.post(path,json=body).status_code,400)
        barrier=Barrier(2)
        def submit(_):
            barrier.wait(timeout=10)
            return self.expert.post(path,json=body).status_code
        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertEqual(sorted(pool.map(submit,[1,2])),[200,409])
        self.assertEqual(drafts(self.expert,"returned")["total"],0)
        self.assertEqual(drafts(self.expert,"pending")["to_edit"],0)
        old=drafts(self.expert,"resubmitted")["items"][0]
        self.assertEqual((old["id"],old["recorded_status"]),(first,"returned"))
        second=old["next_revision_id"]
        self.assertEqual(decide(second,"reject").json()["status"],"rejected")
        self.assertEqual(decide(second,"approve").status_code,409)
        self.assertEqual(self.expert.post(path,json={**body,"parent_revision_id":second}).status_code,400)
        self.assertEqual(drafts(self.expert,"rejected")["items"][0]["parent_revision_id"],first)
        term=self.expert.get("/api/terms/1341").json()
        self.assertEqual((term["version"],term["definition"]),(original["version"],original["definition"]))

    def test_returned_version_expires(self):
        path="/api/terms/2/revisions"
        body={"changes":{"definition":"退回后版本变化。"},"reason":"请核对定义表述。"}
        first=self.expert.post(path,json=body).json()["id"]
        self.reviewer.post(f"/api/revisions/{first}/decision",json={"decision":"return","note":"补充依据。"})
        other=self.other.post(path,json={**body,"changes":{"definition":"另一稿发布。"}}).json()["id"]
        self.assertEqual(self.reviewer.post(f"/api/revisions/{other}/decision",
                         json={"decision":"approve","note":"同意发布。"}).status_code,200)
        expired=self.expert.get("/api/revisions?mine=1&status=stale").json()
        self.assertEqual(expired["to_edit"],0)
        record=next(r for r in expired["items"] if r["id"]==first)
        self.assertEqual((record["recorded_status"],record["reviewer_note"]),("returned","补充依据。"))
        self.assertEqual(self.expert.post(path,json={**body,"parent_revision_id":first}).status_code,409)

    def test_role_restrictions_and_origin_check(self):
        guest = TestClient(app)
        public_term = guest.get("/api/terms/1341").json()
        self.assertNotIn("review_note", public_term["source"])
        self.assertEqual(guest.get("/api/terms/1341/history").status_code, 401)
        response = self.expert.post("/api/admin/invites", json={"role":"admin"})
        self.assertEqual(response.status_code, 403)
        cross = self.expert.post("/api/terms/1341/revisions", headers={"Origin":"https://unexpected.example"},
            json={"changes":{"definition":"错误来源测试文本。"},"reason":"这项请求应在跨域检查时被拒绝。"})
        self.assertEqual(cross.status_code, 403)
        as_admin = self.admin.get("/api/admin/users")
        self.assertEqual(as_admin.status_code, 200)


if __name__ == "__main__":
    unittest.main()
