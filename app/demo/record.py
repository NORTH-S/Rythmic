import json, sys, time, os
from playwright.sync_api import sync_playwright
OUT = sys.argv[1]; VIDEO = len(sys.argv) > 2
marks = []; T0 = [None]
TOUCH = """
const st=document.createElement('style');st.textContent='.tdot{position:fixed;width:44px;height:44px;margin:-22px 0 0 -22px;border-radius:50%;background:rgba(232,149,124,.45);border:2px solid rgba(192,83,58,.7);pointer-events:none;z-index:9999;animation:td .5s ease-out forwards}@keyframes td{from{transform:scale(.5);opacity:1}to{transform:scale(1.4);opacity:0}}';
document.head.appendChild(st);
document.addEventListener('pointerdown',e=>{const d=document.createElement('div');d.className='tdot';d.style.left=e.clientX+'px';d.style.top=e.clientY+'px';document.body.appendChild(d);setTimeout(()=>d.remove(),600)},true);
"""
with sync_playwright() as p:
    b = p.chromium.launch(args=["--force-device-scale-factor=2"])
    kw = dict(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=False)
    ctx = b.new_context(**kw); ctx.add_init_script(TOUCH)
    pg = ctx.new_page(); T0[0] = time.time()
    frames = []
    if VIDEO:
        import base64
        os.makedirs(OUT + "/fr", exist_ok=True)
        cdp = ctx.new_cdp_session(pg)
        def on_frame(ev):
            i = len(frames); fn = f"{OUT}/fr/{i:05d}.jpg"
            open(fn, "wb").write(base64.b64decode(ev["data"])); frames.append((time.time() - T0[0], fn))
            try: cdp.send("Page.screencastFrameAck", {"sessionId": ev["sessionId"]})
            except Exception: pass
        cdp.on("Page.screencastFrame", on_frame)
        cdp.send("Page.startScreencast", {"format": "jpeg", "quality": 92, "maxWidth": 780, "maxHeight": 1688, "everyNthFrame": 1})
    mark = lambda label: marks.append((round(time.time() - T0[0], 2), label))
    w = pg.wait_for_timeout
    def tap(sel, pause=700): pg.click(sel); w(pause)
    def say(text, wait_sel_count=None, pause=4500):
        n = pg.locator("#msgs > *").count()
        pg.click("#chatIn"); pg.type("#chatIn", text, delay=45); w(300); pg.press("#chatIn", "Enter")
        pg.wait_for_function(f"document.querySelectorAll('#msgs > *').length > {n+1} && !document.querySelector('.typing')", timeout=60000)
        w(pause)
    def scroll(sel, y, pause=1500): pg.evaluate(f"document.querySelector('{sel}').scrollTo({{top:{y},behavior:'smooth'}})"); w(pause)
    pg.goto("http://127.0.0.1:8770/"); w(1500)
    mark("Onboarding: goals, experience, life stage. Cycle data is a separate opt-in")
    pg.click("#oName"); pg.type("#oName", "Amira", delay=90); w(500)
    tap("[data-k=goal] [data-v=strength]"); scroll("#onboard .scroll", 700, 1800); tap("#oGo", 1500)
    mark("Today: readiness, streak, level, league")
    w(1500)
    mark("Daily check-in: synced from watch, low energy, 30 min, legs")
    tap("#tiles", 1200); tap("#sync"); tap("[data-k=energy] [data-v='2']"); tap("[data-k=time_min] [data-v='30']"); tap("[data-k=target_region] [data-v=lower]")
    scroll("#sheet", 900, 1200); 
    mark("The rules engine builds safe options; her personal model predicts the effort; our own LLM explains it")
    tap("#build", 300)
    pg.wait_for_function("!document.querySelector('.typing') && document.querySelector('.plancard')", timeout=60000); w(3500)
    scroll("#msgs", 300, 3500)
    mark("She mentions knee pain: knee-friendly moves are swapped in")
    say("My knee hurts when I squat", pause=4000); scroll("#msgs", 99999, 2500)
    mark("Open questions are answered by the trained ERO model, running locally")
    say("Is it ok to lift on my period?", pause=5000)
    mark("Workout player: sets, rest timer, form cues")
    tap(".plancard [data-a=start]", 2500); tap("#wnext", 2200); tap("#skipRest", 1200); tap("#wnext", 1500)
    for _ in range(40):
        if pg.locator("#rate.on").count(): break
        pg.click("#wnext"); w(120)
    mark("She rates the effort 0-10. It felt harder than predicted (8)")
    w(1500); tap("#rateBody [data-v='8']", 900); tap("#rateBody [data-l] >> nth=1", 900); w(1200)
    mark("Kalman update: the digital twin learns. XP, streak, badge, cashback")
    tap("#saveRate", 3500); scroll("#celebrate .scroll", 400, 3500)
    tap("#backToday", 1800)
    mark("Progress: quests, badges and what the twin has learned about her")
    tap(".tab[data-tab=progress]", 2000); scroll("#progress .scroll", 520, 3500); scroll("#progress .scroll", 900, 2500)
    mark("Weekly league and buddy match")
    tap(".tab[data-tab=league]", 3000)
    mark("Gym: fits the session into her day")
    tap(".tab[data-tab=gym]", 3000)
    mark("Next day: the plan adapts to what the twin learned")
    tap(".tab[data-tab=today]", 800); tap("#gear", 1200); tap("#sTom", 1200); tap(".tab[data-tab=coach]", 800)
    say("30 mins, slept badly, legs", pause=3000); scroll("#msgs", 99999, 4500)
    mark("end")
    w(500); vpath = None
    if VIDEO:
        frames.append((time.time() - T0[0], frames[-1][1]))
        with open(OUT + "/frames.txt", "w") as f:
            for (t, fn), (t2, _) in zip(frames, frames[1:]): f.write(f"file '{fn}'\nduration {max(t2 - t, 0.001):.4f}\n")
            f.write(f"file '{frames[-1][1]}'\n")
        vpath = OUT + "/frames.txt"
    ctx.close(); b.close()
json.dump({"marks": marks, "video": vpath}, open(os.path.join(OUT, "marks.json"), "w"), indent=1)
print(marks[-1], vpath)
