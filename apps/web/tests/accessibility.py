"""Automated Phase 4 WCAG A/AA and reflow audit of the built, mock-only SPA.
Requires Playwright, Chromium and an external axe-core JS file (AXE_CORE_PATH).
Not a human accessibility certification.
"""
import ast
import json
import os
from pathlib import Path
from playwright.sync_api import sync_playwright, expect

BASE = os.getenv("AXORA_WEB_URL", "http://127.0.0.1:4173")
AXE = Path(os.environ["AXE_CORE_PATH"]).read_text()
ROUTES = next(ast.literal_eval(n.value) for n in ast.parse(Path(__file__).with_name("smoke.py").read_text()).body
              if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "routes" for t in n.targets))
TAGS = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"]
WIDTHS = (320, 390, 768, 1024, 1440)

def run():
    report = {"routes": len(ROUTES), "reflow_checks": 0, "axe_checks": 0, "overflows": [], "errors": [], "findings": []}
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=os.environ["CHROMIUM_PATH"], args=["--no-sandbox"])
        for theme in ("dark", "light"):
            page = browser.new_page(viewport={"width": 1440, "height": 900}, reduced_motion="reduce")
            page.add_init_script(f'localStorage.setItem("axora:web:theme", "{theme}")')
            page.on("pageerror", lambda e: report["errors"].append(str(e)))
            def scan(label, width):
                page.set_viewport_size({"width": width, "height": 900})
                if not page.evaluate("typeof axe !== 'undefined'"):
                    page.evaluate(AXE)
                result = page.evaluate("(tags) => axe.run({runOnly:{type:'tag',values:tags}})", TAGS)
                report["axe_checks"] += 1
                for violation in result["violations"]:
                    report["findings"].append({"theme": theme, "route": label, "width": width, "id": violation["id"],
                                               "nodes": [{"target": n["target"], "summary": n["failureSummary"]} for n in violation["nodes"]]})
            def visit(route):
                page.goto(BASE + route)
                expect(page.locator("main h1")).to_be_visible()
                page.wait_for_load_state("networkidle")
                expect(page.locator("html")).to_have_attribute("data-theme", theme)
                # Wait out lazy imports and async fixture loading; do not scan just a Suspense heading.
                if route == "/app":
                    page.get_by_role("button", name="Load demo data").click()
                    expect(page.get_by_text("Sample paid credits")).to_be_visible()
                if route.startswith("/studio") or route == "/upscale":
                    expect(page.get_by_role("button", name="Get credit quote")).to_be_visible()
                if route == "/billing":
                    expect(page.get_by_role("heading", name="Demo Starter", exact=True)).to_be_visible()
                expect(page.get_by_text("Loading synthetic administrative data…", exact=True)).to_have_count(0)
                page.wait_for_load_state("networkidle")
            for route in ROUTES:
                visit(route)
                for width in WIDTHS:
                    page.set_viewport_size({"width": width, "height": 900})
                    page.wait_for_timeout(25)
                    if not page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1"):
                        report["overflows"].append([theme, route, width, page.evaluate("document.documentElement.scrollWidth")])
                    report["reflow_checks"] += 1
                for width in (1440, 390):
                    scan(route, width)
                print(theme, route, "scanned", flush=True)
            # Representative interactive, keyboard and populated states, not just landing screens.
            page.set_viewport_size({"width": 390, "height": 900})
            visit("/studio/image")
            page.get_by_role("button", name="Open navigation").focus()
            page.keyboard.press("Enter")
            expect(page.get_by_role("dialog", name="Workspace navigation")).to_be_visible()
            scan("mobile navigation dialog", 390)
            page.keyboard.press("Escape")
            expect(page.get_by_role("button", name="Open navigation")).to_be_focused()
            page.get_by_role("button", name="Advanced", exact=True).click()
            page.get_by_label("Prompt", exact=True).fill("Accessibility fixture")
            page.get_by_role("button", name="Get credit quote").click()
            expect(page.get_by_text("Maximum demo charge")).to_be_visible()
            scan("advanced image with quote", 390)
            page.get_by_role("button", name="Generate mock image").click()
            expect(page.get_by_text("Final demo charge:", exact=False)).to_be_visible(timeout=16000)
            scan("completed image job", 390)
            visit("/studio/video")
            page.get_by_role("button", name="Advanced", exact=True).click()
            scan("advanced video", 390)
            visit("/billing")
            page.get_by_role("button", name="Subscription", exact=True).click()
            page.get_by_role("button", name="Cancel renewal", exact=True).click()
            scan("cancel renewal confirmation", 390)
            visit("/admin/jobs")
            page.get_by_role("button", name="Stage cancellation").click()
            scan("staged admin review", 390)
            page.close()
        browser.close()
    Path(os.getenv("AXORA_AUDIT_REPORT", "/tmp/axora-accessibility.json")).write_text(json.dumps(report, indent=2))
    print({k: (len(v) if isinstance(v, list) else v) for k, v in report.items()}, flush=True)
    if report["findings"] or report["overflows"] or report["errors"]:
        raise SystemExit(1)

if __name__ == "__main__":
    run()
