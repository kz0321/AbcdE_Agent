"""Exercise the patient workspace with synthetic symptoms on a local live server."""

import argparse
from pathlib import Path

from playwright.sync_api import expect, sync_playwright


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
        q = page.locator("#q")
        expect(page.locator("#send")).to_be_enabled(timeout=30000)
        assert page.request.get(args.url + "/library.html").status == 404
        assert not page.get_by_text("古籍查证", exact=True).count()

        expect(page.get_by_role("heading", name="今日问诊")).to_be_visible()
        assert (
            page.locator("#prefs, #scope, #answer-mode, #webmode, #ai-mode").count()
            == 0
        )
        expect(page.locator("#privacy")).to_contain_text("DeepSeek")

        def layout():
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            if args.clip_audit:
                script = args.clip_audit.read_text("utf8")
                assert (
                    page.evaluate(
                        "(" + script[script.index("(opts = {})") :].strip() + ")", {}
                    )["cut"]
                    == 0
                )

        def snap(stem):
            if args.screenshot:
                page.screenshot(
                    path=str(args.screenshot.with_stem(stem)), animations="disabled"
                )

        layout()
        expect(page.locator(".hero-photo")).to_be_visible()
        page.locator(".hero-photo").evaluate("(image) => image.decode()")
        expect(page.locator(".hero-photo")).to_have_attribute(
            "src", "/consultation-bencao.webp"
        )

        def welcome_layout():
            hero = page.locator(".hero-copy").bounding_box()
            composer = page.locator("#form").bounding_box()
            starters = page.locator("#examples").bounding_box()
            assert hero["y"] + hero["height"] < composer["y"]
            assert composer["y"] + composer["height"] < starters["y"]
            assert composer["y"] + composer["height"] <= page.viewport_size["height"]
            previous_bottom = starters["y"]
            buttons = page.locator(".starters button")
            assert buttons.count() == 3
            for button in buttons.all():
                bounds = button.bounding_box()
                assert bounds["y"] >= previous_bottom
                expect(button.locator(".starter-icon")).to_be_visible()
                expect(button.locator(".starter-arrow")).to_have_text("↗")
                previous_bottom = bounds["y"] + bounds["height"]

        welcome_layout()
        page.locator(".hero-characters").evaluate("(image) => image.decode()")
        expect(page.locator("#motion-toggle")).to_have_count(0)
        assert (
            page.locator(".hero-photo").evaluate(
                "(image) => getComputedStyle(image).animationIterationCount"
            )
            == "infinite"
        )
        page.emulate_media(reduced_motion="reduce")
        assert (
            page.locator(".hero-characters").evaluate(
                "(image) => getComputedStyle(image).animationName"
            )
            == "none"
        )
        page.emulate_media(reduced_motion="no-preference")
        expect(page.locator("#notes")).to_be_hidden()
        expect(page.locator("#notesbtn")).to_have_attribute("aria-expanded", "false")
        snap("consult")
        page.locator("#notesbtn").click()
        expect(page.locator("#notes")).to_be_visible()
        example = page.get_by_role("button", name="晚上翻来覆去睡不着，白天也总觉得困")
        example.click()
        expect(q).to_have_value("晚上翻来覆去睡不着，白天也总觉得困")
        page.locator("#duration").fill("两周")
        page.locator("#insert").click()
        assert "持续时间：两周" in q.input_value()
        q.dispatch_event("compositionend")
        q.press("Control+Enter")
        assert not page.locator(".turn").count()
        page.locator("#send").click()
        expect(page.locator(".turn .ref")).to_be_visible(timeout=150000)
        page.locator(".ref summary").click()
        expect(page.locator(".ref a").first).to_be_visible()
        assert "BGE" in page.locator(".past-trace ol").text_content()
        page.locator("#tab-ref").click()
        expect(page.locator("#sourcebody a").first).to_be_visible()
        page.locator(".ref summary").click()
        layout()
        snap("consult-answer")
        with page.expect_download() as download:
            page.locator("#export").click()
        assert "问诊记录" in download.value.suggested_filename
        q.fill("已有草稿")
        page.get_by_role("button", name="更正第 1 轮的描述").click()
        expect(q).to_have_value("已有草稿\n更正第 1 轮的描述：")
        expect(q).to_be_focused()
        q.fill("仅第一场的草稿")
        page.locator("#new").click()
        assert q.input_value() == ""
        assert not page.locator(".turn").count()
        page.locator("#file").set_input_files(
            {
                "name": "note.txt",
                "mimeType": "text/plain",
                "buffer": "饭后反酸".encode(),
            }
        )
        expect(q).to_have_value("饭后反酸")
        q.press("Control+Enter")
        expect(page.locator(".ref")).to_be_visible(timeout=150000)
        page.locator(".ref summary").click()
        trace = page.locator(".past-trace ol").text_content()
        for tool in ("BM25", "TCMOC", "MedlinePlus", "主诉"):
            assert tool in trace, trace
        page.locator("#find").fill("睡")
        expect(page.locator(".session")).to_have_count(1)
        page.locator(".session").click()
        assert q.input_value() == "仅第一场的草稿"
        q.fill("现在胸痛，喘不过气")
        page.locator("#send").click()
        expect(page.locator(".urgent")).to_be_visible()
        page.locator("#find").fill("")
        page.set_viewport_size({"width": 390, "height": 844})
        page.locator("#navbtn").click()
        page.locator("#new").click()
        layout()
        welcome_layout()
        snap("consult-mobile")
        page.locator("#notesbtn").click()
        expect(page.locator("#notes")).to_be_visible()
        page.locator("#closenotes").click()
        page.locator("#navbtn").click()
        expect(page.locator("#find")).to_be_visible()
        page.keyboard.press("Escape")
        expect(page.locator("#q")).to_be_visible()
        # Controlled backend failures for UI recovery and cancellation paths.
        page.route(
            "**/api/runs", lambda route: route.fulfill(status=503, body="unavailable")
        )
        q.fill("睡不着")
        page.locator("#send").click()
        expect(page.locator("#state")).to_contain_text("503")
        expect(q).to_have_value("睡不着")
        page.unroute("**/api/runs")
        stopped = []
        page.route("**/api/runs", lambda r: r.fulfill(json={"id": "ui-cancel"}))
        page.route(
            "**/api/runs/ui-cancel",
            lambda r: r.fulfill(
                json={
                    "state": "cancelled" if stopped else "running",
                    "events": [
                        {"tool": "search", "detail": "本地检索", "seconds": 1.0}
                    ],
                }
            ),
        )

        def cancel(r):
            stopped.append(True)
            r.fulfill(json={"state": "stopping"})

        page.route("**/api/runs/ui-cancel/cancel", cancel)
        page.locator("#send").click()
        expect(page.locator("#live-status")).to_have_text("已检索本地中医馆藏")
        assert not page.locator("#live-steps").evaluate("(node) => node.open")
        page.locator("#live-steps summary").click()
        expect(page.locator("#events li")).to_contain_text("本地检索")
        page.locator("#stop").click()
        expect(page.locator("#state")).to_contain_text("已停止")
        expect(q).to_have_value("睡不着")
        page.unroute_all(behavior="wait")
        q.fill("刷新前的草稿")
        page.reload()
        expect(page.locator(".session")).to_have_count(3)
        expect(q).to_have_value("刷新前的草稿")
        assert not page.locator(".turn").count()
        page.locator("#navbtn").click()
        page.locator(".session").filter(has_text="饭后反酸").click()
        expect(page.locator(".patient")).to_have_text("饭后反酸")
        page.reload()
        expect(page.locator(".patient")).to_have_text("饭后反酸")
        page.locator("#notesbtn").click()
        page.once("dialog", lambda dialog: dialog.accept())
        page.locator("#reset").click()
        page.reload()
        expect(page.locator(".session")).to_have_count(2)
        expect(q).to_have_value("刷新前的草稿")
        assert not page.locator("#finish").count()

        # Exercise the hard cap independently of the model's early-stop decision.
        plans = []
        sent_questions = []

        def use_local(route):
            body = route.request.post_data_json
            plans.append(body["history"][-1]["plan"] if body["history"] else [])
            sent_questions.append(body["question"])
            route.fulfill(
                response=route.fetch(
                    post_data={**body, "personalize": False, "online": False}
                )
            )

        page.route("**/api/runs", use_local)
        q.fill("晚上很难入睡。")
        page.locator("#send").click()
        for i in range(5):
            turn = page.locator(".turn").nth(i)
            expect(turn.locator(".follow h3")).to_have_text(
                f"请再补充 · {i + 1}/5", timeout=30000
            )
            if i == 0:
                expect(turn.locator(".followup-plan summary")).to_be_visible()
                page.reload()
                if not page.locator("#send").is_enabled():
                    expect(page.locator("#send")).to_be_enabled()
                expect(turn.locator(".followup-plan summary")).to_be_visible()
            if i > 0:
                assert plans[-1]
            choices = turn.locator(".reply-choices button")
            assert choices.count() >= 3
            expect(choices.first).to_be_enabled()
            answer = choices.first.inner_text()
            if i == 1:
                q.fill("我还留着一段草稿")
            preserved = q.input_value()
            choices.first.click()
            expect(page.locator(".turn").nth(i + 1).locator(".patient")).to_have_text(
                answer
            )
            expect(choices.first).to_be_disabled()
            expect(page.locator("#send")).to_be_enabled()
            assert sent_questions[-1] == answer
            expect(q).to_have_value(preserved)
        turn = page.locator(".turn").nth(5)
        expect(turn.locator("h2")).to_have_text("本次辨证结论与方药建议", timeout=30000)
        expect(turn.locator(".follow")).to_have_count(0)
        expect(turn.locator(".formula-note strong")).to_have_text("方药建议")
        expect(page.locator("#send")).to_be_enabled()
        q.fill("我还有一点要更正，白天精力其实很好。")
        page.locator("#send").click()
        expect(page.locator(".turn").nth(6).locator("h2")).to_have_text(
            "本次辨证结论与方药建议", timeout=30000
        )
        # A model may omit citations in a live run. Use a fixed result to check the link.
        page.unroute("**/api/runs", use_local)
        page.route("**/api/runs", lambda r: r.fulfill(json={"id": "citation-preview"}))
        page.route(
            "**/api/runs/citation-preview",
            lambda r: r.fulfill(
                json={
                    "state": "done",
                    "events": [],
                    "result": {
                        "phase": "assessment",
                        "summary": "这是本轮依据 [W1]。",
                        "web_status": "已核对公开资料",
                        "web": [
                            {
                                "title": "参考资料",
                                "url": "https://example.org/",
                                "excerpt": "核对用的摘录。",
                            }
                        ],
                    },
                }
            ),
        )
        q.fill("我再补充一下。")
        page.locator("#send").click()
        turn = page.locator(".turn").last
        turn.get_by_role("button", name="查看引用 W1").click()
        expect(turn.locator(".reference-card")).to_be_focused()
        expect(turn.locator(".reference-card a")).to_have_text("[W1] 参考资料 ↗")
        assert not errors, errors
        print(
            "PASS: integrated consultations, urgent follow-up, session isolation, search, source disclosure, local import/export, old route removal, desktop/mobile, simulated cancel/error recovery."
        )
        browser.close()


if __name__ == "__main__":
    main()
