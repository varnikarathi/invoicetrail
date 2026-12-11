"""Playwright UI verification at true 375px and 1280px viewports.

Tests:
1. True 375x812 and 1280x800 rendering with scrollWidth <= innerWidth on all 4 screens.
2. Saves screenshots to docs/screenshots/.
3. Keyboard navigation (Tab focus-visible, labels on search/filter, Confirm/Reject by keyboard).
4. Error states on failed API calls (Overview, Invoices, and Review decision).

Usage (with backend on :8000 and frontend on :3000):
    python scripts/test_ui_playwright.py
"""

from __future__ import annotations

from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
SCREENSHOTS_DIR = ROOT / "docs" / "screenshots"
FRONTEND_URL = "http://localhost:3000"
CHROME_PATH = r"C:\Program Files\Google\Chrome\Application\chrome.exe"


def _assert_no_horizontal_overflow(page, label: str) -> None:
    metrics = page.evaluate(
        "() => ({ scrollWidth: document.documentElement.scrollWidth, innerWidth: window.innerWidth })"
    )
    assert metrics["scrollWidth"] <= metrics["innerWidth"], (
        f"{label}: horizontal overflow detected: "
        f"scrollWidth={metrics['scrollWidth']} > innerWidth={metrics['innerWidth']}"
    )


def run() -> None:
    SCREENSHOTS_DIR.mkdir(parents=True, exist_ok=True)

    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=CHROME_PATH, headless=True)

        # 1. Capture & assert no horizontal overflow at 375x812 and 1280x800
        for width, height, tag in [(375, 812, "375"), (1280, 800, "1280")]:
            context = browser.new_context(viewport={"width": width, "height": height})
            page = context.new_page()

            # Overview
            page.goto(f"{FRONTEND_URL}/", wait_until="networkidle")
            page.wait_for_selector("text=Needs attention")
            _assert_no_horizontal_overflow(page, f"overview_{tag}")
            page.screenshot(path=str(SCREENSHOTS_DIR / f"overview_{tag}.png"), full_page=False)

            # Invoices
            page.goto(f"{FRONTEND_URL}/invoices", wait_until="networkidle")
            page.wait_for_selector("text=INV-2026-007")
            _assert_no_horizontal_overflow(page, f"invoices_{tag}")
            page.screenshot(path=str(SCREENSHOTS_DIR / f"invoices_{tag}.png"), full_page=False)

            # Invoice detail (INV-2026-007)
            page.click("text=INV-2026-007")
            page.wait_for_selector("text=Payment history")
            page.wait_for_selector("text=Partly paid")
            if tag == "1280":
                gen_btn = page.get_by_role("button", name="Generate reminder draft")
                if gen_btn.count() > 0:
                    gen_btn.click()
                    page.wait_for_selector("text=Status: draft")
            _assert_no_horizontal_overflow(page, f"detail_{tag}")
            page.screenshot(path=str(SCREENSHOTS_DIR / f"detail_{tag}.png"), full_page=False)

            # Review
            page.goto(f"{FRONTEND_URL}/review", wait_until="networkidle")
            page.wait_for_selector("text=Incoming email")
            _assert_no_horizontal_overflow(page, f"review_{tag}")
            page.screenshot(path=str(SCREENSHOTS_DIR / f"review_{tag}.png"), full_page=False)

            # Ask
            page.goto(f"{FRONTEND_URL}/ask", wait_until="networkidle")
            page.wait_for_selector("label[for='ask-input']")
            _assert_no_horizontal_overflow(page, f"ask_{tag}")
            if tag == "1280":
                page.fill("#ask-input", "What is the total overdue?")
                page.get_by_role("button", name="Ask").click()
                page.wait_for_selector("text=Total overdue:")
            page.screenshot(path=str(SCREENSHOTS_DIR / f"ask_{tag}.png"), full_page=False)

            context.close()

        # 2. Keyboard accessibility & label verification
        context = browser.new_context(viewport={"width": 1280, "height": 800})
        page = context.new_page()

        # Check labels on Invoices
        page.goto(f"{FRONTEND_URL}/invoices", wait_until="networkidle")
        assert page.locator('label[for="invoice-search"]').count() == 1
        assert page.locator('label[for="status-filter"]').count() == 1

        # Tab through Overview and verify focus moves and has visible outline
        page.goto(f"{FRONTEND_URL}/", wait_until="networkidle")
        page.wait_for_selector("text=Needs attention")
        visited_tags: list[str] = []
        for _ in range(6):
            page.keyboard.press("Tab")
            info = page.evaluate(
                """() => {
                    const el = document.activeElement;
                    const style = window.getComputedStyle(el);
                    return { tag: el.tagName, outlineStyle: style.outlineStyle, outlineWidth: style.outlineWidth };
                }"""
            )
            visited_tags.append(info["tag"])
            if info["tag"] in ("A", "BUTTON"):
                assert info["outlineStyle"] != "none" and info["outlineWidth"] != "0px", (
                    f"Missing visible focus ring on {info}"
                )
        assert "A" in visited_tags

        # 3. Error state on Overview & Invoices
        page.route("**/api/overview", lambda route: route.fulfill(status=500, body="Server error"))
        page.goto(f"{FRONTEND_URL}/", wait_until="networkidle")
        page.wait_for_selector('[role="alert"]')
        assert "Could not load overview" in page.inner_text('[role="alert"]')
        page.unroute("**/api/overview")

        page.route("**/api/invoices*", lambda route: route.fulfill(status=500, body="Server error"))
        page.goto(f"{FRONTEND_URL}/invoices", wait_until="networkidle")
        page.wait_for_selector('[role="alert"]')
        assert "Could not load invoices" in page.inner_text('[role="alert"]')
        page.unroute("**/api/invoices*")

        # 4. Review decision error preserves item & keyboard Reject works
        page.goto(f"{FRONTEND_URL}/review", wait_until="networkidle")
        page.wait_for_selector("text=1 of 8 items to review")

        # Simulate failed decision API call
        page.route(
            "**/api/review/*/decision",
            lambda route: route.fulfill(status=500, body="Database error"),
        )
        page.get_by_role("button", name="Reject").click()
        page.wait_for_selector("text=Could not save decision:")
        # Review item must remain visible!
        assert page.locator("text=Incoming email").is_visible()
        page.unroute("**/api/review/*/decision")

        # Now test keyboard Reject (focus Reject button, press Enter)
        reject_btn = page.get_by_role("button", name="Reject")
        reject_btn.focus()
        page.keyboard.press("Enter")
        page.wait_for_selector("text=1 of 7 items to review")

        # 5. Ask keyboard submit & error state
        page.goto(f"{FRONTEND_URL}/ask", wait_until="networkidle")
        page.locator("#ask-input").focus()
        page.keyboard.type("What is the status of INV-2026-007?")
        page.keyboard.press("Enter")
        page.wait_for_selector("text=partly_paid")

        page.route("**/api/ask", lambda route: route.fulfill(status=500, body="Ask error"))
        page.locator("#ask-input").fill("What is the total overdue?")
        page.get_by_role("button", name="Ask").click()
        page.wait_for_selector('[role="alert"]')
        assert "Could not answer question" in page.inner_text('[role="alert"]')
        page.unroute("**/api/ask")

        context.close()
        browser.close()

    print("Playwright UI tests PASSED at 375px and 1280px (including keyboard & error states).")


if __name__ == "__main__":
    run()
