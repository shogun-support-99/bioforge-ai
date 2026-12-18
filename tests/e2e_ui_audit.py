"""BioForge UI audit: themes, stories, receipts, benchmark, dossier."""
from __future__ import annotations

import os
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = os.environ.get("BIOFORGE_URL", "http://localhost:8000")
SHOTS = Path(__file__).resolve().parent / "audit_artifacts" / "screenshots"
SHOTS.mkdir(parents=True, exist_ok=True)

failures: list[str] = []


def check(ok: bool, label: str, detail: str = "") -> None:
    print(("PASS " if ok else "FAIL ") + label + ((" :: " + detail) if detail else ""), flush=True)
    if not ok:
        failures.append(label + (" " + detail if detail else ""))


def rgb_lum(value: str) -> int:
    parts = [int(p) for p in value.replace("rgba(", "").replace("rgb(", "").replace(")", "").split(",")[:3]]
    return max(parts)


def make_page(browser, width, height, theme):
    ctx = browser.new_context(
        viewport={"width": width, "height": height},
        device_scale_factor=1,
        reduced_motion="no-preference",
        accept_downloads=True,
    )
    ctx.add_init_script("try { localStorage.setItem('bf-theme', '%s'); } catch (e) {}" % theme)
    page = ctx.new_page()
    page.set_default_timeout(45000)
    return ctx, page


def attach_errors(page, errors: list[str]):
    page.on("console", lambda msg: errors.append("console: " + msg.text) if msg.type == "error" else None)
    page.on("pageerror", lambda exc: errors.append("pageerror: " + str(exc)))
    page.on("requestfailed", lambda req: errors.append("requestfailed: " + req.url + " " + str(req.failure)))


def run_combo(browser, width, height, theme):
    tag = f"{width}x{height}-{theme}"
    errors: list[str] = []
    ctx, page = make_page(browser, width, height, theme)
    attach_errors(page, errors)
    try:
        page.goto(BASE + "/", wait_until="networkidle")
        page.wait_for_timeout(2600)
        bg = page.evaluate("() => getComputedStyle(document.body).backgroundColor")
        lum = rgb_lum(bg)
        want_light = theme == "porcelain"
        check((lum > 235) if want_light else (lum < 25), f"{tag} body RGB", bg)

        cards = page.locator('[data-testid^="story-card-"]')
        check(cards.count() == 3, f"{tag} three discovery stories", str(cards.count()))
        for story_id in ("egfr-t790m", "rfd4-binder", "clopidogrel-cyp2c19"):
            check(page.locator('[data-testid="story-card-' + story_id + '"]').count() == 1, f"{tag} story {story_id}")

        page.locator('[data-testid="story-verify-egfr-t790m"]').click()
        page.locator('[data-testid="verify-drawer"]').wait_for(state="visible")
        page.wait_for_timeout(700)
        digest = page.locator('[data-testid="verify-hash"]').inner_text()
        engine = page.locator('[data-testid="verify-engine"]').inner_text()
        ms = page.locator('[data-testid="verify-ms"]').inner_text()
        check(digest.startswith("sha256:"), f"{tag} SHA-256 receipt", digest[:28])
        check("rust-pyo3" in engine, f"{tag} engine tag", engine)
        check("ms" in ms, f"{tag} live latency", ms)
        page.screenshot(path=str(SHOTS / f"ui-{tag}-verify.png"))
        page.keyboard.press("Escape")
        page.wait_for_timeout(300)

        page.goto(BASE + "/studio/hit-to-lead", wait_until="networkidle")
        page.wait_for_timeout(1400)
        if width >= 1024:
            page.locator('[data-testid="methods-button"]').click()
        else:
            page.get_by_role("button", name="Open studio navigation").click()
            page.locator('[data-testid="mobile-methods-button"]').click()
        page.locator('[data-testid="methods-modal"]').wait_for(state="visible")
        page.wait_for_timeout(500)
        engine_text = page.locator('[data-testid="engine-benchmark"]').inner_text()
        check("rust-pyo3" in engine_text, f"{tag} methods engine badge", engine_text[:80])
        page.locator('[data-testid="run-benchmark"]').click()
        page.locator('[data-testid="benchmark-table"]').wait_for(state="visible")
        rows = page.locator('[data-testid="benchmark-table"] tbody tr').count()
        check(rows == 4, f"{tag} live benchmark rows", str(rows))
        page.screenshot(path=str(SHOTS / f"ui-{tag}-benchmark.png"))
        page.keyboard.press("Escape")
        page.wait_for_timeout(400)

        # Permalink replay + hero -> 3Dmol handoff
        page.goto(BASE + "/", wait_until="networkidle")
        page.wait_for_timeout(1600)
        page.locator('[data-testid="story-card-egfr-t790m"] a').first.click()
        page.wait_for_url("**/studio/mutation-docking**", timeout=20000)
        page.wait_for_timeout(2600)
        check("story=egfr-t790m" in page.url, f"{tag} story permalink", page.url)
        hero_count = page.locator('[data-testid="hero-3d-canvas"]').count()
        check(hero_count == 0, f"{tag} hero canvas disposed", str(hero_count))
        canvases = page.evaluate("() => Array.from(document.querySelectorAll('canvas')).filter(c => c.offsetWidth > 100 && c.offsetHeight > 100).length")
        check(canvases >= 1, f"{tag} mutation 3D canvas active", str(canvases))

        # 1-page dossier PDF
        if width >= 1024:
            trigger = page.locator('[data-testid="onepage-button"]')
        else:
            page.get_by_role("button", name="Open studio navigation").click()
            trigger = page.locator('[data-testid="mobile-onepage"]')
        with page.expect_download(timeout=20000) as info:
            trigger.click()
        download = info.value
        path = download.path()
        data = Path(path).read_bytes() if path else b""
        check(data.startswith(b"%PDF"), f"{tag} 1-page dossier PDF", str(len(data)) + " bytes")
        check(download.suggested_filename.endswith(".pdf"), f"{tag} dossier filename", download.suggested_filename)
        page.wait_for_timeout(400)

        overflow = page.evaluate("() => ({scroll: document.documentElement.scrollWidth, client: document.documentElement.clientWidth})")
        check(overflow["scroll"] <= overflow["client"] + 2, f"{tag} no horizontal overflow", str(overflow))
        page.screenshot(path=str(SHOTS / f"ui-{tag}-studio.png"))
        check(len(errors) == 0, f"{tag} console/network errors", "; ".join(errors[:4]))
    finally:
        ctx.close()


def main() -> int:
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        for width, height in ((1440, 900), (1366, 768), (390, 844)):
            for theme in ("porcelain", "carbon"):
                run_combo(browser, width, height, theme)
        browser.close()
    print("-" * 70)
    if failures:
        print(f"{len(failures)} FAILURES: " + "; ".join(failures[:10]))
        return 1
    print("ALL UI regression checks passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
