import os
from playwright.sync_api import sync_playwright
BASE="http://localhost:8000"
fails=[]
with sync_playwright() as pw:
    b=pw.chromium.launch()
    ctx=b.new_context(viewport={"width":1440,"height":900})
    p=ctx.new_page(); p.set_default_timeout(30000)
    p.goto(BASE+"/", wait_until="networkidle"); p.wait_for_timeout(1800)
    # EGFR card
    p.locator('[data-testid="story-card-egfr-t790m"] a').first.click()
    p.wait_for_url("**/studio/mutation-docking**"); p.wait_for_timeout(2600)
    body=p.locator("body").inner_text()
    print("EGFR url", p.url)
    print("EGFR state", "EGFR T790M" in body, "T790M" in body)
    if "egfr_t790m" not in p.url or "EGFR T790M" not in body: fails.append("egfr permalink")
    # back to landing then RFD4
    p.goto(BASE+"/", wait_until="networkidle"); p.wait_for_timeout(1400)
    p.locator('[data-testid="story-card-rfd4-binder"] a').first.click()
    p.wait_for_url("**/studio/mutation-docking**"); p.wait_for_timeout(2400)
    body=p.locator("body").inner_text()
    print("RFD4 url", p.url)
    print("RFD4 panel", "De Novo Design" in body, "RFD4-Proteina" in body)
    if "mode=rfd4" not in p.url or "De Novo Design" not in body: fails.append("rfd4 permalink")
    # clopidogrel
    p.goto(BASE+"/", wait_until="networkidle"); p.wait_for_timeout(1400)
    p.locator('[data-testid="story-card-clopidogrel-cyp2c19"] a').first.click()
    p.wait_for_url("**/studio/drug-safety**"); p.wait_for_timeout(2600)
    body=p.locator("body").inner_text()
    print("CYP url", p.url)
    print("CYP state", "Clopidogrel" in body, "Omeprazole" in body, "CYP2C19" in body)
    if "clopidogrel-poly" not in p.url or "Clopidogrel" not in body or "CYP2C19" not in body: fails.append("cyp permalink")
    b.close()
print("FAILS", fails)
raise SystemExit(1 if fails else 0)
