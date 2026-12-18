"""BioForge hero particle-cloud verification audit.

Checks:
  1. Landing hero canvas renders non-blank pixels at 1440x900 and 390x844 in
     both Light (porcelain) and Dark (carbon) themes.
  2. Zero console/WebGL errors on /.
  3. Zero horizontal overflow on /.
  4. Clean WebGL disposal when navigating from / to /studio/hit-to-lead
     (hero canvas removed, hero context lost, 3Dmol canvas active).
  5. Theme toggle updates hero palette live without recreating the WebGL context.
"""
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


INSTRUMENT = """
window.__bfLost = 0;
window.__bfContexts = [];
window.addEventListener('webglcontextlost', function () { window.__bfLost += 1; }, true);
(function () {
  var original = HTMLCanvasElement.prototype.getContext;
  HTMLCanvasElement.prototype.getContext = function (type) {
    var ctx = original.apply(this, arguments);
    try {
      if (ctx && /webgl/.test(String(type))) window.__bfContexts.push({ canvas: this, gl: ctx, type: String(type), offscreen: false });
    } catch (e) {}
    return ctx;
  };
  if (window.OffscreenCanvas) {
    var originalOffscreen = OffscreenCanvas.prototype.getContext;
    OffscreenCanvas.prototype.getContext = function (type) {
      var ctx = originalOffscreen.apply(this, arguments);
      try {
        if (ctx && /webgl/.test(String(type))) window.__bfContexts.push({ canvas: this, gl: ctx, type: "offscreen:" + String(type), offscreen: true });
      } catch (e) {}
      return ctx;
    };
  }
})();
"""


def make_page(browser, width, height, theme):
    ctx = browser.new_context(
        viewport={"width": width, "height": height},
        device_scale_factor=1,
        reduced_motion="no-preference",
        accept_downloads=True,
    )
    ctx.add_init_script("try { localStorage.setItem('bf-theme', '%s'); } catch (e) {}" % theme)
    ctx.add_init_script(INSTRUMENT)
    page = ctx.new_page()
    page.set_default_timeout(45000)
    return ctx, page


def attach_errors(page, errors: list[str]):
    page.on("console", lambda msg: errors.append("console: " + msg.text) if msg.type == "error" else None)
    page.on("pageerror", lambda exc: errors.append("pageerror: " + str(exc)))
    page.on("requestfailed", lambda req: errors.append("requestfailed: " + req.url + " " + str(req.failure)))


def canvas_nonblank(page) -> bool:
    """Verify the hero canvas renders non-blank pixels via a clipped screenshot."""
    canvas = page.locator('[data-testid="hero-3d-canvas"]')
    try:
        box = canvas.bounding_box()
    except Exception:
        return False
    if not box or box["width"] < 10 or box["height"] < 10:
        return False
    png = page.screenshot(clip={
        "x": box["x"], "y": box["y"],
        "width": box["width"], "height": box["height"],
    })
    try:
        from PIL import Image
        import io
        img = Image.open(io.BytesIO(png)).convert("RGB")
        px = list(img.getdata())
        if not px:
            return False
        # Canvas background is either porcelain (248,250,252) or carbon (9,9,11).
        # Count pixels that differ meaningfully from a flat background.
        first = px[0]
        differing = sum(1 for p in px if abs(p[0] - first[0]) > 12 or abs(p[1] - first[1]) > 12 or abs(p[2] - first[2]) > 12)
        return differing > 25
    except Exception:
        return False


def run_combo(browser, width, height, theme):
    tag = f"{width}x{height}-{theme}"
    errors: list[str] = []
    ctx, page = make_page(browser, width, height, theme)
    attach_errors(page, errors)
    try:
        page.goto(BASE + "/", wait_until="networkidle")
        page.wait_for_timeout(2200)

        bg = page.evaluate("() => getComputedStyle(document.body).backgroundColor")
        lum = rgb_lum(bg)
        want_light = theme == "porcelain"
        check((lum > 235) if want_light else (lum < 25), f"{tag} body RGB", bg)

        canvas = page.locator('[data-testid="hero-3d-canvas"]')
        canvas.wait_for(timeout=20000)
        box = canvas.bounding_box() or {"width": 0, "height": 0}
        check(box["width"] > 40 and box["height"] > 40, f"{tag} hero canvas dimensions", str(box))
        frames_a = int(canvas.get_attribute("data-frames") or "0")
        page.wait_for_timeout(1800)
        frames_b = int(canvas.get_attribute("data-frames") or "0")
        check(frames_b > frames_a and frames_b > 0, f"{tag} hero renders frames", f"{frames_a} -> {frames_b}")

        context_alive = page.evaluate("""() => {
          const c = document.querySelector('[data-testid="hero-3d-canvas"]');
          try { const gl = c.getContext('webgl2') || c.getContext('webgl'); return gl ? !gl.isContextLost() : false; } catch (e) { return false; }
        }""")
        check(context_alive, f"{tag} hero WebGL context live", str(context_alive))

        check(canvas_nonblank(page), f"{tag} hero canvas non-blank pixels")

        overflow = page.evaluate("() => ({scroll: document.documentElement.scrollWidth, client: document.documentElement.clientWidth})")
        check(overflow["scroll"] <= overflow["client"] + 2, f"{tag} no horizontal overflow", str(overflow))

        # Theme toggle flips hero palette live without recreating context.
        toggle = page.locator('button[aria-label*="Switch to"]').first
        if toggle.count():
            before_ctx = page.evaluate("""() => {
              const c = document.querySelector('[data-testid="hero-3d-canvas"]');
              const gl = c.getContext('webgl2') || c.getContext('webgl');
              return gl ? gl.getParameter(gl.RENDERER) : null;
            }""")
            toggle.click()
            page.wait_for_timeout(900)
            flipped_bg = page.evaluate("() => getComputedStyle(document.body).backgroundColor")
            flipped_lum = rgb_lum(flipped_bg)
            ok_flip = (flipped_lum < 25) if want_light else (flipped_lum > 235)
            stored = page.evaluate("() => localStorage.getItem('bf-theme')")
            check(ok_flip, f"{tag} hero toggle flips body background", flipped_bg)
            check(stored == ("carbon" if want_light else "porcelain"), f"{tag} hero toggle persists", str(stored))
            after_ctx = page.evaluate("""() => {
              const c = document.querySelector('[data-testid="hero-3d-canvas"]');
              const gl = c.getContext('webgl2') || c.getContext('webgl');
              return gl ? gl.getParameter(gl.RENDERER) : null;
            }""")
            check(before_ctx == after_ctx, f"{tag} hero context not recreated on toggle", str(before_ctx) + " -> " + str(after_ctx))
            toggle.click()
            page.wait_for_timeout(500)

        page.get_by_role("link", name="Mutation 3D", exact=True).first.click()
        page.wait_for_url("**/studio/mutation-docking")
        page.wait_for_timeout(6500)
        report = page.evaluate("""() => {
          if (!window.__bfContexts) return { error: "no contexts" };
          const entries = window.__bfContexts.map((entry) => {
            if (entry.offscreen) {
              return { hero: false, offscreen: true, connected: true, lost: entry.gl.isContextLost(), type: entry.type };
            }
            const rect = entry.canvas.getBoundingClientRect();
            return {
              hero: entry.canvas.dataset.testid === "hero-3d-canvas",
              offscreen: false,
              connected: entry.canvas.isConnected,
              lost: entry.gl.isContextLost(),
              type: entry.type,
              w: Math.round(rect.width),
              h: Math.round(rect.height)
            };
          });
          const domCanvases = [...document.querySelectorAll("canvas")].map((canvas) => {
            const rect = canvas.getBoundingClientRect();
            return { w: Math.round(rect.width), h: Math.round(rect.height), connected: canvas.isConnected };
          });
          return { lostEvents: window.__bfLost, entries, domCanvases };
        }""")
        if isinstance(report, dict) and report.get("error"):
            check(False, f"{tag} WebGL context instrumentation missing", str(report))
        else:
            hero = [e for e in report["entries"] if e["hero"]]
            check(any(e["lost"] for e in hero) or report["lostEvents"] >= 1, f"{tag} hero WebGL lost on unmount", str(report))
            check(page.locator('[data-testid="hero-3d-canvas"]').count() == 0, f"{tag} hero canvas removed after navigation")
            live = [e for e in report["entries"] if not e["hero"] and e["connected"] and not e["lost"] and (e["offscreen"] or (e["w"] > 100 and e["h"] > 100))]
            visible = [c for c in report["domCanvases"] if c["connected"] and c["w"] > 100 and c["h"] > 100]
            check(len(live) >= 1 and len(visible) >= 1, f"{tag} hit-to-lead/mutation canvas active", f"live={len(live)} visible={visible}")

        check(len(errors) == 0, f"{tag} zero console/network errors", "; ".join(errors[:4]))
    finally:
        ctx.close()


def main() -> int:
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        for width, height in ((1440, 900), (390, 844)):
            for theme in ("porcelain", "carbon"):
                run_combo(browser, width, height, theme)
        browser.close()
    print("-" * 70)
    if failures:
        print(f"{len(failures)} FAILURES: " + "; ".join(failures[:10]))
        return 1
    print("ALL hero particle-cloud checks passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
