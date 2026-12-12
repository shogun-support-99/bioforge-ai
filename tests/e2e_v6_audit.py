"""BioForge AI v6 connected-pipeline Playwright audit.

Verifies the five Section-4 v6 checks against the live FastAPI server in both
Carbon Dark and Porcelain Light at 1440x900 and 1366x768:

  1. FDA Tanimoto match + Check FDA Safety handoff
  2. Pinned Lab Bench, best-value compare matrix and comparison CSV
  3. Batch SMILES screener with 10-kinase preset, sorting and PAINS filter
  4. RFD4 ProtParam developability cards + Disease Triage What-If deltas
  5. BioAgent auto-optimize/apply, 4-step guided tour, methods and shortcuts

Run:  /data/home/biotech-env/bin/python tests/e2e_v6_audit.py
"""

from __future__ import annotations

import argparse
import os
import re
import sys
import time
from pathlib import Path
from urllib.parse import quote

from playwright.sync_api import Browser, Page, sync_playwright

BASE = os.environ.get("BIOFORGE_URL", "http://localhost:8000")
ART = Path(__file__).with_name("audit_artifacts")
ART.mkdir(parents=True, exist_ok=True)

VIEWPORTS = [(1440, 900), (1366, 768)]
THEMES = ["carbon", "porcelain"]

HIT_TO_LEAD = "/studio/hit-to-lead"
DISEASE = "/studio/disease-triage"
MUTATION = "/studio/mutation-docking"
SAFETY = "/studio/drug-safety"

ASPIRIN = "CC(=O)Oc1ccccc1C(=O)O"
FLOAT = re.compile(r"\d+\.\d+")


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

    def errors(self) -> list[str]:
        return self.console + self.pageerrors

    def clean(self) -> tuple[bool, str]:
        if self.console or self.pageerrors or self.failed:
            detail = (self.console + self.pageerrors + self.failed)[0]
            return False, detail[:140]
        return True, "clean"


def make_page(browser: Browser, width: int, height: int, theme: str):
    context = browser.new_context(viewport={"width": width, "height": height}, device_scale_factor=1)
    context.add_init_script("try { localStorage.setItem('bf-theme', '%s'); } catch (e) {}" % theme)
    page = context.new_page()
    page.set_default_timeout(30000)
    return context, page, Diag(page)


def wait_text(page: Page, testid: str, pattern: str, timeout: float = 40.0) -> str:
    deadline = time.time() + timeout
    last = ""
    while time.time() < deadline:
        locator = page.get_by_test_id(testid).first
        if locator.count():
            last = locator.inner_text()
            if re.search(pattern, last):
                return last
        page.wait_for_timeout(300)
    raise AssertionError(f"{testid} never matched {pattern!r}; last={last!r}")


def wait_rows(page: Page, count: int, timeout: float = 120.0) -> int:
    deadline = time.time() + timeout
    rows = 0
    while time.time() < deadline:
        rows = page.get_by_test_id("batch-row").count()
        if rows >= count:
            return rows
        page.wait_for_timeout(400)
    return rows


def wait_enabled(page: Page, locator, timeout: float = 40.0) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        if locator.count() and locator.first.is_enabled():
            return
        page.wait_for_timeout(250)
    raise AssertionError("control never became enabled")


def no_overflow(page: Page) -> None:
    overflow = page.evaluate(
        "() => document.documentElement.scrollWidth - document.documentElement.clientWidth"
    )
    assert overflow <= 1, f"horizontal overflow {overflow}px"


def theme_applied(page: Page, theme: str) -> None:
    applied = page.evaluate(
        "() => document.querySelector('[data-theme]')?.getAttribute('data-theme')"
    )
    assert applied == theme, f"theme {applied!r} != {theme!r}"


def finish(page: Page, diag: Diag) -> str:
    no_overflow(page)
    ok, detail = diag.clean()
    assert ok, "console/api: " + detail
    return diag.clean()[1]


def check_fda(browser: Browser, width: int, height: int, theme: str) -> tuple[bool, str]:
    context, page, diag = make_page(browser, width, height, theme)
    try:
        page.goto(BASE + HIT_TO_LEAD, wait_until="domcontentloaded")
        wait_text(page, "closest-fda", r"Gefitinib", timeout=40)
        pill = wait_text(page, "closest-fda", r"1\.00", timeout=40)
        theme_applied(page, theme)

        page.get_by_test_id("check-fda-safety").click()
        page.wait_for_url(re.compile(r".*/studio/drug-safety\?drug=Gefitinib"), timeout=20000)
        page.get_by_text("FAERS disproportionality", exact=False).first.wait_for(
            state="visible", timeout=45000
        )
        body = page.locator("body").inner_text()
        assert "Gefitinib" in body, "Gefitinib did not load on Drug Safety"
        assert "FAERS" in body and "CYP" in body, "FAERS/CYP450 profile missing"
        note = finish(page, diag)
        return True, "Tanimoto 1.00 Gefitinib -> Drug Safety (" + note + ")"
    except Exception as exc:  # noqa: BLE001
        return False, type(exc).__name__ + ": " + str(exc)
    finally:
        context.close()


def check_bench(browser: Browser, width: int, height: int, theme: str) -> tuple[bool, str]:
    context, page, diag = make_page(browser, width, height, theme)
    try:
        page.goto(BASE + HIT_TO_LEAD, wait_until="domcontentloaded")
        wait_text(page, "closest-fda", r"Gefitinib", timeout=40)
        page.get_by_test_id("pin-bench").click()
        page.get_by_test_id("pin-notice").wait_for(state="visible", timeout=10000)
        wait_text(page, "bench-pill", r"Lab Bench\s*1\b", timeout=15)

        page.goto(
            BASE + HIT_TO_LEAD + "?smiles=" + quote(ASPIRIN) + "&name=Aspirin",
            wait_until="domcontentloaded",
        )
        wait_text(page, "closest-fda", r"Aspirin", timeout=40)
        page.get_by_test_id("pin-bench").click()
        page.get_by_test_id("pin-notice").wait_for(state="visible", timeout=10000)
        wait_text(page, "bench-pill", r"Lab Bench\s*2\b", timeout=15)

        page.get_by_test_id("bench-pill").click()
        page.get_by_test_id("compare-drawer").wait_for(state="visible", timeout=10000)
        assert page.get_by_test_id("compare-load").count() == 2, "compare table did not show 2 candidates"
        best = page.locator('[data-testid="compare-drawer"] td[class*="emerald"]').count()
        assert best >= 2, "best-value highlighting missing"

        with page.expect_download(timeout=20000) as download:
            page.get_by_test_id("compare-export").click()
        target = ART / ("v6_compare_%s_%dx%d.csv" % (theme, width, height))
        download.value.save_as(str(target))
        size = target.stat().st_size
        assert size > 200, f"comparison CSV only {size} bytes"

        page.get_by_test_id("compare-load").first.click()
        page.wait_for_url(re.compile(r".*hit-to-lead\?smiles="), timeout=15000)
        assert page.get_by_test_id("compare-drawer").count() == 0, "drawer stayed open after Load"
        note = finish(page, diag)
        return True, "2 pinned, %d best cells, CSV %d B (%s)" % (best, size, note)
    except Exception as exc:  # noqa: BLE001
        return False, type(exc).__name__ + ": " + str(exc)
    finally:
        context.close()


def check_batch(browser: Browser, width: int, height: int, theme: str) -> tuple[bool, str]:
    context, page, diag = make_page(browser, width, height, theme)
    try:
        page.goto(BASE + HIT_TO_LEAD, wait_until="domcontentloaded")
        wait_text(page, "closest-fda", r"Gefitinib", timeout=40)
        page.get_by_test_id("mode-batch").click()
        page.get_by_test_id("batch-screener").wait_for(state="visible", timeout=15000)

        page.get_by_test_id("batch-load-kinase").click()
        lines = [row for row in page.get_by_test_id("batch-input").input_value().splitlines() if row.strip()]
        assert len(lines) == 10, "10-kinase preset loaded %d rows" % len(lines)

        page.get_by_test_id("batch-run").click()
        rows = wait_rows(page, 10, timeout=150)
        assert rows == 10, "batch screen rendered %d/10 rows" % rows
        wait_text(page, "batch-screener", r"10 scored", timeout=20000)
        assert "0 rejected" in page.get_by_test_id("batch-screener").inner_text()

        page.get_by_test_id("batch-pains-filter").click()
        assert page.get_by_test_id("batch-pains-filter").get_attribute("aria-pressed") == "true"
        visible = page.get_by_test_id("batch-row")
        assert visible.count() >= 1, "PAINS filter removed every row"
        for index in range(visible.count()):
            pains = visible.nth(index).locator("td").nth(6).inner_text().strip()
            assert pains == "0", "PAINS filter left a row with PAINS=" + pains

        qed = page.get_by_role("button", name="QED", exact=True).first
        qed.click()
        page.wait_for_timeout(400)
        first_desc = float(page.get_by_test_id("batch-row").first.locator("td").nth(2).inner_text())
        qed.click()
        page.wait_for_timeout(400)
        ascending = [
            float(page.get_by_test_id("batch-row").nth(i).locator("td").nth(2).inner_text())
            for i in range(page.get_by_test_id("batch-row").count())
        ]
        assert ascending == sorted(ascending), "QED ascending sort not applied"
        assert first_desc >= ascending[0], "QED sort did not reverse"

        with page.expect_download(timeout=20000) as download:
            page.get_by_test_id("batch-export").click()
        target = ART / ("v6_batch_%s_%dx%d.csv" % (theme, width, height))
        download.value.save_as(str(target))
        assert target.stat().st_size > 200, "batch CSV too small"
        note = finish(page, diag)
        return True, "10/10 scored, PAINS=0 (%d shown), sort+CSV (%s)" % (
            visible.count(),
            note,
        )
    except Exception as exc:  # noqa: BLE001
        return False, type(exc).__name__ + ": " + str(exc)
    finally:
        context.close()


def check_protparam_whatif(
    browser: Browser, width: int, height: int, theme: str
) -> tuple[bool, str]:
    context, page, diag = make_page(browser, width, height, theme)
    try:
        page.goto(BASE + MUTATION + "?mode=rfd4", wait_until="domcontentloaded")
        generate = page.get_by_role("button", name="Generate Design", exact=True)
        generate.wait_for(state="visible", timeout=45000)
        wait_enabled(page, generate, timeout=60000)
        generate.click()
        try:
            page.get_by_test_id("protparam-mw").wait_for(state="visible", timeout=180000)
        except Exception:
            generate.click()
            page.get_by_test_id("protparam-mw").wait_for(state="visible", timeout=180000)

        mw = page.get_by_test_id("protparam-mw").inner_text()
        pi = page.get_by_test_id("protparam-pi").inner_text()
        instability = page.get_by_test_id("protparam-instability").inner_text()
        for label, value in (("MW", mw), ("pI", pi), ("instability", instability)):
            assert FLOAT.search(value), f"{label} card has no numeric value: {value!r}"

        page.goto(BASE + DISEASE + "?preset=high", wait_until="domcontentloaded")
        lock = page.get_by_test_id("lock-baseline")
        lock.wait_for(state="visible", timeout=30000)
        wait_enabled(page, lock, timeout=45000)
        lock.click()
        page.get_by_test_id("whatif-panel").wait_for(state="visible", timeout=20000)

        page.get_by_test_id("intervention-ldl").click()
        page.get_by_test_id("intervention-bmi").click()
        cvd = wait_text(page, "whatif-cardiovascular-delta", r"Δ", timeout=45000)
        dia = wait_text(page, "whatif-diabetes-delta", r"Δ", timeout=45000)
        delta_pattern = re.compile(r"\d+\.\d% → \d+\.\d% \(Δ [+-]\d+\.\d%\)")
        assert delta_pattern.search(cvd), "CVD delta text malformed: " + cvd
        assert delta_pattern.search(dia), "diabetes delta text malformed: " + dia
        assert cvd.strip() != "--" and dia.strip() != "--", "What-If deltas missing"
        note = finish(page, diag)
        return True, "MW/pI/instability %s | CVD %s | T2D %s (%s)" % (
            FLOAT.search(mw).group(0),
            cvd.split("(")[-1].rstrip(")"),
            dia.split("(")[-1].rstrip(")"),
            note,
        )
    except Exception as exc:  # noqa: BLE001
        return False, type(exc).__name__ + ": " + str(exc)
    finally:
        context.close()


def check_optimize_tour(browser: Browser, width: int, height: int, theme: str) -> tuple[bool, str]:
    context, page, diag = make_page(browser, width, height, theme)
    try:
        page.goto(BASE + HIT_TO_LEAD, wait_until="domcontentloaded")
        wait_text(page, "closest-fda", r"Gefitinib", timeout=40)

        page.keyboard.press("Control+J")
        page.get_by_test_id("auto-optimize").wait_for(state="visible", timeout=15000)
        page.get_by_test_id("auto-optimize").click()
        page.get_by_test_id("optimize-cards").wait_for(state="visible", timeout=180000)
        cards = page.get_by_test_id("optimize-card")
        assert cards.count() == 3, "expected 3 verified edits, saw %d" % cards.count()
        card_text = cards.first.inner_text()
        assert "Apply to Workbench" in card_text, "apply button missing"
        assert "pp" in card_text and "ΔQED" in card_text, "delta badges missing"

        page.get_by_test_id("apply-optimize").first.click()
        page.wait_for_url(re.compile(r".*hit-to-lead\?smiles=.*name=OPT-01"), timeout=20000)

        page.get_by_test_id("quick-tour").first.click()
        page.get_by_test_id("guided-tour").wait_for(state="visible", timeout=10000)
        tour = page.get_by_test_id("guided-tour")
        assert re.search(r"step 1 / 4", tour.inner_text(), re.I), "tour did not start at step 1"
        expected = [
            "/studio/mutation-docking",
            "/studio/disease-triage",
            "/studio/drug-safety",
        ]
        for step, route in zip(range(2, 5), expected):
            page.get_by_test_id("tour-next").click()
            page.wait_for_timeout(900)
            assert route in page.url, f"tour step {step} did not reach {route}: {page.url}"
            assert re.search(r"step %d / 4" % step, tour.inner_text(), re.I), "tour counter broken at step %d" % step
        page.get_by_test_id("tour-next").click()
        page.wait_for_timeout(400)
        assert page.get_by_test_id("guided-tour").count() == 0, "tour did not finish"

        page.get_by_test_id("methods-button").click()
        page.get_by_test_id("methods-modal").wait_for(state="visible", timeout=10000)
        methods = page.get_by_test_id("methods-modal").inner_text()
        assert all(
            token in methods
            for token in ["Tox21", "ChEMBL", "OpenFDA", "CPIC", "ROC-AUC", "RFD4", "120 approved"]
        ), "methods modal is missing datasets or benchmarks"
        page.keyboard.press("Escape")
        page.wait_for_timeout(300)

        page.keyboard.press("Shift+?")
        page.get_by_test_id("methods-modal").wait_for(state="visible", timeout=10000)
        shortcuts = page.get_by_test_id("methods-modal").inner_text()
        assert "Command palette" in shortcuts and "Open the dossier export" in shortcuts, (
            "? did not open the shortcuts tab"
        )
        page.keyboard.press("Escape")
        page.wait_for_timeout(300)

        page.keyboard.press("Control+e")
        page.wait_for_timeout(700)
        assert page.get_by_text("Research dossier", exact=False).count() > 0, (
            "Control+E did not open the dossier export"
        )
        note = finish(page, diag)
        return True, "3 edits applied, tour 4/4 routes, methods+shortcuts (%s)" % note
    except Exception as exc:  # noqa: BLE001
        return False, type(exc).__name__ + ": " + str(exc)
    finally:
        context.close()


CHECKS = [
    ("1 FDA Tanimoto + handoff", check_fda),
    ("2 pinned Bench + compare CSV", check_bench),
    ("3 batch SMILES screener", check_batch),
    ("4 ProtParam + What-If", check_protparam_whatif),
    ("5 auto-optimize + tour", check_optimize_tour),
]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--only", default="", help="comma separated check numbers, e.g. 1,3")
    parser.add_argument("--combos", default="", help="limit combos, e.g. carbon@1440")
    args = parser.parse_args()
    wanted = {part.strip() for part in args.only.split(",") if part.strip()}
    combo_filter = {part.strip() for part in args.combos.split(",") if part.strip()}

    combos = []
    for width, height in VIEWPORTS:
        for theme in THEMES:
            tag = "%s@%d" % (theme, width)
            if combo_filter and tag not in combo_filter:
                continue
            combos.append((width, height, theme))

    results = []
    started = time.time()
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(
            headless=True,
            args=[
                "--enable-webgl",
                "--ignore-gpu-blocklist",
                "--use-gl=swiftshader",
                "--enable-unsafe-swiftshader",
            ],
        )
        try:
            for label, fn in CHECKS:
                if wanted and label.split()[0] not in wanted:
                    continue
                begin = time.time()
                outcomes = []
                details = []
                for width, height, theme in combos:
                    ok, detail = fn(browser, width, height, theme)
                    outcomes.append(ok)
                    details.append(("PASS " if ok else "FAIL ") + "%s %dx%d: %s" % (theme, width, height, detail))
                    print(details[-1])
                    sys.stdout.flush()
                passed = sum(1 for value in outcomes if value)
                ok = passed == len(outcomes)
                first_fail = next((row for row in details if row.startswith("FAIL")), "")
                summary = "%d/%d combos" % (passed, len(outcomes))
                if not ok:
                    summary += " | " + first_fail[:150]
                results.append((label, ok, summary, time.time() - begin))
        finally:
            browser.close()

    print()
    print("=" * 78)
    print("BioForge AI v6 audit · " + BASE)
    print("=" * 78)
    for label, ok, detail, elapsed in results:
        print("%-4s %-32s %6.1fs  %s" % ("PASS" if ok else "FAIL", label, elapsed, detail))
    passed = sum(1 for row in results if row[1])
    print("-" * 78)
    print("%d/%d checks passed in %.1fs" % (passed, len(results), time.time() - started))
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
