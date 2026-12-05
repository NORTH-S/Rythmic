"""Capture every distinct screen of the app (phone size, 2x) with descriptive names."""
import json, sys, os
from playwright.sync_api import sync_playwright
OUT = sys.argv[1]; os.makedirs(OUT, exist_ok=True)
names = []
with sync_playwright() as p:
    b = p.chromium.launch(args=["--force-device-scale-factor=2"])
    ctx = b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True)
    pg = ctx.new_page(); errs = []; pg.on("pageerror", lambda e: errs.append(str(e))); pg.on("dialog", lambda d: d.accept())
    w = pg.wait_for_timeout
    def shot(n): pg.screenshot(path=f"{OUT}/{n}.png"); names.append(n)
    def scroll(sel, y): pg.evaluate(f"document.querySelector('{sel}').scrollTop={y}"); w(250)
    def chat(text):
        n = pg.locator("#msgs > *").count()
        pg.fill("#chatIn", text); pg.press("#chatIn", "Enter")
        pg.wait_for_function(f"document.querySelectorAll('#msgs > *').length > {n+1} && !document.querySelector('.typing')", timeout=60000); w(400)
    pg.goto("http://127.0.0.1:8770/"); w(800)
    # ---------- onboarding
    pg.fill("#oName", "Amira"); w(200); shot("01_Onboarding_1_Welcome")
    pg.click("#oNext"); w(250); shot("02_Onboarding_2_Goal")
    pg.click("#oNext"); w(250); shot("03_Onboarding_3_Experience")
    pg.click("#oNext"); w(250); shot("04_Onboarding_4_Where_you_train")
    pg.click("#oNext"); w(250); pg.click("[data-v=regular_cycle]"); w(150); pg.click("#oCyc"); w(200)
    pg.fill("#oPer", "2026-11-30"); pg.dispatch_event("#oPer", "change"); w(150); shot("05_Onboarding_5_Cycle")
    pg.click("#oNext"); w(250); shot("06_Onboarding_6_Almost_there")
    pg.click("#oGo"); w(600)
    # ---------- today + check-in
    shot("07_Today_before_check_in")
    pg.click("#tiles"); w(500); pg.click("#sync"); w(200); pg.click("[data-k=energy] [data-v='2']"); w(150); scroll("#sheet", 0); shot("08_Check_in_1_Sleep_energy_pain")
    pg.click("[data-tag=calm]"); pg.click("[data-tag=fatigue]"); pg.click("[data-tag=bloating]"); w(150); scroll("#sheet", 560); shot("09_Check_in_2_Mood_symptoms")
    pg.click("[data-tag=walk]"); pg.click("[data-k=time_min] [data-v='30']"); pg.click("[data-k=target_region] [data-v=lower]"); w(150); scroll("#sheet", 99999); shot("10_Check_in_3_Other_activity_time_focus")
    pg.click("#build"); pg.wait_for_function("!document.querySelector('.typing') && document.querySelector('.plancard')", timeout=60000); w(500)
    scroll("#msgs", 0); shot("11_Coach_1_Plan_explained")
    scroll("#msgs", 99999); shot("12_Coach_2_Plan_card")
    pg.click(".plancard [data-a=swap]"); w(500); shot("13_Coach_3_Swap_exercise_sheet")
    pg.click("#sheet [data-x] >> nth=0"); w(500); scroll("#msgs", 99999); shot("14_Coach_4_Exercise_swapped")
    chat("My knee hurts when I squat"); scroll("#msgs", 99999); shot("15_Coach_5_Knee_pain_safer_plan")
    chat("Is it ok to lift on my period?"); shot("16_Coach_6_Question_answered_by_LLM")
    chat("I had chest pain yesterday"); shot("17_Coach_7_Safety_stop")
    # ---------- today with plan
    pg.click(".tab[data-tab=today]"); w(400); shot("18_Today_with_plan")
    scroll("#today .scroll", 99999); shot("19_Today_scrolled_coach_card")
    pg.click(".tab[data-tab=today]"); scroll("#today .scroll", 0); pg.click("#gear"); w(500); shot("20_Settings_sheet")
    pg.evaluate("document.getElementById('sheetBg').click()"); w(400)
    # ---------- workout player
    pg.click("#playBtn"); w(1300); shot("21_Workout_1_Bodyweight_exercise")
    pg.click("#wnext"); w(400); shot("22_Workout_2_Rest_timer")
    pg.click("#skipRest"); w(300)
    for _ in range(30):
        if pg.locator("#workout [data-kg='1']").count(): break
        pg.click("#wnext"); w(60)
        if pg.locator("#skipRest").is_visible(): pg.click("#skipRest"); w(60)
    w(300); shot("23_Workout_3_Weighted_exercise_log")
    pg.click("#workout [data-kg='1']"); pg.click("#wnext"); w(300); pg.click("#skipRest"); w(200)
    pg.click("#workout [data-kg='1']"); pg.click("#workout [data-kg='1']"); pg.click("#wnext"); w(300); pg.click("#skipRest"); w(300)
    shot("24_Workout_4_New_PB")
    for _ in range(40):
        if pg.locator("#rate.on").count(): break
        pg.click("#wnext"); w(60)
    w(300); pg.click("#rateBody [data-v='8']"); pg.click("#rateBody [data-l] >> nth=0"); w(200); shot("25_Rate_effort")
    pg.click("#saveRate"); w(1200); shot("26_Celebration_1_XP_streak_badge")
    scroll("#celebrate .scroll", 99999); shot("27_Celebration_2_Coach_learned_reward")
    pg.click("#backToday"); w(400); shot("28_Today_session_done")
    # ---------- progress
    pg.click(".tab[data-tab=progress]"); w(400); shot("29_Progress_1_Level_quests")
    scroll("#progress .scroll", 430); shot("30_Progress_2_Digital_twin")
    scroll("#progress .scroll", 99999); shot("31_Progress_3_Badges")
    # ---------- workout tab calendar
    pg.click(".tab[data-tab=gym]"); w(500); shot("32_Calendar_1_Day_view_today")
    pg.click(".wstrip button >> nth=1"); w(400); shot("33_Calendar_2_Day_view_period_day")
    pg.click(".seg button[data-v=month]"); w(400); shot("34_Calendar_3_Month_view_period_shading")
    # ---------- league
    pg.click(".tab[data-tab=league]"); w(400); shot("35_League_1_Public")
    scroll("#league .scroll", 99999); shot("36_League_2_Buddy_match")
    pg.click("[data-t=private]"); w(300); shot("37_League_3_Private_create")
    pg.fill("#lgName", "Girls who lift"); pg.click("#lgMake"); w(2600); shot("38_League_4_Private_league")
    # ---------- nutrition
    pg.click(".tab[data-tab=nutrition]"); w(400); shot("39_Nutrition_1_Overview")
    scroll("#nutrition .scroll", 99999); shot("40_Nutrition_2_Meals")
    pg.click("[data-meal=Dinner]"); w(500); shot("41_Nutrition_3_Log_meal_sheet")
    pg.click("#sheet [data-m] >> nth=3"); w(300)
    # ---------- flare day + next day
    pg.click(".tab[data-tab=today]"); w(300); pg.click("#gear"); w(400); pg.click("#sTom"); w(2800)
    pg.click("#tiles"); w(400); pg.evaluate("const r=document.querySelector('#pain'); r.value=7; r.dispatchEvent(new Event('change'))"); w(300); scroll("#sheet", 250)
    shot("42_Check_in_4_Flare_day")
    pg.click("[data-k=time_min] [data-v='30']"); pg.click("#build"); pg.wait_for_function("!document.querySelector('.typing')", timeout=60000); w(600)
    scroll("#msgs", 99999); shot("43_Coach_8_Flare_day_plan")
    b.close()
json.dump(names, open(f"{OUT}/names.json", "w"))
print(len(names), "errors:", errs)
