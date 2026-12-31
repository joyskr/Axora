"""Foundation browser smoke; serve the built SPA through Vite preview first."""
import os
from playwright.sync_api import sync_playwright, expect

BASE = os.getenv("AXORA_WEB_URL", "http://127.0.0.1:4173")
routes = [
    "/", "/features", "/pricing", "/help", "/legal", "/login", "/signup",
    "/app", "/studio/image", "/studio/video", "/upscale", "/projects",
    "/project/demo", "/library", "/favorites", "/history", "/presets",
    "/billing", "/settings", "/admin", "/admin/jobs", "/admin/workers",
    "/admin/users", "/admin/access", "/admin/models", "/admin/pricing",
    "/admin/subscriptions", "/admin/payments", "/admin/storage", "/admin/deletions",
    "/admin/moderation", "/admin/flags", "/admin/analytics", "/admin/audit",
]
with sync_playwright() as playwright:
    browser = playwright.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH", "/usr/bin/chromium"), args=["--no-sandbox"])
    page = browser.new_page(viewport={"width": 1440, "height": 900})
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    # Explicit CSP verification for the locally built demo: no unsafe-eval or inline scripts.
    def document_csp(route):
        if route.request.resource_type == "document":
            response = route.fetch()
            route.fulfill(response=response, headers={**response.headers, "content-security-policy": "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; object-src 'none'; base-uri 'self'"})
        else:
            route.continue_()
    page.route(BASE + "/**", document_csp)
    calls = []
    page.on("request", lambda request: calls.append(request.url) if "/api/v1" in request.url or "/internal/v1" in request.url else None)
    for width in (1440, 390, 320):
        page.set_viewport_size({"width": width, "height": 900})
        for route in routes:
            page.goto(BASE + route)
            expect(page.locator("main h1")).to_be_visible()
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1"), f"overflow at {width} {route}"
            assert page.locator("img").evaluate_all("(images) => images.every(i => !i.complete || i.naturalWidth > 0)")
    for width in (1440, 390, 320):
        page.set_viewport_size({"width": width, "height": 900})
        page.goto(BASE + "/app")
        page.get_by_role("button", name="Load demo data").click()
        expect(page.get_by_role("status").filter(has_text="Loaded Demo workspace")).to_be_visible()
        expect(page.get_by_text("Sample paid credits")).to_be_visible()
        expect(page.get_by_text("Demo image capability", exact=True)).to_be_visible()
        expect(page.get_by_text("0 jobs · 0 projects · 0 library items", exact=False)).to_be_visible()
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1"), f"demo overflow at {width}"
        assert page.evaluate("Object.keys(localStorage).every(k => k.toLowerCase().includes('theme')) && sessionStorage.length === 0 && document.cookie === ''")
        page.get_by_role("button", name="Clear demo session").click()
        expect(page.get_by_role("button", name="Load demo data")).to_be_visible()
    page.goto(BASE + "/app")
    page.get_by_role("button", name="Open navigation").click()
    expect(page.get_by_role("dialog", name="Workspace navigation")).to_be_visible()
    page.get_by_role("dialog").get_by_role("link", name="Video studio").click()
    expect(page.locator("main h1")).to_have_text("Video studio")
    expect(page.locator("dialog")).not_to_be_visible()
    page.get_by_role("button", name="Open navigation").click()
    page.keyboard.press("Escape")
    expect(page.locator("dialog")).not_to_be_visible()
    page.get_by_role("button", name="Light", exact=True).click()
    expect(page.locator("html")).to_have_attribute("data-theme", "light")
    page.reload()
    expect(page.locator("html")).to_have_attribute("data-theme", "light")
    page.goto(BASE + "/not-a-route")
    expect(page.locator("main h1")).to_have_text("Page not found")
    page.goto(BASE + "/")
    page.locator(".skip").focus()
    page.keyboard.press("Enter")
    expect(page.locator("#main")).to_be_focused()
    assert not errors, errors
    assert not calls, calls
    page.set_viewport_size({"width": 1440, "height": 900})
    page.get_by_role("button", name="Dark", exact=True).click()
    page.screenshot(path="/tmp/axora-phase4-landing.png")
    page.goto(BASE + "/app")
    page.screenshot(path="/tmp/axora-phase4-workspace.png")
    print("PASS 34 routes × 3 viewport widths; direct links, mobile drawer/Escape, theme persistence, skip-link, 404, demo load/clear at 3 widths with strict script CSP, no sensitive browser persistence, API/internal calls or page errors.")
    browser.close()
