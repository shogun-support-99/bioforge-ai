
"""Overlay/open-state audit: BioAgent, Methods, Shortcuts, Command palette, Compare, Tour, Dossier menu."""
from __future__ import annotations
import json, os
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE = os.environ.get("BIOFORGE_URL", "http://localhost:8000")
AXE = Path("/tmp/axe.min.js").read_text()
OUT = Path("/data/home/bioforge-ai/tests/audit_artifacts/v7_full/overlay-audit.json")

def axe_run(page):
    page.add_script_tag(content=AXE)
    return page.evaluate("""async () => {
      const r = await axe.run(document, {runOnly:{type:'tag',values:['wcag2a','wcag2aa','wcag21a','wcag21aa']}});
      return r.violations.map(v => ({id:v.id, impact:v.impact, nodes:v.nodes.slice(0,5).map(n=>({target:n.target, summary:n.failureSummary}))}));
    }""")

def overflow(page):
    return page.evaluate("""() => {
      const de = document.documentElement;
      const vw = window.innerWidth;
      const bad = [];
      for (const el of document.querySelectorAll('body *')) {
        const r = el.getBoundingClientRect();
        if (!r.width || !r.height) continue;
        if (r.right > vw + 2 && r.left < vw) bad.push(el.tagName + '.' + (el.className||'').toString().slice(0,40) + ' right=' + Math.round(r.right));
        if (bad.length > 8) break;
      }
      return {scrollW: de.scrollWidth, clientW: de.clientWidth, offenders: [...new Set(bad)].slice(0,8)};
    }""")

results = []
with sync_playwright() as pw:
    browser = pw.chromium.launch()
    for theme in ["carbon", "porcelain"]:
        for vw, vh in [(1440, 900), (390, 844)]:
            ctx = browser.new_context(viewport={"width": vw, "height": vh})
            ctx.add_init_script(f"try {{ localStorage.setItem('bf-theme', '{theme}'); }} catch(e) {{}}")
            page = ctx.new_page()
            page.set_default_timeout(30000)
            errs = []
            page.on("pageerror", lambda e: errs.append(str(e)))
            page.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)
            page.goto(BASE + "/studio/hit-to-lead", wait_until="networkidle")
            page.wait_for_timeout(1500)

            def snap(name, shot):
                page.screenshot(path=f"/data/home/bioforge-ai/docs/screenshots/v7-overlay-{name}-{theme}-{vw}.png")
                results.append({"overlay": name, "theme": theme, "viewport": [vw, vh], "axe": axe_run(page), "overflow": overflow(page), "errors": list(errs)})
                errs.clear()
                page.keyboard.press("Escape")
                page.wait_for_timeout(400)

            # BioAgent
            page.get_by_role("button", name="BioAgent copilot").click()
            page.get_by_role("dialog", name="BioAgent panel").wait_for(timeout=10000)
            page.wait_for_timeout(600)
            snap("bioagent", "bioagent")
            # Tour
            page.get_by_test_id("quick-tour").click()
            page.get_by_role("dialog", name="Guided tour").wait_for(timeout=10000)
            page.wait_for_timeout(400)
            snap("tour", "tour")
            # Methods
            page.get_by_test_id("methods-button").click()
            page.get_by_test_id("methods-modal").wait_for(timeout=10000)
            page.wait_for_timeout(400)
            snap("methods", "methods")
            # Shortcuts tab inside methods
            page.get_by_test_id("methods-button").click()
            page.get_by_test_id("methods-modal").wait_for(timeout=10000)
            page.get_by_role("button", name="Shortcuts", exact=True).click()
            page.wait_for_timeout(400)
            snap("shortcuts", "shortcuts")
            # Command palette
            page.keyboard.press("Control+k")
            page.wait_for_timeout(800)
            palette = page.locator("[cmdk-dialog]").count()
            results.append({"overlay": "command-palette-present", "theme": theme, "viewport": [vw, vh], "count": palette})
            page.screenshot(path=f"/data/home/bioforge-ai/docs/screenshots/v7-overlay-palette-{theme}-{vw}.png")
            page.keyboard.press("Escape")
            page.wait_for_timeout(400)
            # Compare drawer (empty bench)
            page.get_by_test_id("bench-pill").click()
            page.get_by_test_id("compare-drawer").wait_for(timeout=10000)
            page.wait_for_timeout(400)
            snap("compare-empty", "compare")
            # Dossier menu only visible on lg
            if vw >= 1024:
                page.locator("[data-dossier-export='true']").first.click()
                page.wait_for_timeout(500)
                snap("dossier-menu", "dossier")
            print(f"done {theme} {vw}x{vh}", flush=True)
            ctx.close()
    browser.close()

OUT.write_text(json.dumps(results, indent=2))
for r in results:
    if "axe" in r:
        print(r["overlay"], r["theme"], r["viewport"], "axe=", len(r["axe"]), "overflow=", r["overflow"]["scrollW"] - r["overflow"]["clientW"], "errors=", r["errors"][:1])
print("WROTE", OUT)
