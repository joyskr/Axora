"""Opt-in real browser/HTTPS/FastAPI/PostgreSQL test; never uses production providers."""

import os
import secrets
import socket
import subprocess
import threading
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid7

import pytest
import uvicorn
from pydantic import SecretStr
from sqlalchemy import create_engine, event, text
from starlette.responses import FileResponse
from starlette.staticfiles import StaticFiles
from test_postgres import _published_free_plan, database  # noqa: F401

from axora_api.config import Settings
from axora_api.identity.browser_sessions import BrowserSessions
from axora_api.identity.rbac import RbacService
from axora_api.identity.recovery_mfa import totp
from axora_api.identity.registration import RegistrationService
from axora_api.main import create_app

pytestmark = pytest.mark.postgres


@pytest.mark.skipif(not os.getenv("AXORA_BROWSER_AUTH"), reason="Opt-in browser integration")
def test_real_browser_identity(database, tmp_path, monkeypatch):  # noqa: F811
    from playwright.sync_api import expect, sync_playwright

    url, admin = database
    dist = Path(os.environ["AXORA_BROWSER_DIST"]).resolve()
    assert (dist / "index.html").is_file()
    axe_source = Path(os.environ["AXE_CORE_PATH"]).read_text()
    axe_checks = []
    now = [datetime.now(UTC)]
    ticks = [120.0]
    monkeypatch.setattr("axora_api.identity.registration.monotonic", lambda: ticks[0])
    monkeypatch.setattr("axora_api.identity.recovery_mfa._now", lambda _: now[0])

    def step():
        now[0] += timedelta(seconds=30)
        ticks[0] += 60

    class Mail:
        def __init__(self):
            self.tokens = {}

        def send(self, email, challenge):
            self.tokens[email] = challenge.token.get_secret_value()

    class Vault:
        def __init__(self):
            self.values = {}

        def put(self, secret):
            key = str(uuid7())
            self.values[key] = secret
            return key

        def get(self, key):
            return self.values.get(key)

    engines = []

    def engine(role):
        db = create_engine(url, hide_parameters=True)
        engines.append(db)

        @event.listens_for(db, "begin")
        def assume_role(conn):
            conn.exec_driver_sql(f"SET LOCAL ROLE {role}")

        return db

    with admin.begin() as conn:
        if (
            conn.execute(
                text("SELECT id FROM commerce.subscription_plans WHERE code='FREE'")
            ).scalar_one_or_none()
            is None
        ):
            _published_free_plan(conn)
    cert, key = tmp_path / "test.pem", tmp_path / "key.pem"
    subprocess.run(
        [
            "openssl",
            "req",
            "-x509",
            "-newkey",
            "rsa:2048",
            "-nodes",
            "-days",
            "1",
            "-subj",
            "/CN=localhost",
            "-keyout",
            str(key),
            "-out",
            str(cert),
        ],
        check=True,
        capture_output=True,
    )
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    origin = f"https://127.0.0.1:{sock.getsockname()[1]}"
    mail = Mail()
    registration = RegistrationService(
        engine=engine("axora_registration_runtime"),
        delivery=mail,
        origin=origin,
        terms_version="test-v1",
        region="IN",
        currency="INR",
    )
    sessions = BrowserSessions(
        engine=engine("axora_session_runtime"),
        signing_key=SecretStr(secrets.token_urlsafe(32)),
        origin=origin,
        factor_secrets=Vault(),
        recovery_delivery=mail,
    )
    app = create_app(
        Settings(database_url=SecretStr(url)),
        registration=registration,
        browser_sessions=sessions,
        rbac=RbacService(engine("axora_rbac_runtime")),
    )

    @event.listens_for(app.state.engine, "begin")
    def business_role(conn):
        conn.exec_driver_sql("SET LOCAL ROLE axora_api_runtime")

    app.mount("/assets", StaticFiles(directory=dist / "assets"))

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        if path.startswith("api/"):
            return FileResponse(dist / "index.html", status_code=404)
        return FileResponse(
            dist / "index.html",
            headers={
                "Cache-Control": "no-store",
                "Content-Security-Policy": "default-src 'self'; script-src 'self'; "
                "style-src 'self'; "
                "img-src 'self' data:; connect-src 'self'; object-src 'none'; base-uri 'none'",
            },
        )

    server = uvicorn.Server(
        uvicorn.Config(
            app,
            ssl_keyfile=str(key),
            ssl_certfile=str(cert),
            access_log=False,
            log_level="warning",
        )
    )
    thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
    thread.start()
    try:
        for _ in range(100):
            if server.started:
                break
            time.sleep(0.05)
        assert server.started
        email = f"{uuid7()}@example.com"
        password = "Synthetic browser passphrase only"
        updated = "Updated synthetic browser passphrase"
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(
                executable_path=os.getenv("CHROMIUM_PATH"), args=["--no-sandbox"]
            )
            context = browser.new_context(ignore_https_errors=True)
            page = context.new_page()
            page.on(
                "requestfailed",
                lambda r: print("Browser request failed:", r.resource_type, r.failure),
            )
            page.set_viewport_size({"width": 390, "height": 844})

            def audit(label):
                # Use actual theme controls and real rendered state; never return form contents.
                for theme in ("Dark", "Light"):
                    page.get_by_role("button", name=theme, exact=True).click()
                    expect(page.locator("html")).to_have_attribute("data-theme", theme.lower())
                    for width in (320, 390, 1440):
                        page.set_viewport_size({"width": width, "height": 900})
                        assert page.evaluate(
                            "document.documentElement.scrollWidth <= innerWidth + 1"
                        ), f"{label}: horizontal overflow at {width}px in {theme}"
                        if width == 320:
                            continue
                        if not page.evaluate("typeof axe !== 'undefined'"):
                            page.evaluate(axe_source)
                        findings = page.evaluate(
                            """async () => (await axe.run({runOnly:{type:'tag',values:[
                              'wcag2a','wcag2aa','wcag21a','wcag21aa','wcag22aa'
                            ]}})).violations.map(v => ({
                              rule:v.id, targets:v.nodes.map(n=>n.target)
                            }))"""
                        )
                        assert not findings, f"{label}/{theme}/{width}: {findings}"
                        axe_checks.append((label, theme, width))
                page.set_viewport_size({"width": 390, "height": 844})
                page.get_by_role("button", name="Dark", exact=True).click()

            page.goto(origin + "/signup")
            expect(page.get_by_role("heading", name="Create account")).to_be_visible()
            audit("signup")
            page.get_by_label("Email", exact=True).fill(email)
            page.get_by_label("Password", exact=True).fill(password)
            page.get_by_role("checkbox").check()
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            with page.expect_response(
                lambda r: r.url.endswith("/auth/registration-requests")
            ) as registered:
                page.get_by_role("button", name="Create account").click()
            assert registered.value.status == 202
            expect(page.get_by_role("status")).to_contain_text("check your email")
            assert not any(c["name"].startswith("axora_") for c in context.cookies())
            page.goto(origin + "/verify-email")
            expect(page.get_by_role("heading", name="Verify email")).to_be_visible()
            audit("verify-email")
            page.get_by_label("Token from your email").fill(mail.tokens[email])
            page.get_by_role("button", name="Verify email").click()
            expect(page.get_by_role("status")).to_contain_text("Verification completed")

            page.goto(origin + "/resend-verification")
            expect(page.get_by_role("heading", name="Resend verification")).to_be_visible()
            audit("resend-verification")
            page.goto(origin + "/login")
            expect(page.get_by_role("heading", name="Sign in")).to_be_visible()
            audit("login")

            def login(value):
                page.goto(origin + "/login")
                page.get_by_label("Email", exact=True).fill(email)
                page.get_by_label("Password", exact=True).fill(value)
                page.get_by_role("button", name="Sign in", exact=True).click()

            login(password)
            expect(page.get_by_role("heading", name="Account & security")).to_be_visible()
            page.get_by_role("button", name="Load credit balance").click()
            expect(page.get_by_text("Paid credits: 0", exact=True)).to_be_visible()
            expect(page.get_by_text("Promotional credits: 0", exact=True)).to_be_visible()
            audit("account-security")
            cookies = {c["name"]: c for c in context.cookies()}
            assert cookies["axora_access"]["httpOnly"] and cookies["axora_refresh"]["httpOnly"]
            assert all(
                cookies[n]["secure"] for n in ("axora_access", "axora_refresh", "axora_csrf")
            )
            assert page.evaluate("localStorage.getItem('access_token')") is None
            page.reload()
            expect(page.get_by_role("heading", name="Account & security")).to_be_visible()
            other = context.new_page()
            other.goto(origin + "/settings")
            expect(other.get_by_role("heading", name="Account & security")).to_be_visible()
            page.get_by_role("button", name="Load sessions and workspaces").click()
            expect(page.get_by_text("Current session", exact=False)).to_be_visible()
            page.goto(origin + "/admin/users")
            expect(page.get_by_role("heading", name="Administration access")).to_be_visible()
            audit("admin-permission-form")
            page.get_by_role("button", name="Load users").click()
            expect(page.get_by_role("status")).to_contain_text("do not have access")
            page.get_by_label("User ID").fill(str(uuid7()))
            page.get_by_label("Reason").fill("Synthetic denied assignment")
            page.once("dialog", lambda dialog: dialog.accept())
            with page.expect_response(
                lambda r: r.request.method == "PUT" and r.url.endswith("/roles")
            ) as denied:
                page.get_by_role("button", name="Apply role change").click()
            assert denied.value.status == 403
            expect(page.get_by_role("status")).to_contain_text("do not have access")
            page.goto(origin + "/studio/image")
            expect(page.get_by_role("heading", name="Not connected yet")).to_be_visible()
            page.goto(origin + "/settings")
            page.get_by_role("button", name="Set up authenticator").click()
            expect(page.locator("code")).to_be_visible()
            audit("mfa-enrollment")
            secret = SecretStr(page.locator("code").inner_text())
            page.get_by_label("Authenticator code").fill(
                totp(secret, int(now[0].timestamp()) // 30)
            )
            page.get_by_role("button", name="Confirm authenticator").click()
            expect(page.get_by_role("status")).to_contain_text("Authenticator verified")
            page.get_by_role("button", name="Sign out").click()
            expect(page.get_by_role("heading", name="Sign in")).to_be_visible()
            expect(other.get_by_role("heading", name="Sign in")).to_be_visible()
            step()
            login(password)
            expect(page.get_by_role("heading", name="Verify authenticator")).to_be_visible()
            audit("mfa-challenge")
            page.get_by_label("Authenticator code").fill(
                totp(secret, int(now[0].timestamp()) // 30)
            )
            page.get_by_role("button", name="Verify authenticator").click()
            expect(page.get_by_role("heading", name="Account & security")).to_be_visible()
            page.get_by_role("button", name="Sign out").click()
            expect(page.get_by_role("heading", name="Sign in")).to_be_visible()
            step()
            page.goto(origin + "/forgot-password")
            expect(page.get_by_role("heading", name="Recover password")).to_be_visible()
            audit("forgot-password")
            page.get_by_label("Email", exact=True).fill(email)
            page.get_by_role("button", name="Recover password").click()
            expect(page.get_by_role("status")).to_contain_text("recovery instructions")
            page.goto(origin + "/reset-password")
            expect(page.get_by_role("heading", name="Reset password")).to_be_visible()
            audit("reset-password")
            page.get_by_label("New password").fill(updated)
            page.get_by_label("Token from your email").fill(mail.tokens[email])
            page.get_by_role("button", name="Reset password").click()
            expect(page.get_by_role("heading", name="Sign in")).to_be_visible()
            step()
            login(updated)
            expect(page.get_by_role("heading", name="Verify authenticator")).to_be_visible()
            page.get_by_label("Authenticator code").fill(
                totp(secret, int(now[0].timestamp()) // 30)
            )
            page.get_by_role("button", name="Verify authenticator").click()
            expect(page.get_by_role("heading", name="Account & security")).to_be_visible()
            assert len(axe_checks) == 40
            print("Live authentication: 40 WCAG scans and 60 reflow checks passed.")
            context.close()
            browser.close()
    finally:
        server.should_exit = True
        thread.join(timeout=10)
        sock.close()
        for db in engines:
            db.dispose()
