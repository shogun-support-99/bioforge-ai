"""BioForge cockpit audit: palette, toolbar budget, above-fold, contrast."""
from __future__ import annotations

import os
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = os.environ.get("BIOFORGE_URL", "http://localhost:8000")
SHOTS = Path(__file__).resolve().parent / "audit_artifacts" / "screenshots"
SHOTS.mkdir(parents=True, exist_ok=True)

ROUTES = [
    ("/", "landing"),
    ("/studio/hit-to-lead", "hit-to-lead"),
    ("/studio/mutation-docking", "mutation"),
    ("/studio/disease-triage", "triage"),
    ("/studio/drug-safety", "safety"),
]
VIEWPORTS = [(1366, 768), (1440, 900), (390, 844)]
THEMES = [
    ("carbon", "Carbon"),
    ("porcelain", "Porcelain"),
]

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


def visible_export_count(page) -> int:
    return page.evaluate(
        """() => [...document.querySelectorAll('button, a')].filter(el => {
            if (el.closest('[role=dialog]')) return false;
            if (el.offsetParent === null) return false;
            return (el.innerText || '').trim() === 'Export';
        }).length"""
    )


def run_combo(browser, width, height, theme, theme_label):
    tag = f"{width}x{height}-{theme}"
    errors: list[str] = []
    ctx, page = make_page(browser, width, height, theme)
    attach_errors(page, errors)
    try:
        for path, name in ROUTES:
            page.goto(BASE + path, wait_until="networkidle")
            page.wait_for_timeout(1800)
            bg = page.evaluate("() => getComputedStyle(document.body).backgroundColor")
            lum = rgb_lum(bg)
            want_light = theme == "porcelain"
            check((lum > 235) if want_light else (lum < 25), f"{tag} {name} body RGB", bg)

            exports = visible_export_count(page)
            check(exports <= 1, f"{tag} {name} max 1 visible Export", str(exports))

            if name in {"hit-to-lead", "mutation"}:
                testid = "hit-to-lead-toolbar" if name == "hit-to-lead" else "mutation-toolbar"
                toolbar = page.locator(f'[data-testid="{testid}"]')
                count = toolbar.locator("button").count()
                check(count <= 5, f"{tag} {name} toolbar buttons <= 5", str(count))

            if name == "hit-to-lead":
                qed = page.evaluate(
                    """() => [...document.querySelectorAll('div')].some(el =>
                        el.children.length === 0 && (el.textContent || '').trim() === 'QED 0.000')"""
                )
                check(not qed, f"{tag} {name} no duplicate QED 0.000 card")

            if name == "mutation" and width == 1366:
                canvas = page.locator('[data-testid="3dmol-host"]').first.bounding_box()
                check(bool(canvas) and canvas["y"] < 240, f"{tag} mutation 3D canvas y < 240", str(canvas and round(canvas["y"], 1)))
                root = page.evaluate(
                    """() => {
                        const h3 = [...document.querySelectorAll('h3')].find(e => e.textContent.trim() === 'Contact table');
                        const root = h3 && h3.closest('div.flex.h-full');
                        return root ? root.getBoundingClientRect().top : null;
                    }"""
                )
                check(root is not None and root < 240, f"{tag} mutation contact table y < 240", str(root))

            page.screenshot(path=str(SHOTS / f"cockpit-{tag}-{name}.png"))
    finally:
        check(not errors, f"{tag} console/network errors", " | ".join(errors[:3]))
        ctx.close()


def run_palette(browser):
    errors: list[str] = []
    ctx, page = make_page(browser, 1366, 768, "carbon")
    attach_errors(page, errors)
    try:
        page.goto(BASE + "/studio/hit-to-lead", wait_until="networkidle")
        page.wait_for_timeout(1600)
        page.keyboard.press("Control+k")
        field = page.locator('[role="dialog"] [cmdk-input]').first
        field.wait_for(state="visible")
        check(field.is_visible(), "palette Control+K opens")

        field.fill("gefitinib")
        page.wait_for_timeout(1200)
        engine = page.locator('[data-testid="palette-engine"]').inner_text()
        check("rust-pyo3" in engine.lower(), "palette Rust engine label", engine)
        first = page.locator('[cmdk-item]').first.inner_text()
        first_line = first.split(chr(10))[0]
        check("gefitinib" in first_line.lower(), "palette prefix ranks Gefitinib first", first_line)

        field.fill("geftinib")
        page.wait_for_timeout(1200)
        rows = page.locator('[cmdk-item]').all_inner_texts()
        first_lines = [r.split(chr(10))[0] for r in rows[:3]]
        check(any("gefitinib" in line.lower() for line in first_lines), "palette typo tolerance", " | ".join(first_lines))

        field.fill("disease triage")
        page.wait_for_timeout(1400)
        selected = page.locator('[cmdk-item][data-selected="true"]').all_inner_texts()
        check(bool(selected) and "disease triage" in selected[0].lower(), "palette first match selected", " | ".join(selected[:1])[:80])
        page.keyboard.press("Enter")
        page.wait_for_timeout(1800)
        check("/studio/disease-triage" in page.url, "palette Enter navigates", page.url)

        reopened = False
        for _ in range(4):
            page.keyboard.press("Control+k")
            page.wait_for_timeout(900)
            if page.locator("[cmdk-input]:visible").count() > 0:
                reopened = True
                break
        check(reopened, "palette reopens")
        page.keyboard.press("Escape")
        page.wait_for_timeout(700)
        check(page.locator("[cmdk-input]:visible").count() == 0, "palette Escape closes")

        page.goto(BASE + "/studio/mutation-docking", wait_until="networkidle")
        page.wait_for_timeout(1600)
        page.locator('[data-testid="methods-button"]').click()
        page.wait_for_timeout(800)
        text = page.locator("body").inner_text()
        check("fuzzy_cmd" in text, "methods engine lists fuzzy_cmd kernel")
        page.screenshot(path=str(SHOTS / "cockpit-palette-methods.png"))
    finally:
        check(not errors, "palette console/network errors", " | ".join(errors[:3]))
        ctx.close()


def main() -> int:
    with sync_playwright() as p:
        browser = p.chromium.launch()
        for width, height in VIEWPORTS:
            for theme, label in THEMES:
                run_combo(browser, width, height, theme, label)
        run_palette(browser)
        browser.close()
    print("-" * 70)
    if failures:
        print(f"{len(failures)} FAILURES")
        for row in failures:
            print(" - " + row)
        return 1
    print("ALL cockpit checks passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
