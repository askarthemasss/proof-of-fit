"""Optional local browser smoke. Uses existing Chromium, no dependency downloads."""
import argparse
import socket
import threading
import time
from pathlib import Path
from playwright.sync_api import sync_playwright, expect
import uvicorn
from app.main import app

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--chromium", default="/usr/bin/chromium")
    p.add_argument("--screenshot", type=Path)
    args = p.parse_args()
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(app, log_level="warning", access_log=False))
    thread = threading.Thread(target=server.run, kwargs={"sockets":[sock]}, daemon=True)
    thread.start()
    try:
        end = time.monotonic()+20
        while not server.started and time.monotonic()<end:
            time.sleep(.05)
        assert server.started, "Local API startup failed"
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=args.chromium, chromium_sandbox=True)
            try:
                page = browser.new_page(viewport={"width":1280,"height":900})
                errors = []
                page.on("pageerror", lambda e: errors.append(str(e)))
                page.goto(f"http://127.0.0.1:{port}/")
                expect(page.locator("#rows tr")).to_have_count(12)
                expect(page.locator("#summary")).to_contain_text("9 verified")
                expect(page.locator("#summary")).to_contain_text("1 failed")
                page.locator("#rows tr").filter(has_text="R08").get_by_role("button").click()
                expect(page.locator("#receipt-summary")).to_contain_text("VERIFIED")
                expect(page.locator("#observation-list")).to_contain_text("HMAC valid: true")
                expect(page.locator("#citation-list")).to_contain_text("docs.gitea.com/1.23")
                page.locator("#scenario").select_option(label="configuration changed")
                expect(page.locator("#summary")).to_contain_text("12 stale in simulation")
                expect(page.locator("#rows .stale")).to_have_count(12)
                expect(page.locator("#detail")).to_be_hidden()
                page.locator("#version").select_option("1.24.6")
                expect(page.locator("#summary")).to_contain_text("gitea-1.24.6")
                expect(page.locator("#rows tr")).to_have_count(12)
                expect(page.locator("#rows .stale")).to_have_count(0)
                page.locator("#scenario").select_option(label="pagination/token docs snapshot changed")
                expect(page.locator("#summary")).to_contain_text("4 stale in simulation")
                expect(page.locator("#rows .stale")).to_have_count(4)
                for width in (320, 375, 640, 1280):
                    page.set_viewport_size({"width": width, "height": 900})
                    assert page.evaluate("document.documentElement.scrollWidth") == width, f"document overflow at {width}px"
                assert not errors, errors
                if args.screenshot:
                    page.screenshot(path=str(args.screenshot), full_page=True)
                print("Browser smoke passed: both releases, signed webhook detail, two simulated drift cases, zero JS errors.")
            finally:
                browser.close()
    finally:
        server.should_exit = True
        thread.join(20)
        sock.close()

if __name__ == "__main__":
    main()
