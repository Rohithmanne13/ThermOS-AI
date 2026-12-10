from playwright.sync_api import sync_playwright
with sync_playwright() as p:
    b = p.chromium.launch(args=["--use-gl=swiftshader", "--enable-webgl"]); pg = b.new_page(viewport={"width": 1440, "height": 860}); errs = []
    pg.on("pageerror", lambda e: errs.append(str(e))); pg.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)
    pg.goto("http://localhost:8000/#/ward?w=Nele%20Maheshwaramma%20Temple%20Ward", wait_until="networkidle"); pg.wait_for_timeout(7000)
    pg.evaluate("document.querySelector('#wm').scrollIntoView({block:'center'})"); pg.wait_for_timeout(4000)
    pg.screenshot(path="f1_possible.png"); print("label:", pg.inner_text("#stc"))
    pg.evaluate("document.querySelector('.seg[data-t=trees] button[data-l=\"0.2\"]').click()"); pg.wait_for_timeout(500)
    pg.evaluate("document.querySelector('.seg[data-t=cool_roofs] button[data-l=\"0.25\"]').click()"); pg.wait_for_timeout(3000)
    pg.evaluate("document.querySelector('#wm').scrollIntoView({block:'center'})"); pg.wait_for_timeout(1500)
    pg.screenshot(path="f2_chosen.png"); print("label:", pg.inner_text("#stc"), "|", pg.inner_text("#tc"), pg.inner_text("#td"), pg.inner_text("#tn"))
    # zoom in close like the user's screenshot
    box = pg.locator("#wm").bounding_box()
    for _ in range(3): pg.mouse.move(box["x"] + box["width"] * 0.62, box["y"] + box["height"] * 0.55); pg.mouse.wheel(0, -500); pg.wait_for_timeout(900)
    pg.wait_for_timeout(4000); pg.screenshot(path="f3_zoom.png")
    pg.evaluate("document.querySelector('#improve').scrollIntoView()"); pg.wait_for_timeout(600); pg.screenshot(path="f4_panel.png")
    print("errors:", errs[:4]); b.close()
