from playwright.sync_api import sync_playwright
from pathlib import Path
OUT = Path(__file__).parent
with sync_playwright() as p:
    b = p.chromium.launch(args=["--use-gl=swiftshader", "--enable-webgl", "--ignore-gpu-blocklist"])
    pg = b.new_page(viewport={"width": 1440, "height": 900}); errs = []
    pg.on("pageerror", lambda e: errs.append(str(e))); pg.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)
    pg.goto("http://localhost:8000/#/ward?w=Kodihalli", wait_until="networkidle"); pg.wait_for_timeout(7000)
    pg.evaluate("document.querySelector('#view').scrollTo(0, 400)"); pg.wait_for_timeout(2500)
    pg.screenshot(path=str(OUT / "w1_map.png"))
    pg.evaluate("document.querySelector('#now').scrollIntoView()"); pg.wait_for_timeout(1200)
    pg.screenshot(path=str(OUT / "w2_now.png"))
    pg.evaluate("document.querySelector('#improve').scrollIntoView()"); pg.wait_for_timeout(500)
    pg.click(".seg[data-t=trees] button[data-l='0.2']"); pg.click(".seg[data-t=cool_roofs] button[data-l='0.5']"); pg.wait_for_timeout(800)
    pg.screenshot(path=str(OUT / "w3_improve.png"))
    print("manual:", pg.inner_text("#tc"), pg.inner_text("#td"), pg.inner_text("#tn"))
    pg.click("#opt"); pg.wait_for_timeout(4000)
    print("optimiser:", pg.inner_text("#tc"), pg.inner_text("#td"), pg.inner_text("#tn"), "|", pg.inner_text("#tnote")[:120])
    pg.evaluate("document.querySelector('#ov').scrollIntoView()"); pg.evaluate("document.querySelector('#view').scrollBy(0, 400)"); pg.wait_for_timeout(3000)
    pg.screenshot(path=str(OUT / "w4_sites.png"))
    pg.goto("http://localhost:8000/#/map", wait_until="networkidle"); pg.wait_for_timeout(6000)
    pg.screenshot(path=str(OUT / "w5_explore.png"))
    pg.mouse.wheel(0, -1200); pg.wait_for_timeout(500)
    for _ in range(3): pg.click(".maplibregl-ctrl-zoom-in"); pg.wait_for_timeout(700)
    pg.wait_for_timeout(4000); pg.screenshot(path=str(OUT / "w6_zoom.png"))
    print("errors:", [e[:150] for e in errs if "404" not in e][:5])
    b.close()
