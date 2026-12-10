from playwright.sync_api import sync_playwright
with sync_playwright() as p:
    b = p.chromium.launch(args=["--use-gl=swiftshader", "--enable-webgl"]); pg = b.new_page(viewport={"width": 1440, "height": 900}); errs = []
    pg.on("pageerror", lambda e: errs.append(str(e))); pg.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)
    pg.goto("http://localhost:8000/#/plan", wait_until="networkidle"); pg.wait_for_timeout(12000)
    print("msg:", pg.inner_text("#msg")[:110], "| sites", pg.inner_text("#k1"))
    box = pg.locator("#m").bounding_box()
    for _ in range(9): pg.mouse.move(box["x"] + box["width"] * 0.33, box["y"] + box["height"] * 0.48); pg.mouse.wheel(0, -500); pg.wait_for_timeout(900)
    pg.wait_for_timeout(5000); pg.screenshot(path="p_zoom.png"); print("errors:", errs[:3]); b.close()
