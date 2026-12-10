"""Real-time screenshots of the ThermOS website (Playwright + Chromium) with console errors.
usage: shoot.py route:name [route:name ...]   (route '' = overview)"""
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

OUT = Path(__file__).parent
with sync_playwright() as p:
    b = p.chromium.launch(args=["--use-gl=swiftshader", "--enable-webgl", "--ignore-gpu-blocklist"])
    for spec in sys.argv[1:]:
        route, name = spec.split(":")
        w, h = (390, 844) if name.endswith("_mobile") else (1440, 900)
        pg = b.new_page(viewport={"width": w, "height": h}, device_scale_factor=1)
        errs = []
        pg.on("console", lambda m: errs.append(f"{m.type}: {m.text}") if m.type in ("error", "warning") else None)
        pg.on("pageerror", lambda e: errs.append(f"pageerror: {e}"))
        pg.goto(f"http://localhost:8000/#/{route}", wait_until="networkidle", timeout=90000)
        pg.wait_for_timeout(6000)
        pg.screenshot(path=str(OUT / f"{name}.png"), full_page=False)
        print(name, "errors:", [e[:200] for e in errs if "favicon" not in e][:6])
        pg.close()
    b.close()
