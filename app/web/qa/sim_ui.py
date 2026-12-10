from playwright.sync_api import sync_playwright
with sync_playwright() as p:
    b = p.chromium.launch(args=["--use-gl=swiftshader", "--enable-webgl"]); pg = b.new_page(viewport={"width": 1440, "height": 900}); errs = []
    pg.on("pageerror", lambda e: errs.append(str(e))); pg.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)
    pg.goto("http://localhost:8000/#/ward?w=Kodihalli", wait_until="networkidle"); pg.wait_for_timeout(7000)
    pg.evaluate("document.querySelector('#improve').scrollIntoView()"); pg.wait_for_timeout(500)
    pg.screenshot(path="s1_controls.png")
    pg.fill(".amt-n[data-k=trees]", "400"); pg.dispatch_event(".amt-n[data-k=trees]", "input")
    pg.click(".pre[data-k=cool_roofs][data-f='0.25']"); pg.wait_for_timeout(2500)
    pg.evaluate("document.querySelector('#improve').scrollIntoView()"); pg.wait_for_timeout(300); pg.screenshot(path="s2_amounts.png")
    pg.evaluate("document.querySelector('#impact').scrollIntoView()"); pg.wait_for_timeout(500); pg.screenshot(path="s3_impact.png")
    print("impact:", pg.inner_text("#impact")[:500].replace("\n", " | "))
    pg.evaluate("document.querySelector('#wm').scrollIntoView({block:'center'})"); pg.wait_for_timeout(3000); pg.screenshot(path="s4_map.png")
    pg.click("#ef button[data-v=n]"); pg.wait_for_timeout(1500); pg.screenshot(path="s5_map_night.png")
    pg.evaluate("document.querySelector('#improve').scrollIntoView()"); pg.click("#mode button[data-m=budget]")
    pg.fill("#bud", "50"); pg.dispatch_event("#bud", "input"); pg.click("#opt"); pg.wait_for_timeout(5000)
    print("budget ->", pg.input_value(".amt-n[data-k=trees]"), "trees,", pg.input_value(".amt-n[data-k=cool_roofs]"), "m2 |", pg.inner_text("#impact")[:160].replace("\n", " | "))
    print("errors:", errs[:4]); b.close()
