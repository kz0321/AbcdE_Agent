"""Exercise the patient UI against the running backend using synthetic symptoms."""

import argparse
from pathlib import Path

from playwright.sync_api import sync_playwright


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://127.0.0.1:8788")
    ap.add_argument("--browser")
    ap.add_argument("--clip-audit", type=Path)
    ap.add_argument("--screenshot", type=Path)
    args = ap.parse_args()
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=args.browser)
        page = browser.new_page(
            viewport={"width": 1366, "height": 820}, device_scale_factor=1
        )
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(args.url)
        page.wait_for_function("!document.querySelector('#send').disabled")

        def layout():
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            if args.clip_audit:
                script = args.clip_audit.read_text("utf8")
                audit = page.evaluate(
                    "(" + script[script.index("(opts = {})") :].strip() + ")", {}
                )
                assert audit["cut"] == 0, audit

        assert page.locator('link[rel="icon"]').get_attribute("href") == "/mark.svg"
        assert page.locator(".brand img").evaluate(
            "el=>el.complete && el.naturalWidth>0"
        )
        assert page.locator("#q").is_visible()
        page.locator("#send").hover()
        layout()
        if args.screenshot:
            page.screenshot(path=str(args.screenshot))
        page.get_by_role("button", name="晚上睡不着").click()
        page.locator("#q").dispatch_event("compositionend")
        page.locator("#q").press("Control+Enter")
        assert page.locator(".turn").count() == 0
        page.locator("#send").click()
        page.locator(".turn .follow").wait_for(timeout=45000)
        page.locator(".ref summary").click()
        assert page.locator(".ref a").count() > 0
        print(
            "Web references:",
            page.locator('a[href^="https://medlineplus.gov"]').count(),
        )
        layout()
        if args.screenshot:
            page.screenshot(path=str(args.screenshot.with_stem("consult-answer")))
        assert page.locator(".past-trace ol").first.text_content().find("BGE") >= 0
        assert page.locator("#turns button").count() == 1
        page.locator("#turns button").first.click()
        page.locator("#q").fill("现在胸口很疼，喘不过气")
        page.locator("#send").click()
        page.locator(".urgent").wait_for()
        assert page.locator(".urgent").count() == 1
        page.locator("#reset").click()
        assert not page.locator(".turn").count()
        page.set_viewport_size({"width": 390, "height": 844})
        layout()
        if args.screenshot:
            page.screenshot(path=str(args.screenshot.with_stem("consult-mobile")))
        page.locator("#options").click()
        assert "BGE" in page.locator("#retrieval").inner_text()
        page.locator("#online").uncheck()
        page.keyboard.press("Escape")
        page.locator("#q").fill("饭后反酸")
        page.locator("#q").press("Control+Enter")
        page.locator(".ref").wait_for()
        page.locator(".ref summary").click()
        assert "本次未联网" in page.locator(".ref").inner_text()
        layout()
        assert not errors, errors
        print(
            "desktop, mobile, source inspection, urgent follow-up, reset and offline consultation passed"
        )
        browser.close()


if __name__ == "__main__":
    main()
