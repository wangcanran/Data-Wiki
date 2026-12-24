"""Run the complete UI against an isolated local server and temporary MySQL database."""
from __future__ import annotations
import os, socket, subprocess, sys, time
from mysql_sandbox import setup_mysql
from pathlib import Path

import requests
from playwright.sync_api import sync_playwright

root=Path(__file__).resolve().parents[1]
setup_mysql()
env=os.environ.copy()
env.update({
    "SESSION_SECRET":"browser-test-secret-value-more-than-thirty-two-chars",
    "ADMIN_USERNAME":"admin","ADMIN_PASSWORD":"administrator-password-456",
    "ADMIN_DISPLAY_NAME":"管理人员","COOKIE_SECURE":"false"
})
with socket.socket() as s:
    s.bind(("127.0.0.1",0));port=s.getsockname()[1]
base=f"http://127.0.0.1:{port}"
proc=subprocess.Popen([sys.executable,"-m","uvicorn","app:app","--host","127.0.0.1","--port",str(port)],
                     cwd=root,env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
try:
    for _ in range(100):
        try:
            if requests.get(base+"/health",timeout=.3).ok:break
        except requests.RequestException:time.sleep(.15)
    else:raise RuntimeError("local server did not start")
    admin=requests.Session()
    assert admin.post(base+"/api/auth/login",json={"username":"admin","password":env["ADMIN_PASSWORD"]}).ok
    def add_user(username,name,role):
        invitation=admin.post(base+"/api/admin/invites",json={"role":role}).json()["invite"]
        registered=requests.post(base+"/api/auth/register",json={"invite":invitation,"username":username,
          "display_name":name,"password":"member-password-123"})
        assert registered.ok,registered.text
    add_user("expert","编写专家","expert")
    add_user("reviewer","审定专家","reviewer")
    with sync_playwright() as p:
        browser=p.chromium.launch(executable_path=r"C:\Program Files\Google\Chrome\Application\chrome.exe",headless=True)
        page=browser.new_page(viewport={"width":1440,"height":960})
        page.set_default_timeout(6000)
        errors=[]
        page.on("pageerror",lambda exc:errors.append(str(exc)))
        page.goto(base,wait_until="networkidle")
        manager=browser.new_page(viewport={"width":1280,"height":900})
        manager.set_default_timeout(7000)
        manager.on("pageerror",lambda exc:errors.append(str(exc)))
        manager.goto(base,wait_until="networkidle")
        manager.locator("#account").click()
        manager.locator("#account-menu [data-login]").click()
        manager.locator('[name="username"]').fill("admin")
        manager.locator('[name="password"]').fill(env["ADMIN_PASSWORD"])
        manager.locator("[data-loginsubmit]").click()
        manager.locator("#account").filter(has_text="管理员").click()
        manager.locator("[data-admin]").click()
        manager.locator(".invite-table").wait_for()
        assert manager.locator(".invite-table tbody tr").count()==2
        manager.locator("#invite-role").select_option("reviewer")
        manager.locator("[data-invite]").click()
        code=manager.locator("#invite-code").input_value()
        assert len(code)>30
        manager.locator("[data-close]").click()
        manager.locator("#invite-code").wait_for(state="detached")
        manager.reload()
        manager.locator("[data-invite-filter=unused]").click()
        manager.locator('#invite-list[data-status="unused"]').wait_for()
        assert manager.locator(".invite-table tbody tr").count()==1
        assert manager.locator(".invite-value").inner_text()==code
        manager.evaluate("()=>Object.defineProperty(navigator,'clipboard',{value:{writeText:async v=>{window.copied=v}}})")
        manager.locator("[data-copy-row]").click()
        assert manager.evaluate("()=>window.copied===document.querySelector('.invite-value').textContent")
        registrations=[]
        def track_registration(request):
            if request.url==base+"/api/auth/register" and request.method=="POST":
                registrations.append(set(request.post_data_json))
        page.on("request",track_registration)
        page.locator("#account").click()
        page.locator("#account-menu [data-register]").click()
        form=page.locator("#auth-form")
        form.locator('[name="invite"]').fill(code)
        form.locator('[name="username"]').fill("newreview")
        form.locator('[name="display_name"]').fill("新增审定者")
        password=form.locator('[name="password"]')
        confirmation=form.locator('#confirm-password[type="password"]')
        password.fill("newreview-password-123")
        form.locator("[data-regsubmit]").click()
        assert confirmation.evaluate("el=>el.validity.valueMissing && el===document.activeElement")
        confirmation.fill("newreview-password-123 ")
        form.locator("[data-regsubmit]").click()
        assert "两次输入的密码不一致" in page.locator("#dialog-error").inner_text()
        assert confirmation.evaluate("el=>el===document.activeElement")
        password.fill("newreview-password-456")
        assert not page.locator("#dialog-error").text_content()
        confirmation.press("Enter")
        assert "两次输入的密码不一致" in page.locator("#dialog-error").inner_text()
        assert not registrations
        confirmation.fill("newreview-password-456")
        assert not page.locator("#dialog-error").text_content()
        confirmation.press("Enter")
        form.locator("[data-loginsubmit]").wait_for()
        assert form.locator('input[type="password"]').count()==1
        assert registrations==[{"invite","username","display_name","password"}]
        page.remove_listener("request",track_registration)
        page.locator("#dialog [data-close]").click()
        page.mouse.move(0,0)  # Keep the pointer off the matrix when testing its default colors.
        print("Verified registration password confirmation, mismatch handling and single submission.")
        manager.locator("[data-refresh-invites]").click()
        manager.locator("#invite-list .empty").wait_for()
        manager.locator("[data-invite-filter=used]").click()
        manager.locator(".invite-table tr").filter(has_text="新增审定者").wait_for()
        assert manager.locator(".invite-table tbody tr").count()==3
        assert manager.locator(".invite-value").first.inner_text()==code
        assert manager.locator("[data-copy-row]").count()==0
        for width in (320,390,760,961,1280):
            manager.set_viewport_size({"width":width,"height":900})
            assert manager.evaluate("document.documentElement.scrollWidth<=innerWidth"),width
            assert manager.locator(".invite-value").evaluate_all("els=>els.every(el=>el.scrollWidth<=el.clientWidth+1 && el.scrollHeight<=el.clientHeight+1)"),width
        manager.locator("[data-invite-filter=expired]").click()
        manager.locator("#invite-list .empty").wait_for()
        legacy=admin.post(base+"/api/admin/invites",json={"role":"reviewer"}).json()
        sys.path.insert(0,str(root))
        from database import connect
        with connect() as db:
            assert db.scalar("SELECT DATABASE()").startswith("wiki_test_")
            db.execute("UPDATE invite_details SET code_hint=NULL,encrypted_code=NULL WHERE id=%s",(legacy["id"],))
        manager.locator("#invite-role").select_option("expert")
        manager.locator("[data-invite-filter=all]").click()
        manager.locator("[data-new-role]").click()
        manager.locator("#invite-code").wait_for()
        assert manager.locator("#invite-code").input_value()!=legacy["invite"]
        assert "审定者" in manager.locator("#dialog").inner_text()
        manager.locator("[data-close]").click()
        assert requests.post(base+"/api/auth/register",json={"invite":legacy["invite"],"username":"legacyuser",
            "display_name":"旧版受邀人","password":"legacy-account-password"}).ok
        print("Verified admin invitation history, viewing, copy action, registration and status filters.")
        assert page.locator(".category-matrix .matrix-tile").count()==14
        assert page.locator(".matrix-tile").evaluate_all("tiles=>tiles.every(t=>getComputedStyle(t).backgroundColor==='rgb(255, 255, 255)')")
        area_check="""el=>{const box=el.getBoundingClientRect(),tiles=[...el.querySelectorAll('.matrix-tile')],total=tiles.reduce((n,t)=>n+Number(t.querySelector('span').textContent.split(' ')[0]),0);return Math.max(...tiles.map(t=>{const r=t.getBoundingClientRect(),n=Number(t.querySelector('span').textContent.split(' ')[0]);return Math.abs((r.width*r.height)/(box.width*box.height)-n/total)}))}"""
        assert page.locator(".category-matrix").evaluate(area_check)<.015
        assert page.locator(".stat").nth(0).inner_text().startswith("1,682")
        hierarchy=requests.get(base+"/api/hierarchy",timeout=5).json()
        for width in (320,390,760,768,961,1101,1280,1440):
            page.set_viewport_size({"width":width,"height":920})
            page.evaluate("()=>new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(()=>done(true))))")
            assert page.locator(".category-matrix").evaluate(area_check)<.015,width
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth"),width
            clipped=page.locator(".matrix-tile").evaluate_all("""tiles=>tiles.filter(t=>
              [...t.children].some(el=>el.getBoundingClientRect().bottom>t.getBoundingClientRect().bottom+1)
              ||t.scrollWidth>t.clientWidth+1).map(t=>t.innerText)""")
            assert not clipped,(width,clipped)
        assert page.locator(".stat").nth(2).inner_text().startswith(str(hierarchy["total_groups"]))
        for category in hierarchy["categories"].values():
            group_id=category["groups"][0]["id"]
            page.locator(".category-matrix .matrix-tile").filter(has_text=category["name"].split(" ",1)[1]).click()
            page.locator(f".middle-matrix [data-group='{group_id}']").wait_for()
            for width in (320,390,768,1101,1440):
                page.set_viewport_size({"width":width,"height":920})
                page.evaluate("()=>new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(()=>done(true))))")
                assert page.locator(".middle-matrix").evaluate(area_check)<.01,(category["name"],width)
                clipped=page.locator(".middle-matrix .matrix-tile").evaluate_all("""tiles=>tiles.filter(t=>{
                  const label=t.querySelector('b');
                  return label.scrollHeight>label.clientHeight+1 || t.scrollWidth>t.clientWidth+1 ||
                    t.scrollHeight>t.clientHeight+1
                }).map(t=>t.dataset.label)""")
                assert not clipped,(width,clipped)
            page.locator(".crumb [data-go=home]").click()
        print("Verified all 14 category matrices at 5 screen widths.")
        page.locator(".category-matrix .matrix-tile").filter(has_text="大数据治理").click()
        page.get_by_role("heading",name="大数据治理",exact=True).wait_for()
        expected=hierarchy["categories"]["07.02.05 大数据治理"]["groups"]
        assert page.locator(".middle-matrix .matrix-tile").count()==len(expected)
        assert page.locator(".middle-matrix").evaluate(area_check)<.025
        group=page.locator(".middle-matrix .matrix-tile").first
        group_count=int(group.locator("span").inner_text().split()[0])
        group_name=group.locator("b").inner_text()
        group.click()
        page.get_by_role("heading",name=group_name,exact=True).wait_for()
        assert page.locator("#listbody .term-row").count()==min(group_count,50)
        page.goto(base+"/#group/123")
        page.get_by_role("heading",name="数据交易",exact=True).wait_for()
        assert not page.locator(".review-note").count()
        assert page.locator("#listbody a[href='#term/1651']").count()==1
        page.locator("#q").fill("交易笔数")
        page.locator('#q[value="交易笔数"]').wait_for()
        assert page.locator("#cat").input_value()=="group/123"
        assert not page.locator(".review-note").count()
        assert page.locator("#listbody .term-row").count()==1
        page.locator("#st").select_option("missing")
        page.locator("#listbody .empty").wait_for()
        assert "#group/123?" in page.url and not page.locator(".review-note").count()
        page.locator("#st").select_option("complete")
        page.locator("#listbody a[href='#term/1655']").click()
        page.locator(".classification-reason summary").click()
        assert "3.5.21" in page.locator(".classification-reason").inner_text()
        assert "数据库通论" in page.locator(".crumb").inner_text()
        page.locator(".crumb [data-group='123']").click()
        page.locator("#cat").wait_for()
        assert page.locator("#listbody .term-row").count()==2
        page.locator(".crumb [data-matrix-category]").click()
        page.locator(".middle-matrix [data-group='123']").wait_for()
        page.goto(base+"/#term/589")
        page.locator(".crumb [data-group='126']").wait_for()
        page.locator(".classification-reason summary").click()
        page.locator(".classification-reason").filter(has_text="事务执行耗时").wait_for()
        topic=next(g for c in hierarchy["categories"].values() for g in c["groups"] if g["id"]==126)
        peers=page.locator(".peers a").evaluate_all("links=>links.map(a=>Number(a.hash.split('/')[1]))")
        assert peers and set(peers)<=set(topic["term_ids"])-{589}
        page.goto(base+"/#term/1341")
        page.get_by_role("heading",name="高质量数据集",exact=True).wait_for()
        page.locator(".crumb [data-category]").click()
        page.get_by_role("heading",name="大数据治理",exact=True).wait_for()
        assert page.locator("#listbody .term-row").count()==50
        assert page.locator("#cat").input_value()=="07.02.05 大数据治理"
        page.locator("#cat").select_option("")
        page.get_by_role("heading",name="全部词条",exact=True).wait_for()
        page.locator("#q").fill("数据沙")
        page.locator('#listbody a[href="#term/1682"]').wait_for()
        assert page.locator("#q").evaluate("el=>el===document.activeElement")
        page.keyboard.insert_text("箱")
        page.locator('#q[value="数据沙箱"]').wait_for()
        link=page.locator('#listbody a[href="#term/1682"]')
        link.wait_for()
        link.click()
        page.get_by_role("heading",name="数据沙箱").wait_for()
        assert page.locator("h1").inner_text()=="数据沙箱"
        page.get_by_role("button",name="登录后申请修订",exact=True).click()
        page.locator('[name="username"]').fill("expert")
        page.locator('[name="password"]').fill("member-password-123")
        page.locator('[name="password"]').press("Enter")
        page.get_by_text("申请修订",exact=True).click()
        page.locator('[name="definition"]').fill("在本地试运行中由专家提交的定义，待审定通过。")
        page.locator("[data-preview]").click()
        page.locator("#reason").fill("依据项目讨论记录，补充定义的使用边界，提交审定。")
        final_definition="在本地试运行中由专家提交的定义，重新核对后审定。"
        page.locator('[name="definition"]').fill(final_definition)
        assert page.locator("[data-submitrev]").is_disabled()
        page.locator("[data-preview]").click()
        assert page.locator(".preview-change .new").inner_text()==final_definition
        assert page.locator("#reason").input_value().startswith("依据项目")
        page.locator("[data-submitrev]").click()
        page.locator(".revision-card.pending").wait_for()
        page.locator("#pending-count").filter(has_text="1").wait_for()
        page.locator("[data-propose]").click()
        page.locator("#why").fill("这是一次用于验证删除与保留的投票测试。")
        page.locator("[data-sendballot]").click()
        page.locator("[data-vote=keep]").wait_for()
        page.locator("#account").click();page.locator("#account-menu [data-logout]").click()
        page.get_by_role("button",name="登录后申请修订",exact=True).click()
        page.locator('[name="username"]').fill("reviewer")
        page.locator('[name="password"]').fill("member-password-123")
        page.locator("[data-loginsubmit]").click()
        page.locator("#account").get_by_text("审定专家",exact=False).wait_for()
        rev=page.locator(".revision-card")
        rev.first.wait_for()
        assert not page.locator("[data-resolve]").count()
        assert rev.count()==1 and rev.get_by_text("通过并发布").count()==1
        page.locator("[data-page=revisions]").click()
        page.locator("[data-term='1682']").wait_for()
        assert page.locator(".revision-field .new").inner_text()==final_definition
        page.locator("#toast.show").wait_for(state="detached")
        page.screenshot(path=str(root/"visual_review.png"))
        page.locator("[data-term='1682']").click()
        page.locator("#discussion").wait_for()
        assert rev.locator("[data-dec]").is_disabled()
        rev.locator('[value="approve"]').check()
        rev.locator("textarea").fill("定义边界明确，同意发布。")
        rev.get_by_text("确认发布").click()
        page.locator("#main").get_by_text("当前版本 v2").wait_for()
        page.locator('[data-history]').first.click()
        page.locator(".history-item").first.wait_for()
        assert page.get_by_text("审定意见",exact=False).count()
        assert not page.locator("[data-edit]").count()
        page.locator(".head-actions [data-term]").click()
        page.locator(".article").wait_for()
        assert page.locator(".value").inner_text()==final_definition
        page.locator("[data-page=revisions]").click()
        page.locator("#revision-status").select_option("approved")
        page.locator(".revision-card.approved").wait_for()
        assert page.locator(".revision-field .new").inner_text()==final_definition
        page.locator("#revision-status").select_option("returned")
        page.get_by_text("当前状态下没有修订申请").wait_for()
        assert "status=returned" in page.url
        writer=browser.new_page(viewport={"width":390,"height":844})
        writer.set_default_timeout(6000)
        writer.on("pageerror",lambda exc:errors.append(str(exc)))
        writer.goto(base+"/#term/1682",wait_until="networkidle")
        writer.locator("#account").click()
        writer.locator("#account-menu [data-login]").click()
        writer.locator('[name="username"]').fill("expert")
        writer.locator('[name="password"]').fill("member-password-123")
        writer.locator("[data-loginsubmit]").click()
        writer.locator("[data-edit]").click()
        writer.locator("#notice-count").filter(has_text="1").wait_for()
        assert writer.locator("#notice-list .approved").count()==1
        writer.locator('[name="aliases"]').fill("别名第一稿")
        writer.locator("[data-preview]").click()
        writer.locator("#reason").fill("第二轮申请补充其他名称")
        writer.locator("[data-submitrev]").click()
        writer.locator(".revision-card.pending").wait_for()
        assert not writer.locator(".review-form").count()
        page.locator("#revision-status").select_option("pending")
        rev.locator('[value="return"]').check()
        rev.locator("textarea").fill("请核对别名来源。")
        rev.get_by_text("确认退回").click()
        page.get_by_text("当前状态下没有修订申请").wait_for()
        writer.locator("[data-page=revisions]").click()
        writer.get_by_text("待我修改（1）").wait_for()
        writer.locator("#notice-count").filter(has_text="2").wait_for(timeout=21000)
        assert "退回修改" in writer.locator("#toast").inner_text()
        writer.locator("#toast a").click()
        writer.locator(".notice-target.returned").wait_for()
        assert "#term/1682?revision=" in writer.url
        writer.locator("#notice-count").filter(has_text="1").wait_for()
        writer.locator("[data-parent]").click()
        writer.locator(".editor").get_by_text("请核对别名来源。",exact=False).wait_for()
        assert writer.locator('[name="aliases"]').input_value()=="别名第一稿"
        writer.locator('[name="aliases"]').fill("别名第二稿")
        writer.locator("[data-preview]").click()
        assert writer.locator("#reason").input_value()=="第二轮申请补充其他名称"
        writer.get_by_text("重新提交审定").click()
        writer.locator(".revision-card.resubmitted").wait_for()
        assert not writer.locator("[data-parent]").count()
        assert writer.evaluate("document.documentElement.scrollWidth<=innerWidth")
        page.reload()
        page.set_viewport_size({"width":390,"height":844})
        rev.locator('[value="reject"]').check()
        assert "上次退回意见　请核对别名来源。" in rev.inner_text()
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
        rev.locator("textarea").fill("该别名不适用。")
        rev.get_by_text("确认拒绝").click()
        page.get_by_text("当前状态下没有修订申请").wait_for()
        writer.reload()
        writer.locator("#notice-toggle").click()
        writer.locator(".notice-item.unread").filter(has_text="已拒绝").wait_for()
        assert writer.evaluate("document.documentElement.scrollWidth<=innerWidth")
        writer.screenshot(path=str(root/"visual_notifications.png"))
        writer.locator(".notice-item.unread").filter(has_text="已拒绝").click()
        writer.locator(".notice-target.rejected").wait_for()
        writer.locator(".revision-card.rejected").wait_for()
        assert not writer.locator("[data-parent]").count()
        assert writer.locator(".value").inner_text()==final_definition
        assert writer.locator(".revision-card.rejected").get_by_text("该别名不适用。",exact=False).count()==1
        writer.close()
        page.set_viewport_size({"width":1440,"height":920})
        print("Verified notifications, direct review links, mobile return, resubmission and rejection.")
        page.locator("[data-page=ballots]").click()
        page.locator("[data-vote=keep]").click()
        page.locator(".ballot b").filter(has_text="支持保留 1 票").wait_for()
        assert not page.locator("[data-resolve]").count()
        manager.locator("[data-page=ballots]").click()
        manager.locator("[data-resolve=approve]").wait_for()
        manager.once("dialog",lambda d:d.accept("测试后确认保留词条。"))
        manager.locator("[data-resolve=reject]").click()
        manager.get_by_text("无进行中的投票").wait_for()
        manager.close()
        print("Verified reviewer voting and administrator-only ballot resolution.")
        page.reload()
        page.get_by_text("无进行中的投票").wait_for()
        page.locator("#ballot-count:empty").wait_for(state="attached")
        page.goto(base+"/#history/1682")
        page.locator(".history-item").first.wait_for()
        page.set_viewport_size({"width":390,"height":844})
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
        page.goto(base+"/#term/1341")
        page.locator(".refs b").first.wait_for()
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
        assert page.locator(".refs b").first.evaluate("n=>n.getBoundingClientRect().width>12")
        page.goto(base+"/#terms?status=missing")
        page.locator("#st").wait_for()
        assert page.locator("#st").input_value()=="missing"
        page.locator("#listbody a").first.click()
        page.locator(".missing").wait_for()
        page.go_back()
        page.locator("#st").wait_for()
        assert page.locator("#st").input_value()=="missing"
        assert not errors,errors
        browser.close()
    print("Browser smoke test passed. Two-level click-through matrices, invite accounts, inline revision, approval, history, responsive layout.")
finally:
    proc.terminate()
    try:proc.wait(timeout=5)
    except subprocess.TimeoutExpired:proc.kill()
