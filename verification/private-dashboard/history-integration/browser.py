"""Native isolated Chromium synthetic browser, before/after actual source handlers.
No network: every page request intercepted and fulfilled from precomputed actual
Node handler responses. No real user profile, auth/session data or server.
"""
import argparse, hashlib, json, subprocess
from pathlib import Path
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright

parser=argparse.ArgumentParser()
parser.add_argument("--before-root",required=True,type=Path)
parser.add_argument("--chrome",required=True,type=Path)
parser.add_argument("--output",required=True,type=Path)
a=parser.parse_args()
root=Path(__file__).resolve().parents[3]
source=root/"verification/private-dashboard/history-integration/browser-fixtures.mjs"
before_revision=subprocess.check_output(["git","-C",str(a.before_root),"rev-parse","HEAD"],encoding="utf-8").strip()
subprocess.run(["git","-C",str(a.before_root),"diff","HEAD","--quiet","--","services/dashboard"],check=True)
result=json.loads(subprocess.check_output(["node",str(source),str(a.before_root)],cwd=root,encoding="utf-8"))
assert not a.output.exists(), "new output directory required"
a.output.mkdir()
origin="https://dashboard.fixture.example"
shots=[]
with sync_playwright() as pw:
    browser=pw.chromium.launch(executable_path=str(a.chrome),chromium_sandbox=True,
        args=["--disable-background-networking","--host-resolver-rules=MAP * ~NOTFOUND"])
    version=browser.version
    for width in (390,1280):
        context=browser.new_context(viewport={"width":width,"height":900},locale="vi-VN",color_scheme="dark",service_workers="block")
        page=context.new_page()
        current=["before"]
        denied=[]
        def handle(route):
            u=urlsplit(route.request.url)
            key=u.path+("?"+u.query if u.query else "")
            if u.scheme!="https" or u.netloc!="dashboard.fixture.example" or route.request.method!="GET" or key not in result[current[0]]:
                denied.append("outside fixed fixture")
                route.abort();return
            r=result[current[0]][key]
            route.fulfill(status=r["status"],headers=r["headers"],body=r["body"])
        context.route("**/*",handle)
        def shot(name):
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            path=a.output/f"{width}-{name}.png"
            page.screenshot(path=str(path),full_page=True,animations="disabled")
            shots.append({"file":path.name,"sha256":hashlib.sha256(path.read_bytes()).hexdigest(),"bytes":path.stat().st_size,"viewport":[width,900],"fixture":current[0],"url":page.url})
        r=page.goto(origin+"/");assert r.status==200
        assert page.locator('select[name="month"]').count()==0
        shot("before-current")
        for m in ("2026-12","2026-11"):
            r=page.goto(origin+"/?month="+m);assert r.status==400
            shot("before-"+m+"-unavailable")
        current[0]="afterFull"
        r=page.goto(origin+"/");assert r.status==200
        assert page.locator('main[data-history-state="current_fresh"]').count()==1
        selector=page.locator('select[name="month"]');assert selector.locator("option").all_text_contents()==["2027-01","2026-12","2026-11"]
        assert selector.input_value()=="2027-01"
        assert page.get_by_role("heading",name="gpt-6.2-astra",exact=True).count()==2
        shot("after-current")
        selector.focus();assert selector.evaluate("el=>el===document.activeElement")
        selector.select_option("2026-12")
        submit=page.get_by_role("button",name="Xem báo cáo")
        submit.focus();assert submit.evaluate("el=>el===document.activeElement")
        with page.expect_navigation():submit.press("Enter")
        assert page.url==origin+"/?month=2026-12"
        assert page.locator('main[data-history-state="archived_as_of"]').count()==1
        assert page.get_by_role("heading",name="gpt-6.2-astra",exact=True).count()==2
        assert page.locator("footer time").inner_text()=="2027-01-01T00:30:00.000Z"
        shot("after-2026-12-archive")
        page.locator('select[name="month"]').select_option("2026-11")
        with page.expect_navigation():page.get_by_role("button",name="Xem báo cáo").click()
        assert page.locator('main[data-history-state="archive_missing"]').count()==1
        assert page.locator(".cards").count()==0
        assert page.get_by_role("status").count()==1
        shot("after-2026-11-missing")
        current[0]="afterZero"
        r=page.goto(origin+"/?month=2026-12");assert r.status==200
        assert page.locator('main[data-history-state="archived_as_of"]').count()==1
        assert page.locator(".cards strong").first.inner_text()=="0"
        shot("after-2026-12-zero")
        current[0]="afterCorrupt"
        r=page.goto(origin+"/?month=2026-12");assert r.status==503
        assert page.locator('main[data-history-state="archive_unavailable"]').count()==1
        assert page.locator(".cards").count()==0
        shot("after-2026-12-corrupt")
        assert not denied,denied
        context.close()
    browser.close()
receipt={"browser":version,"nativeSandbox":True,"syntheticOnly":True,"externalRequests":0,"screenshots":shots,"beforeSource":before_revision,"candidateRevision":"uncommitted-staged-source; retain immutable SHA256 file manifest separately","locale":"vi-VN","theme":"dark","viewportHeight":900}
(a.output/"receipt.json").write_text(json.dumps(receipt,indent=2),encoding="utf-8")
print(json.dumps({"browser":version,"screenshots":len(shots),"externalRequests":0,"nativeSandbox":True,"mobileDesktop":True,"keyboardSubmit":True,"source":"actual synthetic handlers"}))
