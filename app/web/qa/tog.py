from playwright.sync_api import sync_playwright
with sync_playwright() as p:
    b = p.chromium.launch(args=["--use-gl=swiftshader", "--enable-webgl"]); pg = b.new_page(viewport={"width": 1535, "height": 760}); errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.goto("http://localhost:8000/#/ward?w=Nele%20Maheshwaramma%20Temple%20Ward", wait_until="networkidle"); pg.wait_for_timeout(6000)
    pg.evaluate("document.querySelector('#wm').scrollIntoView({block:'center'})"); pg.wait_for_timeout(3000)
    pg.screenshot(path="t1_on.png"); print("label:", pg.inner_text("#stc"))
    pg.uncheck("#tst"); pg.wait_for_timeout(1500); pg.screenshot(path="t2_off.png")
    pg.check("#tst"); pg.evaluate("document.querySelector('.seg[data-t=trees] button[data-l=\"0.2\"]').click()"); pg.wait_for_timeout(1500)
    pg.evaluate("document.querySelector('#wm').scrollIntoView({block:'center'})"); pg.wait_for_timeout(1500)
    pg.screenshot(path="t3_chosen.png"); print("label:", pg.inner_text("#stc"), "errors:", errs); b.close()
