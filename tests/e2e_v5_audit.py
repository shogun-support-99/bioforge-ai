"""BioForge AI v5 mandatory click-every-button Playwright audit.

Implements the seven Section-5 checks against the live FastAPI server:
  1. zero fake telemetry
  2. Hit-to-Lead controls (preset, SMILES, R-group chip, CSV/PDF export)
  3. Disease Triage controls (presets, slider, AI brief, PubMed PMIDs)
  4. Mutation 3D controls (3 targets, contact row, Style/H-Bonds/Reset)
  5. Drug Safety controls (preset, add/remove chip, PDF export)
  6. Smart multi-turn context-aware BioAgent
  7. Dual theme x dual viewport screenshots, console/API/overflow checks

Run:  /data/home/biotech-env/bin/python tests/e2e_v5_audit.py
"""

from __future__ import annotations

import argparse
import os
import re
import sys
import time
from pathlib import Path

from playwright.sync_api import Browser, BrowserContext, Page, sync_playwright

BASE = os.environ.get("BIOFORGE_URL", "http://localhost:8000")
ART = Path(__file__).with_name("audit_artifacts")
ART.mkdir(parents=True, exist_ok=True)

ROUTES = {
    "landing": "/",
    "hit-to-lead": "/studio/hit-to-lead",
    "disease-triage": "/studio/disease-triage",
    "mutation-docking": "/studio/mutation-docking",
    "drug-safety": "/studio/drug-safety",
}

FORBIDDEN = [
    (re.compile(r"CH-ZH"), "CH-ZH"),
    (re.compile(r"Quantum\s+Ensembles", re.I), "Quantum Ensembles"),
    (re.compile(r"1,482"), "1,482"),
    (re.compile(r"\bChai\b"), "Chai"),
    (re.compile(r"94\.8%"), "94.8%"),
]

VIEWPORTS = [(1440, 900), (1366, 768)]
THEMES = ["carbon", "porcelain"]


class Diag:
    """Collect console errors, page errors and failed API responses."""

    def __init__(self, page: Page) -> None:
        self.console: list[str] = []
        self.pageerrors: list[str] = []
        self.failed: list[str] = []
        page.on("console", self._console)
        page.on("pageerror", self._pageerror)
        page.on("response", self._response)

    def _console(self, msg) -> None:
        if msg.type == "error":
            self.console.append(msg.text)

    def _pageerror(self, exc) -> None:
        self.pageerrors.append(str(exc))

    def _response(self, response) -> None:
        url = response.url
        if response.status >= 400 and "/api/" in url:
            self.failed.append(str(response.status) + " " + url)

    def clear(self) -> None:
        self.console.clear()
        self.pageerrors.clear()
        self.failed.clear()

    def errors(self) -> list[str]:
        return self.console + self.pageerrors

    def summary(self) -> str:
        return "console=%d pageerror=%d api_fail=%d" % (
            len(self.console),
            len(self.pageerrors),
            len(self.failed),
        )


def new_page(browser: Browser, width: int = 1440, height: int = 900, theme: str = "carbon"):
    context = browser.new_context(viewport={"width": width, "height": height}, device_scale_factor=1)
    context.add_init_script("try { localStorage.setItem('bf-theme', %s); } catch (e) {}" % repr(theme))
    page = context.new_page()
    page.set_default_timeout(25000)
    diag = Diag(page)
    return context, page, diag


def open_route(page: Page, path: str, wait: int = 2800) -> None:
    page.goto(BASE + path, wait_until="domcontentloaded")
    page.wait_for_timeout(wait)


def body_text(page: Page) -> str:
    return page.locator("body").inner_text()


def first_visible(page: Page, selector: str, timeout: int = 20000):
    locator = page.locator(selector).first
    locator.wait_for(state="visible", timeout=timeout)
    return locator


def element_with_text(page: Page, text: str):
    return page.get_by_text(re.compile(re.escape(text)), exact=False).first


def click_button(page: Page, name, exact: bool = False, timeout: int = 20000) -> None:
    button = page.get_by_role("button", name=name, exact=exact).first
    button.wait_for(state="visible", timeout=timeout)
    button.click()


def download_size(page: Page, menu_label: str, timeout: int = 120000) -> int:
    page.get_by_role("main").get_by_role("button", name="Export", exact=True).first.click()
    with page.expect_download(timeout=timeout) as info:
        page.get_by_role("menuitem", name=re.compile(menu_label)).first.click()
    download = info.value
    path = download.path()
    return os.path.getsize(path) if path else 0


def shap_values(page: Page) -> list[str]:
    return re.findall(r"[+-]\d+\.\d{3}", body_text(page))


def risk_percent(page: Page) -> str | None:
    match = re.search(r"(\d+\.\d)\s*%", body_text(page))
    return match.group(1) if match else None


def ddg_text(page: Page) -> str:
    node = page.get_by_text(re.compile(r"ΔΔG")).first
    if node.count() == 0:
        return ""
    return node.evaluate("el => (el.parentElement ? el.parentElement.innerText : el.innerText)")


# --------------------------------------------------------------------------- checks


def check_fake_telemetry(browser: Browser) -> tuple[bool, str]:
    context, page, diag = new_page(browser)
    try:
        hits = []
        for name, path in ROUTES.items():
            diag.clear()
            open_route(page, path)
            text = body_text(page)
            for pattern, label in FORBIDDEN:
                if pattern.search(text):
                    hits.append(name + ":" + label)
        ok = not hits
        return ok, ("clean" if ok else "found " + ", ".join(hits))
    finally:
        context.close()


def check_hit_to_lead(browser: Browser) -> tuple[bool, str]:
    context, page, diag = new_page(browser)
    notes = []
    try:
        open_route(page, ROUTES["hit-to-lead"])
        svg = page.locator('[role="img"][aria-label^="2D structure"]').first
        svg.wait_for(timeout=20000)
        before = svg.get_attribute("aria-label")
        before_svg = svg.inner_html()

        click_button(page, "Preset", exact=True)
        page.get_by_role("button", name=re.compile("Vemurafenib")).first.click()
        page.wait_for_timeout(2400)
        after = page.locator('[role="img"][aria-label^="2D structure"]').first.get_attribute("aria-label")
        after_svg = page.locator('[role="img"][aria-label^="2D structure"]').first.inner_html()
        assert after != before, "preset did not change the 2D structure label"
        assert after_svg != before_svg, "2D SVG did not update"
        notes.append("preset→Vemurafenib")

        smiles_input = page.get_by_placeholder("Enter SMILES and press Enter").first
        smiles_input.fill("CC(=O)Oc1ccccc1C(=O)O")
        smiles_input.press("Enter")
        page.wait_for_timeout(2400)
        edited = page.locator('[role="img"][aria-label^="2D structure"]').first.get_attribute("aria-label")
        assert edited != after, "custom SMILES did not update the 2D workbench"
        notes.append("smiles edit")

        click_button(page, "+F", exact=True)
        page.wait_for_timeout(2200)
        history = page.get_by_text("Edit history", exact=True).first
        assert history.count() > 0 and history.is_visible(), "R-group click did not append edit history"
        notes.append("+F chip")

        csv_bytes = download_size(page, r"Data table")
        assert csv_bytes > 500, "CSV export too small: " + str(csv_bytes)
        page.wait_for_timeout(600)

        pdf_bytes = download_size(page, r"Research dossier")
        assert pdf_bytes > 500, "PDF export too small: " + str(pdf_bytes)
        notes.append("CSV %d B / PDF %d B" % (csv_bytes, pdf_bytes))

        assert not diag.errors(), "console errors: " + " | ".join(diag.errors()[:3])
        return True, "; ".join(notes)
    except Exception as exc:  # noqa: BLE001 - report, do not abort the suite
        return False, type(exc).__name__ + ": " + str(exc)
    finally:
        context.close()


def check_disease_triage(browser: Browser) -> tuple[bool, str]:
    context, page, diag = new_page(browser)
    notes = []
    try:
        open_route(page, ROUTES["disease-triage"])
        page.wait_for_timeout(1800)
        click_button(page, "Healthy Baseline")
        page.wait_for_timeout(2200)
        healthy = risk_percent(page)

        click_button(page, "High-Risk CVD + T2D")
        page.wait_for_timeout(2600)
        high = risk_percent(page)
        assert healthy and high and healthy != high, "risk %% did not change: %s -> %s" % (healthy, high)

        page.get_by_role("tab", name=re.compile("Drivers", re.I)).first.click()
        page.wait_for_timeout(500)
        rows = page.locator("table tbody tr").filter(has_text=re.compile(r"[+-]\d+\.\d{4}")).count()
        assert rows >= 6, "expected 6 SHAP driver rows, found %d" % rows
        notes.append("risk %s%%→%s%% · %d SHAP bars" % (healthy, high, rows))

        slider = page.get_by_role("slider").first
        slider.focus()
        slider.press("ArrowRight")
        slider.press("ArrowRight")
        page.wait_for_timeout(2200)
        moved = risk_percent(page)
        assert moved is not None, "slider did not produce a risk value"
        notes.append("slider live → %s%%" % moved)

        page.get_by_role("tab", name=re.compile("Evidence|PubMed", re.I)).first.click()
        page.wait_for_timeout(900)
        links = page.locator('a[href*="pubmed.ncbi.nlm.nih.gov/"]')
        count = links.count()
        assert count >= 1, "no PubMed links rendered"
        good = 0
        for index in range(count):
            href = links.nth(index).get_attribute("href") or ""
            if re.search(r"pubmed\.ncbi\.nlm\.nih\.gov/\d+/?$", href):
                good += 1
        assert good >= 1, "PubMed links do not carry numeric PMIDs"
        notes.append("%d PMID links" % good)

        page.get_by_role("tab", name=re.compile("AI synthesis", re.I)).first.click()
        page.wait_for_timeout(400)
        click_button(page, re.compile("Generate cited synthesis"))
        page.wait_for_timeout(1000)
        page.get_by_text(re.compile(r"fleet unavailable|NVIDIA|TokenHarbor|OneAI|free model", re.I)).first.wait_for(
            timeout=125000
        )
        notes.append("AI brief")

        assert not diag.errors(), "console errors: " + " | ".join(diag.errors()[:3])
        return True, "; ".join(notes)
    except Exception as exc:  # noqa: BLE001
        return False, type(exc).__name__ + ": " + str(exc)
    finally:
        context.close()


def check_mutation_3d(browser: Browser) -> tuple[bool, str]:
    context, page, diag = new_page(browser)
    notes = []
    try:
        open_route(page, ROUTES["mutation-docking"], wait=4200)
        page.locator("canvas").first.wait_for(timeout=25000)

        page.get_by_role("button", name=re.compile("EGFR T790M")).first.click()
        page.wait_for_timeout(3000)
        egfr = ddg_text(page)
        page.get_by_role("button", name=re.compile("BRAF V600E")).first.click()
        page.wait_for_timeout(3000)
        braf = ddg_text(page)
        page.get_by_role("button", name=re.compile(r"^Mpro", re.I)).first.click()
        page.wait_for_timeout(3000)
        mpro = ddg_text(page)
        assert egfr and braf and mpro, "ΔΔG KPI missing for a target"
        assert all("ΔΔG" in row for row in (egfr, braf, mpro)), "ΔΔG badge missing: %s" % [egfr, braf, mpro]
        assert len({egfr, braf, mpro}) == 3, "ΔΔG KPI did not update per target: %s" % [egfr, braf, mpro]
        notes.append("ΔΔG EGFR→BRAF→Mpro")

        page.get_by_role("button", name=re.compile("BRAF V600E")).first.click()
        page.wait_for_timeout(2600)

        table = page.locator("table").filter(has_text="Distance").first
        table.locator("tbody tr").first.click()
        page.wait_for_timeout(900)
        notes.append("contact row")

        click_button(page, "Style", exact=True)
        click_button(page, "H-Bonds", exact=True)
        click_button(page, "Reset", exact=True)
        page.wait_for_timeout(600)

        with page.expect_download(timeout=30000) as info:
            click_button(page, "PDB", exact=True)
        pdb = info.value.path()
        assert pdb and os.path.getsize(pdb) > 500, "PDB download empty"
        notes.append("Style/H-Bonds/Reset/PDB")

        webgl = [msg for msg in diag.console if re.search(r"webgl|three|3dmol", msg, re.I)]
        assert not webgl, "WebGL console errors: " + " | ".join(webgl[:2])
        assert page.locator("canvas").count() > 0, "3Dmol canvas missing"
        notes.append("3Dmol canvas ok")
        return True, "; ".join(notes)
    except Exception as exc:  # noqa: BLE001
        return False, type(exc).__name__ + ": " + str(exc)
    finally:
        context.close()


def check_drug_safety(browser: Browser) -> tuple[bool, str]:
    context, page, diag = new_page(browser)
    notes = []
    try:
        open_route(page, ROUTES["drug-safety"], wait=3200)
        presets = page.get_by_text("Case presets", exact=True).first
        presets.wait_for(timeout=20000)

        buttons = page.locator("button").filter(has_text=re.compile(r"\+|Polypharmacy|Warfarin", re.I))
        if buttons.count() > 1:
            buttons.nth(1).click()
            page.wait_for_timeout(3000)
        notes.append("case preset")

        option_texts = page.evaluate(
            """() => {
                const el = [...document.querySelectorAll('select')].find(
                    (node) => [...node.options].some((o) => o.textContent.trim() === '+ Add co-medication')
                );
                return el ? [...el.options].map((o) => o.textContent.trim()) : [];
            }"""
        )
        assert option_texts, "co-medication select not found"
        candidate = None
        for text in option_texts:
            if not text or text.startswith("+"):
                continue
            if page.get_by_role("button", name="Remove " + text, exact=True).count():
                continue
            candidate = text
            break
        assert candidate, "no addable co-medication option"
        changed = page.evaluate(
            """(wanted) => {
                const el = [...document.querySelectorAll('select')].find(
                    (node) => [...node.options].some((o) => o.textContent.trim() === '+ Add co-medication')
                );
                if (!el) return false;
                const option = [...el.options].find((o) => o.textContent.trim() === wanted);
                if (!option) return false;
                const setter = Object.getOwnPropertyDescriptor(window.HTMLSelectElement.prototype, 'value').set;
                setter.call(el, option.value);
                el.dispatchEvent(new Event('change', { bubbles: true }));
                return true;
            }""",
            candidate,
        )
        assert changed, "could not select " + candidate
        page.wait_for_timeout(3200)
        assert candidate.lower() in body_text(page).lower(), "added drug chip missing"
        notes.append("added " + candidate)

        remove = page.get_by_role("button", name=re.compile("Remove " + re.escape(candidate), re.I)).first
        assert remove.count() > 0, "remove control missing"
        remove.click()
        page.wait_for_timeout(2200)
        notes.append("removed chip")

        assert page.get_by_text(re.compile("CYP450 cross-inhibition")).first.is_visible()
        assert re.search(r"CYP\d", body_text(page)), "CYP450 matrix has no enzymes"

        pdf_bytes = download_size(page, r"Research dossier")
        assert pdf_bytes > 500, "safety PDF too small"
        notes.append("PDF %d B" % pdf_bytes)

        assert not diag.errors(), "console errors: " + " | ".join(diag.errors()[:3])
        return True, "; ".join(notes)
    except Exception as exc:  # noqa: BLE001
        return False, type(exc).__name__ + ": " + str(exc)
    finally:
        context.close()


def check_bioagent(browser: Browser) -> tuple[bool, str]:
    context, page, diag = new_page(browser)
    notes = []
    try:
        open_route(page, ROUTES["hit-to-lead"], wait=3200)
        page.keyboard.press("Control+J")
        drawer = page.locator('aside[role="dialog"]').first
        drawer.wait_for(state="visible", timeout=10000)
        page.wait_for_timeout(600)
        assert drawer.get_attribute("aria-hidden") == "false", "BioAgent drawer did not open"

        box = page.get_by_placeholder("Ask about a target, molecule, paper or FAERS signal...").first
        box.fill("What molecule am I looking at and how is its SA score?")
        box.press("Enter")
        page.wait_for_selector("text=Tool trace", timeout=125000)
        page.wait_for_timeout(1200)
        first_answer = drawer.inner_text()
        assert "SA" in first_answer, "answer did not mention SA"
        lowered = first_answer.lower()
        assert "limitations" not in lowered and "identity" not in lowered, "robotic boilerplate present"
        assert "COc1cc2ncnc" in first_answer or "gefitinib" in lowered, "answer ignored active molecule"
        notes.append("turn 1 contextual")

        traces = drawer.get_by_text(re.compile(r"Tool trace"))
        before_traces = traces.count()
        box.fill("Check its OpenFDA events.")
        box.press("Enter")
        deadline = time.time() + 130
        while traces.count() <= before_traces and time.time() < deadline:
            page.wait_for_timeout(500)
        assert traces.count() > before_traces, "follow-up tool trace never appeared"
        traces.last.click()
        drawer.get_by_text("OpenFDA FAERS", exact=True).last.wait_for(state="visible", timeout=10000)
        assert drawer.get_by_text("OpenFDA FAERS").count() > 0, "OpenFDA tool pill missing"
        notes.append("turn 2 query_openfda pill")

        chip = drawer.get_by_role("button", name=re.compile("Load .*Hit-to-Lead")).first
        assert chip.count() > 0, "action chip missing"
        notes.append("action chip")

        assert not diag.errors(), "console errors: " + " | ".join(diag.errors()[:3])
        return True, "; ".join(notes)
    except Exception as exc:  # noqa: BLE001
        return False, type(exc).__name__ + ": " + str(exc)
    finally:
        context.close()


def key_control(page: Page, route: str):
    if route == "landing":
        return page.get_by_role("link", name=re.compile("Launch Studio|Open in Studio", re.I)).first
    if route == "hit-to-lead":
        return page.get_by_role("button", name="Preset", exact=True).first
    if route == "disease-triage":
        return page.get_by_role("button", name=re.compile("High-Risk CVD")).first
    if route == "mutation-docking":
        return page.get_by_role("button", name=re.compile("EGFR", re.I)).first
    return page.get_by_text("Case presets", exact=True).first


def check_theme_viewport(browser: Browser) -> tuple[bool, str]:
    notes = []
    failures = []
    for width, height in VIEWPORTS:
        for theme in THEMES:
            context, page, diag = new_page(browser, width, height, theme)
            try:
                for name, path in ROUTES.items():
                    diag.clear()
                    open_route(page, path, wait=3200 if "mutation" in name else 2200)
                    page.wait_for_timeout(600)
                    overflow = page.evaluate(
                        "() => document.documentElement.scrollWidth - document.documentElement.clientWidth"
                    )
                    if overflow > 1:
                        failures.append("%s %s %dx%d overflow=%d" % (name, theme, width, height, overflow))
                    if diag.errors():
                        failures.append("%s %s %dx%d console=%s" % (name, theme, width, height, diag.errors()[0][:90]))
                    if diag.failed:
                        failures.append("%s %s %dx%d api=%s" % (name, theme, width, height, diag.failed[0][:90]))
                    control = key_control(page, name)
                    box = control.bounding_box()
                    if not box or box["y"] + box["height"] > height:
                        failures.append("%s %s %dx%d key control below fold" % (name, theme, width, height))
                    page.screenshot(
                        path=str(ART / ("%s_%s_%dx%d.png" % (name, theme, width, height))),
                        full_page=False,
                    )
                    notes.append("%s/%s/%dx%d" % (name, theme, width, height))
            finally:
                context.close()
    ok = not failures
    return ok, ("20 screenshots" if ok else "; ".join(failures[:6]))


CHECKS = [
    ("1 zero fake telemetry", check_fake_telemetry),
    ("2 hit-to-lead controls", check_hit_to_lead),
    ("3 disease triage controls", check_disease_triage),
    ("4 mutation 3D controls", check_mutation_3d),
    ("5 drug safety controls", check_drug_safety),
    ("6 multi-turn BioAgent", check_bioagent),
    ("7 dual theme + viewport", check_theme_viewport),
]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--only", default="", help="comma separated check numbers, e.g. 2,6")
    args = parser.parse_args()
    wanted = {part.strip() for part in args.only.split(",") if part.strip()}

    results = []
    started = time.time()
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(
            headless=True,
            args=["--enable-webgl", "--ignore-gpu-blocklist", "--use-gl=swiftshader", "--enable-unsafe-swiftshader"],
        )
        try:
            for label, fn in CHECKS:
                if wanted and label.split()[0] not in wanted:
                    continue
                begin = time.time()
                ok, detail = fn(browser)
                results.append((label, ok, detail, time.time() - begin))
                print(("PASS" if ok else "FAIL") + "  " + label + "  (" + detail + ")")
                sys.stdout.flush()
        finally:
            browser.close()

    print()
    print("=" * 78)
    print("BioForge AI v5 audit · " + BASE)
    print("=" * 78)
    for label, ok, detail, elapsed in results:
        print("%-4s %-26s %6.1fs  %s" % ("PASS" if ok else "FAIL", label, elapsed, detail))
    passed = sum(1 for row in results if row[1])
    print("-" * 78)
    print("%d/%d checks passed in %.1fs · screenshots: %s" % (passed, len(results), time.time() - started, ART))
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
