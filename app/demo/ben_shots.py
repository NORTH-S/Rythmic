import sys, os
from playwright.sync_api import sync_playwright
OUT = sys.argv[1]; os.makedirs(OUT, exist_ok=True)
with sync_playwright() as p:
    b = p.chromium.launch(args=["--force-device-scale-factor=2", "--lang=en-GB"])
    ctx = b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, locale="en-GB")
    pg = ctx.new_page(); errs = []; pg.on("pageerror", lambda e: errs.append(str(e))); pg.on("dialog", lambda d: d.accept())
    w = pg.wait_for_timeout
    def shot(n): pg.screenshot(path=f"{OUT}/{n}.png"); print("shot", n, flush=True)
    def scroll(sel, y): pg.evaluate(f"document.querySelector('{sel}').scrollTop={y}"); w(250)
    def scroll_to(sel, el, off=10, txt=None):
        js = f"""(()=>{{const c=document.querySelector('{sel}');let els=[...c.querySelectorAll('{el}')];{f"els=els.filter(e=>e.textContent.includes('{txt}'));" if txt else ""}const e=els[els.length-1];
          const r=e.getBoundingClientRect(),rc=c.getBoundingClientRect();c.scrollTop+=r.top-rc.top-{off}}})()"""
        pg.evaluate(js); w(250)
    pg.goto("http://127.0.0.1:8770/"); w(700)
    pg.fill("#oName", "Amira"); pg.click("#oNext"); w(250); pg.click("[data-v=get_stronger]"); w(150); shot("1_SignUp_a_Goal")
    pg.click("#oNext"); pg.click("#oNext"); w(150); pg.click("#oNext"); w(250); pg.click("[data-v=regular_cycle]"); pg.click("#oCyc"); w(200)
    pg.fill("#oPer", "2026-12-05"); pg.dispatch_event("#oPer", "change"); pg.evaluate("document.activeElement.blur()"); w(150); shot("1_SignUp_b_Cycle")
    pg.click("#oNext"); w(200); pg.click("#oGo"); w(500)
    pg.click("#tiles"); w(500); pg.click("[data-k=energy] [data-v='2']")
    pg.evaluate("const r=document.querySelector('#pain'); r.value=5; r.dispatchEvent(new Event('change'))"); w(300); scroll("#sheet", 0); shot("2_CheckIn_a_Wearables_pain")
    pg.click("[data-tag=cramps]"); pg.click("[data-tag=fatigue]"); pg.click("[data-tag=bloating]"); pg.click("[data-tag=calm]"); w(150); scroll_to("#sheet", ".fsec", 20, "Mood"); shot("2_CheckIn_b_Symptoms")
    pg.click("[data-k=time_min] [data-v='30']"); pg.click("[data-k=target_region] [data-v=lower]"); pg.click("#build")
    pg.wait_for_function("!document.querySelector('.typing') && document.querySelector('.plancard')", timeout=60000); w(500)
    scroll_to("#msgs", ".plancard", 8); shot("4_Workout_a_Plan_adjusted_for_today")
    pg.click(".tab[data-tab=gym]"); w(400); shot("3_Calendar_b_Day_view_period")
    pg.click(".seg button[data-v=month]"); w(400); shot("3_Calendar_a_Month_view")
    pg.click(".tab[data-tab=today]"); w(300); pg.click("#playBtn"); w(1000); pg.click("#vplay"); w(1800); shot("4_Workout_b_Player")
    for _ in range(60):
        if pg.locator("#rate.on").count(): break
        if pg.locator("#skipRest").is_visible(): pg.click("#skipRest"); w(50)
        pg.click("#wnext"); w(60)
    pg.click("#rateBody [data-v='7']"); pg.click("#saveRate"); w(900); pg.click("#backToday"); w(300)
    for rpe in ("8", "6", "7"):   # a few more days so the twin has something to show
        pg.click(".tab[data-tab=today]"); w(200); pg.click("#gear"); w(400); pg.click("#sTom"); w(2700)
        pg.click("#tiles"); w(400); pg.click("[data-k=time_min] [data-v='30']"); pg.click("#build")
        pg.wait_for_function("!document.querySelector('.typing') && document.querySelector('.plancard')", timeout=60000); w(300)
        pg.click(".tab[data-tab=today]"); w(200); pg.click("#playBtn"); w(400)
        for _ in range(60):
            if pg.locator("#rate.on").count(): break
            if pg.locator("#skipRest").is_visible(): pg.click("#skipRest"); w(40)
            pg.click("#wnext"); w(50)
        pg.click(f"#rateBody [data-v='{rpe}']"); pg.click("#saveRate"); w(700); pg.click("#backToday"); w(300)
    pg.click(".tab[data-tab=progress]"); w(400)
    scroll_to("#progress .scroll", ".card", 10, "Strength progress"); shot("5_Stats_a_Strength_progress")
    scroll_to("#progress .scroll", ".card", 10, "Your digital twin"); shot("5_Stats_b_Digital_twin")
    pg.click(".tab[data-tab=league]"); w(300); pg.click("[data-s=new]"); w(200); pg.fill("#lgName", "Girls who lift"); pg.click("#lgMake"); w(2700)
    shot("6_Social_a_League_switcher")
    pg.click(".seg [data-v=feed]"); w(300); pg.click(".acts [data-k] >> nth=1"); w(200); shot("6_Social_b_Friends_feed")
    b.close()
print("errors:", errs)
