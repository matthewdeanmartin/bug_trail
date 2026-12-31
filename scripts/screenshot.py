"""
Take the screenshot used in the READMEs and on the website, from sample data.

Run with `make screenshot`. Needs Microsoft Edge or Google Chrome.
"""

import logging
import os
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

from playwright.sync_api import Browser, Error, Playwright, sync_playwright

import bug_trail_core

ROOT = Path(__file__).parent.parent
SAMPLE = ROOT / "scripts/screenshot_sample"
# The READMEs link to the first. GitHub Pages publishes only the homepage folder.
TARGETS = [ROOT / "img/screenshot.png", ROOT / "homepage/screenshot.png"]


def log_sample_errors(db_path: str) -> None:
    """Run the sample as if installed elsewhere, so that no real path or user name is visible"""
    handler = bug_trail_core.BugTrailHandler(db_path, minimum_level=logging.INFO)
    logger = logging.getLogger("receipts")
    logger.setLevel(logging.INFO)
    logger.addHandler(handler)
    # Relative file names: the viewer looks them up in the source folder.
    os.chdir(SAMPLE)
    code = compile(Path("worker.py").read_text(encoding="utf-8"), "worker.py", "exec")
    exec(code, {"__name__": "worker", "__file__": "worker.py"})  # nosec
    handler.close()


def launch(playwright: Playwright) -> Browser:
    """Use an installed browser rather than downloading one"""
    for channel in ("msedge", "chrome"):
        try:
            return playwright.chromium.launch(channel=channel)
        except Error:
            continue
    raise SystemExit("Install Microsoft Edge or Google Chrome")


def main() -> None:
    """Start the viewer on the sample data and photograph the error"""
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
    url = f"http://127.0.0.1:{port}"
    # The viewer may still hold the database when Windows deletes the folder.
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        db_path = str(Path(folder) / "sample.db")
        log_sample_errors(db_path)
        command = [sys.executable, "-m", "bug_trail", "start", "--port", str(port)]
        command += ["--db", db_path, "--source", str(SAMPLE), "--config", "none"]
        server = subprocess.Popen(command, stdout=subprocess.DEVNULL)
        try:
            for _ in range(100):
                try:
                    urllib.request.urlopen(f"{url}/health").close()
                    break
                except OSError:
                    time.sleep(0.1)
            with sync_playwright() as playwright:
                browser = launch(playwright)
                page = browser.new_page(
                    viewport={"width": 1100, "height": 900}, device_scale_factor=1.5
                )
                page.goto(url)
                page.click("text=No receipt for order 42")
                page.wait_for_load_state("networkidle")
                # From the top to the end of the stack
                stack = page.locator(".usa-accordion").bounding_box()
                assert stack is not None
                height = stack["y"] + stack["height"] + 24
                image = page.screenshot(
                    full_page=True,
                    clip={"x": 0, "y": 0, "width": 1100, "height": height},
                )
                for target in TARGETS:
                    target.write_bytes(image)
                browser.close()
        finally:
            server.terminate()
            server.wait()
    print(*TARGETS, sep="\n")


if __name__ == "__main__":
    main()
