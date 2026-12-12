"""关键页面截图（AC9）。用法：服务已起 + 已灌演示数据，然后 python3 scripts/shots.py

浏览器用本机已下载的 playwright chromium；若路径不同，用 PW_CHROME 指定。
"""
import os
import sys

from playwright.sync_api import sync_playwright

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8062"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "docs", "screenshots")
os.makedirs(OUT, exist_ok=True)
EXE = os.environ.get("PW_CHROME") or os.path.expanduser(
    "~/.cache/ms-playwright/chromium-1255/chrome-linux64/chrome")

with sync_playwright() as p:
    b = p.chromium.launch(executable_path=EXE, args=["--no-sandbox"])
    pg = b.new_page(viewport={"width": 1440, "height": 940}, device_scale_factor=2)
    pg.goto(BASE, wait_until="networkidle")
    pg.wait_for_timeout(600)
    pg.screenshot(path=os.path.join(OUT, "01-cooperation-benefits.png"))
    # 年度协议表单独出一张（元素级截图，避免整页缩得太小）
    pg.locator("table").nth(1).screenshot(path=os.path.join(OUT, "02-agreement-ledger.png"))
    pg.set_viewport_size({"width": 390, "height": 844})
    pg.goto(BASE, wait_until="networkidle")
    pg.wait_for_timeout(400)
    pg.screenshot(path=os.path.join(OUT, "03-mobile-390.png"))
    b.close()

for f in sorted(os.listdir(OUT)):
    print(f, os.path.getsize(os.path.join(OUT, f)))
