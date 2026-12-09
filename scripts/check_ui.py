"""Run against a local live server with Playwright and a configured provider."""

import argparse
from pathlib import Path
from playwright.sync_api import sync_playwright


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--url", default="http://127.0.0.1:8788")
    p.add_argument("--browser", default=None)
    p.add_argument("--clip-audit", type=Path)
    p.add_argument("--screenshot", type=Path)
    args = p.parse_args()
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=args.browser, headless=True)
        page = browser.new_page(
            viewport={"width": 1400, "height": 880}, device_scale_factor=1
        )
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(args.url.rstrip("/")+"/library.html")
        page.locator("nav button").first.wait_for()
        assert page.locator("nav button").count() == 8
        page.locator("nav button").nth(1).click()
        page.locator("#reading .passage").first.wait_for()
        page.get_by_role("button", name="下一页").click()
        page.get_by_role("button", name="上一页").wait_for()
        page.locator("[data-q]").first.click()
        page.locator("#ask").click()
        page.locator(".claim button").first.wait_for(timeout=150000)
        page.locator(".claim button").first.click()
        assert page.locator("#reading blockquote").inner_text()
        assert "oldid=" in page.locator("#reading a").first.get_attribute("href")
        if args.screenshot:
            args.screenshot.parent.mkdir(parents=True, exist_ok=True)
            page.screenshot(path=str(args.screenshot))
        if args.clip_audit:
            script = args.clip_audit.read_text("utf8")
            start = script.index("(opts = {})")
            audit = page.evaluate("(" + script[start:].strip() + ")", {})
            assert audit["cut"] == 0, audit
        page.set_viewport_size({"width": 390, "height": 844})
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        page.locator("#question").fill("《難經》中的寸口是什么意思？")
        page.locator("#ask").click()
        page.locator("#stop").click()
        page.wait_for_function(
            "document.querySelector('#state').textContent.includes('已中止')",
            timeout=100000,
        )
        assert not errors, errors
        print(
            "desktop source browsing, pagination, live answer, quote, mobile width and cancellation: PASS"
        )
        browser.close()


if __name__ == "__main__":
    main()
