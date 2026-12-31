"""Focused Phase 3 design-only test. Requires Python Playwright and Chromium."""
import os
from playwright.sync_api import sync_playwright, expect

BASE = os.getenv("AXORA_PREVIEW_URL", "http://127.0.0.1:8765")
with sync_playwright() as playwright:
    browser = playwright.chromium.launch(
        executable_path=os.getenv("CHROMIUM_PATH", "/usr/bin/chromium"),
        args=["--no-sandbox"],
    )
    page = browser.new_page(viewport={"width": 1440, "height": 1000})
    errors = []
    page.on("pageerror", lambda err: errors.append(str(err)))
    page.goto(BASE + "/#/studio/video")
    expect(page.locator(".video-mode-card")).to_have_count(3)
    expect(page.locator(".cost-card strong")).to_have_text("4 demo credits")
    page.locator("#motion").select_option("pan")
    page.locator("#duration").select_option("extended")
    page.locator('[data-key="ratio"][data-value="9:16"]').click()
    page.get_by_role("button", name="Generate preview · demo", exact=True).click()
    page.get_by_role("button", name="Upscale this preview", exact=True).wait_for(timeout=15000)
    expect(page.locator(".video-meta")).to_contain_text("9:16")
    expect(page.locator(".video-meta")).to_contain_text("Extended")
    expect(page.locator(".video-meta")).to_contain_text("Pan")
    page.get_by_role("button", name="Upscale this preview", exact=True).click()
    expect(page.locator("#prompt")).to_have_count(0)
    expect(page.locator("#videoTarget")).to_have_value("1080p")
    expect(page.locator(".cost-card strong")).to_have_text("6 demo credits")
    expect(page.locator(".video-source-card")).to_contain_text("9:16")
    page.get_by_role("button", name="Upscale video · demo", exact=True).click()
    expect(page.locator(".video-result")).to_contain_text("Source preserved", timeout=15000)
    for value in ("1080p", "9:16", "Extended", "Pan", "Preview storyboard · 480p"):
        expect(page.locator(".video-result")).to_contain_text(value)
    page.get_by_role("link", name="Media library", exact=True).click()
    card = page.locator(".media-card").filter(has_text="Upscaled storyboard · 1080p")
    card.get_by_role("button", name="Upscale video · demo", exact=True).click()
    expect(page.locator("#videoTarget option")).to_have_count(1)
    expect(page.locator("#videoTarget")).to_have_value("4K")
    page.locator("#videoSourceType").select_option("local")
    expect(page.get_by_role("button", name="Upscale video · demo", exact=True)).to_be_disabled()
    page.locator('[data-key="videoMode"][data-value="full"]').click()
    page.locator("#funding").select_option("paid")
    page.locator("#count").select_option("2")
    page.locator("#videoFullResolution").select_option("720p")
    expect(page.locator(".cost-card strong")).to_have_text("24 demo credits")
    page.locator("#funding").select_option("promotional")
    expect(page.locator("#count")).to_have_count(0)
    expect(page.locator(".cost-card strong")).to_have_text("12 demo credits")
    page.get_by_role("button", name="Generate full quality · demo", exact=True).click()
    page.get_by_role("button", name="Cancel demo job", exact=True).click()
    expect(page.locator("#toast")).to_contain_text("cancelled")
    assert not page.evaluate("document.documentElement.scrollWidth > document.documentElement.clientWidth")
    assert not errors, errors
    browser.close()
