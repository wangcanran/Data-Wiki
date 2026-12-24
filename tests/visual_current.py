from __future__ import annotations
import os, socket, subprocess, sys, tempfile, time
from pathlib import Path
import requests
from playwright.sync_api import sync_playwright

root=Path(__file__).resolve().parents[1]
tmp=tempfile.TemporaryDirectory(prefix="wiki-visual-")
env=os.environ.copy()
env.update({"DATABASE_PATH":str(Path(tmp.name)/"visual.sqlite3"),"SESSION_SECRET":"visual-secret-value-more-than-thirty-two-chars",
            "ADMIN_USERNAME":"admin","ADMIN_PASSWORD":"administrator-password-456","ADMIN_DISPLAY_NAME":"管理人员","COOKIE_SECURE":"false"})
with socket.socket() as s:s.bind(("127.0.0.1",0));port=s.getsockname()[1]
proc=subprocess.Popen([sys.executable,"-m","uvicorn","app:app","--host","127.0.0.1","--port",str(port)],cwd=root,env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
base=f"http://127.0.0.1:{port}"
try:
    for _ in range(80):
        try:
            if requests.get(base+"/health",timeout=.2).ok:break
        except requests.RequestException:time.sleep(.1)
    with sync_playwright() as p:
        b=p.chromium.launch(executable_path=r"C:\Program Files\Google\Chrome\Application\chrome.exe",headless=True)
        page=b.new_page(viewport={"width":1440,"height":960})
        page.goto(base,wait_until="networkidle")
        page.screenshot(path=str(root/"visual_home.png"),full_page=True)
        page.goto(base+"/#matrix/"+__import__("urllib.parse").parse.quote("07.02.05 大数据治理"),wait_until="networkidle")
        page.screenshot(path=str(root/"visual_middle_matrix.png"),full_page=True)
        page.goto(base+"/#term/1341",wait_until="networkidle")
        page.locator(".refs").wait_for()
        page.screenshot(path=str(root/"visual_term.png"),full_page=True)
        page.set_viewport_size({"width":390,"height":844})
        page.screenshot(path=str(root/"visual_mobile_term.png"),full_page=True)
        page.goto(base+"/#home",wait_until="networkidle")
        page.locator(".category-matrix").wait_for()
        page.screenshot(path=str(root/"visual_mobile.png"),full_page=True)
        b.close()
finally:
    proc.terminate();proc.wait(timeout=5);tmp.cleanup()
