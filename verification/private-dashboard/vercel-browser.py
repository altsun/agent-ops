"""Offline adapter browser smoke. Requires Chromium and Python Playwright."""
import os
import subprocess
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[2]
BRIDGE = """
import {createServer} from 'node:http';
import {createHandler} from './services/dashboard/site/api/dashboard.mjs';
const handle=createHandler(() => new Date('2026-12-31T17:00:00Z'));
const server=createServer(async (req,res) => {
  // Deliberately send the rewritten function route, not the public URL, to the adapter.
  const url=new URL(req.url,'http://127.0.0.1');
  if (url.pathname==='/') url.pathname='/api/dashboard';
  const result=handle(new Request(url,{method:req.method}));
  res.writeHead(result.status,Object.fromEntries(result.headers));
  res.end(req.method==='HEAD' ? '' : await result.text());
});
server.listen(0, '127.0.0.1', () => console.log(server.address().port));
"""

with subprocess.Popen(
    ["node", "--input-type=module", "-e", BRIDGE], cwd=ROOT, text=True, stdout=subprocess.PIPE
) as server:
    try:
        port = int(server.stdout.readline().strip())
        origin = f"http://127.0.0.1:{port}"
        with sync_playwright() as p:
            browser = p.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH", "/usr/bin/chromium"), args=["--no-sandbox"])
            for width in (390, 1280):
                blocked = []
                context = browser.new_context(viewport={"width": width, "height": 900})
                page = context.new_page()

                def route_request(route):
                    if route.request.url.startswith(origin + "/"):
                        route.continue_()
                    else:
                        blocked.append(route.request.url)
                        route.abort()

                page.route("**/*", route_request)
                response = page.goto(origin)
                assert response.status == 200 and "no-store" in response.headers["cache-control"]
                assert page.get_by_text("Dữ liệu giả lập").is_visible()
                assert page.evaluate("document.documentElement.scrollWidth === innerWidth")
                page.get_by_role("link", name="Dự án", exact=True).click()
                assert page.get_by_role("heading", name="demo-ui").first.is_visible()
                page.get_by_label("Tháng").select_option(label="2026-12")
                page.get_by_role("button", name="Xem báo cáo").click()
                assert "month=2026-12" in page.url
                page.get_by_role("navigation", name="Trang sử dụng").get_by_role("link", name="Trang sau").click()
                assert "usage_page=2" in page.url and page.url.endswith("#usage")
                page.get_by_role("navigation", name="Trang chi phí").get_by_role("link", name="Trang sau").click()
                assert "usage_page=2" in page.url and "cost_page=2" in page.url and page.url.endswith("#cost")
                assert page.evaluate("document.documentElement.scrollWidth === innerWidth")
                assert not blocked, blocked
                context.close()
            browser.close()
    finally:
        server.terminate()
print("Offline Vercel adapter Chromium: 390 and 1280 px fits, synthetic grouping/month and both linked pagination flows pass")
