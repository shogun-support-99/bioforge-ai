"""Focused Playwright audit for the RFD4-Proteina Module 3 workbench."""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = os.environ.get("BIOFORGE_URL", "http://localhost:8000")
ART = Path(__file__).with_name("audit_artifacts")
ART.mkdir(parents=True, exist_ok=True)


def run_theme(browser, theme: str) -> list[str]:
    context = browser.new_context(viewport={"width": 1440, "height": 900}, device_scale_factor=1)
    context.add_init_script("try { localStorage.setItem('bf-theme', '%s'); } catch (e) {}" % theme)
    page = context.new_page()
    page.set_default_timeout(30000)
    console_errors: list[str] = []
    page_errors: list[str] = []
    failed_apis: list[str] = []
    page.on("console", lambda msg: console_errors.append(msg.text) if msg.type == "error" else None)
    page.on("pageerror", lambda exc: page_errors.append(str(exc)))
    page.on(
        "response",
        lambda response: failed_apis.append(str(response.status) + " " + response.url)
        if response.status >= 400 and "/api/" in response.url
        else None,
    )
    try:
        page.goto(BASE + "/studio/mutation-docking", wait_until="domcontentloaded")
        page.wait_for_timeout(4500)
        page.get_by_role("tab", name="De Novo Design (RFD4-Proteina)", exact=True).click()
        page.get_by_text("Cached RFD4-Proteina Reference", exact=True).first.wait_for(timeout=30000)
        page.get_by_role("button", name="EGFR Binder · 60 aa / 20 steps", exact=True).click()
        page.wait_for_timeout(1800)
        panel = page.get_by_label("De Novo Design RFD4-Proteina")
        assert "EGFR Binder" in panel.inner_text()
        assert panel.locator("canvas").count() >= 1, "RFD4 mmCIF canvas missing"

        page.get_by_label("RFD4 task").select_option("monomer")
        length = page.get_by_label("Design length")
        steps = page.get_by_label("Diffusion steps")
        length.fill("64")
        assert length.input_value() == "64"
        steps.fill("22")
        assert steps.input_value() == "22"
        length.fill("60")
        steps.fill("20")

        with page.expect_response(
            lambda response: "/api/mutation-docking/rfd4/design" in response.url
            and response.request.method == "POST",
            timeout=100000,
        ) as response_info:
            page.get_by_role("button", name="Generate Design", exact=True).click()
        response = response_info.value
        assert response.status == 200, "RFD4 design returned " + str(response.status)
        payload = response.json()
        assert payload["mmcif_data"].startswith("data_")
        assert len(payload["sequence"]) == 60
        assert payload["residue_count"] == 60
        assert payload["diffusion_steps"] == 20
        assert payload["source"] in {"Live NVIDIA RFD4-Proteina NIM", "Cached RFD4-Proteina Reference"}
        page.get_by_text(payload["source"], exact=True).first.wait_for(timeout=30000)
        page.wait_for_timeout(1200)

        with page.expect_download(timeout=30000) as download_info:
            page.get_by_role("button", name="Download .CIF", exact=True).click()
        download = download_info.value
        path = download.path()
        assert path and os.path.getsize(path) > 500, "CIF download is empty"
        assert download.suggested_filename.endswith(".cif")

        assert not console_errors, "console errors: " + " | ".join(console_errors[:4])
        assert not page_errors, "page errors: " + " | ".join(page_errors[:4])
        assert not failed_apis, "failed APIs: " + " | ".join(failed_apis[:4])
        screenshot = ART / ("rfd4_%s_1440x900.png" % theme)
        page.screenshot(path=str(screenshot), full_page=False)
        return [
            payload["source"],
            "60 aa / 20 steps",
            "CIF %d B" % os.path.getsize(path),
            "0 console/API errors",
            str(screenshot),
        ]
    finally:
        context.close()


def main() -> int:
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(
            headless=True,
            args=["--enable-webgl", "--ignore-gpu-blocklist", "--use-gl=swiftshader", "--enable-unsafe-swiftshader"],
        )
        try:
            for theme in ("carbon", "porcelain"):
                started = time.time()
                notes = run_theme(browser, theme)
                print("PASS %s RFD4-Proteina (%.1fs) · %s" % (theme, time.time() - started, " · ".join(notes)))
                sys.stdout.flush()
        finally:
            browser.close()
    print("2/2 RFD4 theme audits passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
