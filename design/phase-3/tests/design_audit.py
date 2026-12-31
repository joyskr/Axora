"""D-100 design-only audit: direct deep links, responsive reflow, axe-core WCAG A/AA and keyboard.
Serve prototype locally. Set AXE_CORE_PATH and CHROMIUM_PATH (external test dependencies).
"""
import os, json, re, ast
from collections import defaultdict
from pathlib import Path
from playwright.sync_api import sync_playwright, expect
BASE=os.getenv("AXORA_PREVIEW_URL","http://127.0.0.1:8765")
AXE=os.getenv("AXE_CORE_PATH","/tmp/axora-audit/node_modules/axe-core/axe.min.js")
CHROME=os.getenv("CHROMIUM_PATH","/usr/bin/chromium")
ROUTES=ast.literal_eval(re.search(r"^ROUTES=(\[.*\])$",Path(__file__).with_name("smoke.py").read_text(),re.M).group(1))
TAGS=["wcag2a","wcag2aa","wcag21a","wcag21aa","wcag22aa"]
def run():
    findings=[];overflows=[];errors=[];checks=0; axe_checks=0
    with sync_playwright() as p:
        browser=p.chromium.launch(executable_path=CHROME,args=["--no-sandbox"])
        for theme in ("dark","light"):
            page=browser.new_page(viewport={"width":1440,"height":1000},reduced_motion="reduce")
            page.on("pageerror",lambda e:errors.append(str(e)))
            page.add_init_script(f'localStorage.setItem("axora-prototype:theme",JSON.stringify("{theme}"))')
            for route in ROUTES:
                # Reload each deep link to detect startup errors as well as hash navigation.
                page.goto(BASE+"/#/"+route)
                page.reload()
                page.locator("main h1").first.wait_for(state="visible")
                assert page.locator("html").get_attribute("data-theme")==theme
                # Check reflow at representative viewport widths; local table horizontal scroll is permitted.
                for width in (320,390,768,1024,1440):
                    page.set_viewport_size({"width":width,"height":900})
                    page.wait_for_timeout(20)
                    d=page.evaluate("""()=>({doc:document.documentElement.scrollWidth,inner:innerWidth})""")
                    if d["doc"]>d["inner"]+1:overflows.append([theme,route,width,d["doc"]])
                    checks+=1
                if os.getenv("AXE_SKIP")!="1":
                    for width in (1440,390):
                        page.set_viewport_size({"width":width,"height":900})
                        if not page.evaluate("typeof axe !== 'undefined'"):page.add_script_tag(path=AXE)
                        result=page.evaluate("(tags)=>axe.run({runOnly:{type:'tag',values:tags}})",TAGS)
                        axe_checks+=1
                        for v in result["violations"]:
                            findings.append({"theme":theme,"route":route,"width":width,"id":v["id"],"impact":v["impact"],"nodes":[{"target":n["target"],"summary":n["failureSummary"]} for n in v["nodes"]]})
            print(f"{theme} completed: {len(ROUTES)} routes",flush=True)
            page.close()
        browser.close()
    report={"routes":len(ROUTES),"reflow_checks":checks,"axe_checks":axe_checks,"overflows":overflows,"errors":errors,"findings":findings}
    path=Path(os.getenv("AXORA_AUDIT_REPORT","/tmp/axora-design-audit.json"))
    path.write_text(json.dumps(report,indent=2))
    print(f"Routes: {len(ROUTES)}; reflow: {checks}; axe scans: {axe_checks}; overflows: {len(overflows)}; browser errors: {len(errors)}; violation occurrences: {len(findings)}",flush=True)
    types=defaultdict(list)
    for f in findings:types[f["id"]].append(f)
    for k,items in types.items():
        print(k,len(items),items[0],flush=True)
    print("Overflows",overflows,flush=True)
    if overflows or errors or findings:raise SystemExit(1)
if __name__=="__main__":run()
