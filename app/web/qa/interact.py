from playwright.sync_api import sync_playwright
from pathlib import Path
OUT = Path(__file__).parent
with sync_playwright() as p:
    b = p.chromium.launch(args=["--use-gl=swiftshader", "--enable-webgl", "--ignore-gpu-blocklist"])
    pg = b.new_page(viewport={"width": 1440, "height": 900})
    errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
    # Ask: click an example
    pg.goto("http://localhost:8000/#/ask", wait_until="networkidle"); pg.wait_for_timeout(800)
    pg.click("text=Most vulnerable wards in the West"); pg.wait_for_timeout(2500)
    pg.screenshot(path=str(OUT / "i_ask.png"))
    # Explore: night layer + compare
    pg.goto("http://localhost:8000/#/map", wait_until="networkidle"); pg.wait_for_timeout(2500)
    pg.check("#cmp"); pg.wait_for_timeout(4500)
    pg.screenshot(path=str(OUT / "i_compare.png"))
    # Explore: click a ward
    pg.uncheck("#cmp"); pg.wait_for_timeout(1000)
    pg.mouse.click(860, 470); pg.wait_for_timeout(1500)
    pg.screenshot(path=str(OUT / "i_wardpop.png"))
    # Planner: ₹10 cr
    pg.goto("http://localhost:8000/#/plan", wait_until="networkidle"); pg.wait_for_timeout(9000)
    pg.click("#bud .chip[data-v='10']"); pg.wait_for_timeout(9000)
    pg.screenshot(path=str(OUT / "i_plan10.png"))
    print("plan sites:", pg.inner_text("#k1"), "spent:", pg.inner_text("#k2"), "msg:", pg.inner_text("#msg")[:80])
    # glossary drawer + abbr hover
    pg.goto("http://localhost:8000/#/drivers", wait_until="networkidle"); pg.wait_for_timeout(3000)
    pg.hover("abbr[data-full]"); pg.wait_for_timeout(400)
    pg.screenshot(path=str(OUT / "i_abbr.png"), clip={"x": 250, "y": 60, "width": 900, "height": 250})
    pg.click("#glossaryBtn"); pg.wait_for_timeout(600)
    pg.screenshot(path=str(OUT / "i_glossary.png"))
    # vulnerability slider
    pg.goto("http://localhost:8000/#/vulnerability", wait_until="networkidle"); pg.wait_for_timeout(3000)
    before = pg.inner_text("#top a:first-child .grow")
    pg.fill("input[data-k=day_exposure]", "100"); pg.dispatch_event("input[data-k=day_exposure]", "input"); pg.wait_for_timeout(800)
    print("top ward before:", before.split("\n")[0], "| after day-heat=100:", pg.inner_text("#top a:first-child .grow").split("\n")[0])
    # mobile
    m = b.new_page(viewport={"width": 390, "height": 844})
    m.goto("http://localhost:8000/#/", wait_until="networkidle"); m.wait_for_timeout(3000)
    m.screenshot(path=str(OUT / "i_mobile.png"))
    print("page errors:", errs)
    b.close()
