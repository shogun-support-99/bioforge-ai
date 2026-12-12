"""BioForge v7 exhaustive render + accessibility audit (temporary audit runner)."""
from __future__ import annotations
import json, os, re, time
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE = os.environ.get("BIOFORGE_URL", "http://localhost:8000")
ROOT = Path("/data/home/bioforge-ai")
OUT = ROOT / "tests" / "audit_artifacts" / "v7_full"
OUT.mkdir(parents=True, exist_ok=True)
AXE = Path("/tmp/axe.min.js").read_text()
ROUTES = [
    ("/", None, "landing"),
    ("/studio/hit-to-lead", "Hit-to-Lead Lab", "hit-to-lead"),
    ("/studio/disease-triage?preset=high", "Explainable Disease Triage", "disease-triage"),
    ("/studio/mutation-docking", "Mutation 3D", "mutation-docking"),
    ("/studio/drug-safety?preset=clopidogrel-poly", "Drug Safety Intelligence", "drug-safety"),
]
COMBOS = [(1440,900),(1366,768),(768,1024),(390,844)]
results=[]

INIT = """
window.__bfWebglContexts = 0;
window.__bfCanvasContexts = [];
const originalGetContext = HTMLCanvasElement.prototype.getContext;
HTMLCanvasElement.prototype.getContext = function(type, ...args) {
  window.__bfCanvasContexts.push(type);
  if (String(type).includes('webgl')) window.__bfWebglContexts += 1;
  return originalGetContext.call(this, type, ...args);
};
if (window.OffscreenCanvas) {
  const originalOffscreenGetContext = OffscreenCanvas.prototype.getContext;
  OffscreenCanvas.prototype.getContext = function(type, ...args) {
    window.__bfCanvasContexts.push('offscreen:' + type);
    if (String(type).includes('webgl')) window.__bfWebglContexts += 1;
    return originalOffscreenGetContext.call(this, type, ...args);
  };
}
"""

def audit_render(browser, path, heading, name, theme, width, height):
    context = browser.new_context(viewport={"width":width,"height":height}, device_scale_factor=1)
    context.add_init_script(f"try {{ localStorage.setItem('bf-theme', '{theme}'); }} catch(e) {{}}")
    context.add_init_script(INIT)
    page = context.new_page()
    page.set_default_timeout(45000)
    console=[]; pageerrors=[]; failed=[]
    page.on("console", lambda m: console.append(m.text) if m.type=="error" else None)
    page.on("pageerror", lambda e: pageerrors.append(str(e)))
    page.on("response", lambda r: failed.append(f"{r.status} {r.url}") if r.status>=400 else None)
    started=time.time()
    page.goto(BASE+path, wait_until="networkidle")
    if heading:
        page.get_by_role("heading", name=heading, exact=True).wait_for()
    page.wait_for_timeout(2200 if name != "drug-safety" else 3500)
    page.add_script_tag(content=AXE)
    axe = page.evaluate("""async () => {
      const r = await axe.run(document, {runOnly:{type:'tag',values:['wcag2a','wcag2aa','wcag21a','wcag21aa']}});
      return r.violations.map(v => ({id:v.id,impact:v.impact,help:v.help,nodes:v.nodes.slice(0,6).map(n=>({target:n.target,summary:n.failureSummary}))}));
    }""")
    metrics = page.evaluate("""() => {
      const de=document.documentElement;
      const visible = el => { const s=getComputedStyle(el),r=el.getBoundingClientRect(); return s.display!=='none'&&s.visibility!=='hidden'&&+s.opacity>0&&r.width>0&&r.height>0; };
      const all=[...document.querySelectorAll('body *')].filter(visible);
      const interactives=[...document.querySelectorAll('button,a[href],input,select,textarea,[role=button],[role=tab]')].filter(el=>visible(el)&&!el.closest('[inert],[aria-hidden="true"]'));
      const unnamed=interactives.filter(el => {
        const name=(el.getAttribute('aria-label')||el.getAttribute('title')||el.innerText||el.value||'').trim();
        return !name && !el.querySelector('img[alt],svg title');
      }).map(el=>el.outerHTML.slice(0,180));
      const clipped=interactives.filter(el=>{
        const r=el.getBoundingClientRect();
        if(r.bottom<0||r.top>innerHeight) return false;
        return r.left < -2 || r.right > innerWidth+2;
      }).map(el=>({tag:el.tagName,text:(el.innerText||el.getAttribute('aria-label')||'').trim().slice(0,60),rect:[el.getBoundingClientRect().left,el.getBoundingClientRect().right]}));
      const zeroText=all.filter(el=>['P','H1','H2','H3','H4','TD','TH','SPAN'].includes(el.tagName)&&el.children.length===0&&(el.textContent||'').trim()&&el.getBoundingClientRect().width<1).map(el=>el.outerHTML.slice(0,120));
      const imgs=[...document.images].filter(i=>i.complete&&i.naturalWidth===0).map(i=>i.src);
      const nav=performance.getEntriesByType('navigation')[0];
      const resources=performance.getEntriesByType('resource');
      return {
        theme:document.querySelector('[data-theme]')?.getAttribute('data-theme'),
        overflow:de.scrollWidth-de.clientWidth,
        bodyScrollWidth:document.body.scrollWidth,
        canvases:document.querySelectorAll('canvas').length,
        canvasContexts:window.__bfCanvasContexts||[],
        webglContexts:window.__bfWebglContexts||0,
        interactiveCount:interactives.length,unnamed,clipped,zeroText,brokenImages:imgs,
        bodyFont:getComputedStyle(document.body).fontFamily,
        fonts:{jakarta:document.fonts.check('14px "Plus Jakarta Sans"'),mono:document.fonts.check('14px "JetBrains Mono"'),serif:document.fonts.check('14px "Instrument Serif"')},
        timing:nav?{dcl:Math.round(nav.domContentLoadedEventEnd),load:Math.round(nav.loadEventEnd),transfer:nav.transferSize}:null,
        resourceCount:resources.length,
        resourceTransfer:resources.reduce((a,r)=>a+(r.transferSize||0),0)
      };
    }""")
    # Screenshot all baseline renders for visual inspection.
    file=f"{name}-{theme}-{width}x{height}.png"
    page.screenshot(path=str(OUT/file), full_page=False)
    result={"route":path,"name":name,"theme":theme,"viewport":[width,height],"seconds":round(time.time()-started,1),
            "console":console,"pageerrors":pageerrors,"failedRequests":failed,"metrics":metrics,"axe":axe,"screenshot":file}
    results.append(result)
    print(("PASS" if not(console or pageerrors or failed or axe or metrics['overflow']>1 or metrics['unnamed'] or metrics['clipped'] or metrics['brokenImages']) else "FAIL"),
          name,theme,f"{width}x{height}",
          f"overflow={metrics['overflow']} webgl={metrics['webglContexts']} canvas={metrics['canvases']} axe={len(axe)} console={len(console)} http={len(failed)} clipped={len(metrics['clipped'])}",flush=True)
    context.close()

with sync_playwright() as p:
    browser=p.chromium.launch(headless=True,args=["--enable-webgl","--ignore-gpu-blocklist","--use-gl=swiftshader","--enable-unsafe-swiftshader"])
    try:
        for width,height in COMBOS:
            for theme in ["carbon","porcelain"]:
                for path,heading,name in ROUTES:
                    try: audit_render(browser,path,heading,name,theme,width,height)
                    except Exception as e:
                        results.append({"route":path,"name":name,"theme":theme,"viewport":[width,height],"fatal":type(e).__name__+": "+str(e)})
                        print("FATAL",name,theme,width,type(e).__name__,str(e)[:180],flush=True)
    finally: browser.close()
(OUT/"render-audit.json").write_text(json.dumps(results,indent=2))
print(f"WROTE {OUT/'render-audit.json'} with {len(results)} renders",flush=True)
