/* Rythmic - mobile app prototype (The Coalition, DE4-ERO).
 * Planner + personal model run here on the phone (Engine). The trained language model (ero-coach in Ollama)
 * is reached through the laptop server at /api/*; without it the app falls back to the offline parser + templates.
 */
(function () {
"use strict";
const $ = id => document.getElementById(id);
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
const clamp = (x, a, b) => Math.max(a, Math.min(b, x));
const KEY = "rhythmic.v1";
const DAY = 864e5;
const BY = Engine.BY_ID;
const ICON = {
  play: '<svg viewBox="0 0 24 24"><path d="M7 4.5v15l13-7.5z"/></svg>',
  check: '<svg viewBox="0 0 24 24" fill="none" stroke-width="3.5" stroke-linecap="round" stroke-linejoin="round"><path d="M5 12.5l4.5 4.5L19 7.5"/></svg>',
  gear: '<svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z"/></svg>',
  back: '<svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"><path d="M15 5l-7 7 7 7"/></svg>',
};

// ------------------------------------------------------------------ state
let S = load();
function load() {
  try { const s = JSON.parse(localStorage.getItem(KEY)); if (s && s.v === 1) { s.rewards ??= []; s.privateLeagues ??= []; s.nutri ??= null; s.cashStep ??= 2; return s; } } catch (e) {}
  return null;
}
function save() { try { localStorage.setItem(KEY, JSON.stringify(S)); } catch (e) {} }
const now = () => Date.now() + (S ? S.dayOffset : 0) * DAY;
const midnight = t => { const d = new Date(t); d.setHours(0, 0, 0, 0); return d.getTime(); };
const dayIdx = () => Math.round((midnight(now()) - midnight(S.joined)) / DAY);
const dateOf = idx => new Date(midnight(S.joined) + idx * DAY);
const weekStart = idx => { const d = dateOf(idx); return idx - ((d.getDay() + 6) % 7); };

function fresh(profile) {
  const t = Date.now(), d0 = 0;
  const s = { v: 1, profile, joined: t - 20 * DAY, dayOffset: 0, history: Engine.newHistory(), twin: Engine.newTwin(),
    sessions: [], checkin: null, plan: null, chat: [], lastFb: null, quests: {},
    xp: 1180, weeklyXp: 1180, streak: 12, cashStep: 2, rewards: [], privateLeagues: [], nutri: null, badges: ["First week", "Early bird"], active: [] };
  // demo history: active on most of the last 12 days (rest days keep the streak alive)
  const today = 20;
  for (let i = 1; i <= 12; i++) if (i % 3 !== 0) s.active.push(today - i);
  s.lastActive = today - 1; s.weekSeed = { week: null, n: 1 };
  return s;
}

// ------------------------------------------------------------------ server (trained LLM)
const API = { ok: false, llm: false, model: "", lan: "" };
async function api(path, body, ms = 25000) {
  const ctl = new AbortController(); const tm = setTimeout(() => ctl.abort(), ms);
  try {
    const r = await fetch("api/" + path, { method: body ? "POST" : "GET", signal: ctl.signal,
      headers: { "content-type": "application/json" }, body: body ? JSON.stringify(body) : undefined });
    if (!r.ok) throw new Error(r.status);
    return await r.json();
  } finally { clearTimeout(tm); }
}
async function checkServer() {
  try { const h = await api("health", null, 2500); API.ok = true; API.llm = !!h.llm; API.model = h.model; API.lan = h.lan || ""; }
  catch (e) { API.ok = false; API.llm = false; }
  renderModelPill(); renderSide();
}

// ------------------------------------------------------------------ helpers
const LEVELS = [0, 100, 250, 450, 650, 850, 1050, 1500, 2000, 2600, 3300, 4100, 5000];
const LVNAME = ["", "New mover", "Starter", "Regular", "Committed", "Strong start", "Rising", "Steady lifter", "Strong lifter", "Power lifter", "Elite", "Legend", "Icon"];
function level(xp) {
  let lv = 1; while (lv < LEVELS.length - 1 && xp >= LEVELS[lv]) lv++;
  const from = LEVELS[lv - 1], to = LEVELS[lv];
  return { lv, from, to, pct: clamp((xp - from) / (to - from), 0, 1), name: LVNAME[lv], next: LVNAME[lv + 1] || "" };
}
const fmt = n => Math.round(n).toLocaleString("en-GB");
const REGION = { lower: "Lower body", upper: "Upper body", full: "Full body" };
const greet = () => { const h = new Date(now()).getHours(); return h < 12 ? "Morning" : h < 18 ? "Afternoon" : "Evening"; };
const dateLine = () => new Date(now()).toLocaleDateString("en-GB", { weekday: "long", day: "numeric", month: "long" });
const engineProfile = () => ({ experience: S.profile.experience, goal: S.profile.goal, restrictions: [],
  equipment: S.profile.equipment === "home" ? ["bodyweight", "dumbbell"] : ["bodyweight", "dumbbell", "barbell", "machine", "cable"] });
function sleepScore(h) { return h < 5 ? 1 : h < 6 ? 2 : h < 7 ? 3 : h < 8 ? 4 : 5; }
function readiness(c) {
  if (!c) return null;
  return clamp(Math.round(70 + 8 * (c.sleep - 3) + 8 * (c.energy - 3) - 6 * (c.soreness - 2) - 4 * Math.max(0, (c.pain || 0) - 2) - 5 * c.symptoms.length), 20, 98);
}
function confidence() { return clamp(Math.round(100 - 55 * Math.sqrt(S.twin.P[0][0])), 40, 95); }
function cycleInfo() {
  const p = S.profile; if (!p.shareCycle || !p.periodStart) return null;
  const len = p.cycleLen || 28, start = midnight(new Date(p.periodStart).getTime());
  let day = Math.floor((midnight(now()) - start) / DAY) % len; if (day < 0) day += len; day += 1;
  const phase = day <= 5 ? "Period" : day <= 12 ? "Follicular" : day <= 16 ? "Ovulation" : "Luteal";
  return { day, len, phase, toNext: len - day + 1 };
}
// cycle day for any calendar day, and how painful we expect that period day to be (0..1)
function cycleDayOf(di) {
  const p = S.profile; if (!p.shareCycle || !p.periodStart) return null;
  const len = p.cycleLen || 28, start = midnight(new Date(p.periodStart).getTime());
  let d = Math.round((midnight(S.joined) + di * DAY - start) / DAY) % len; if (d < 0) d += len; return d + 1;
}
const PAIN_PRIOR = [0.85, 1.0, 0.7, 0.45, 0.25];       // typical: worst on days 1-2, easing by day 5
function periodPain(di) {
  const cd = cycleDayOf(di); if (!cd || cd > 5) return null;
  let v = PAIN_PRIOR[cd - 1];
  const log = (S.painLog || {})[cd];                    // her own logged pain on this cycle day pulls the estimate
  if (log && log.length) { const m = log.reduce((a, b) => a + b, 0) / log.length / 10; v = (v + 2 * m * log.length) / (1 + 2 * log.length); }
  return { cd, v: clamp(v, 0.1, 1) };
}
function periodBg(v) {                                   // light pink -> deep rose
  const a = [246, 211, 221], b = [168, 40, 78], m = (x, y) => Math.round(x + (y - x) * v);
  return { bg: `rgb(${m(a[0], b[0])},${m(a[1], b[1])},${m(a[2], b[2])})`, fg: v > 0.55 ? "#fff" : "#7A1E3A" };
}
const PAINWORD = v => v > 0.8 ? "more pain likely" : v > 0.55 ? "some pain likely" : "lighter day";
function insight() {
  const t = S.twin, n = t.n_updates;
  if (n < 3) return [`Your coach is still learning you`, `${3 - n} more rated session${3 - n === 1 ? "" : "s"} until plans are tuned to you`];
  const [o, sl, sy] = t.m;
  if (sl > 0.2) return ["Short sleep hits your sessions harder", "I plan lighter after poor nights"];
  if (sy > 0.2) return ["Symptoms change how training feels for you", "Flare days still count toward your streak"];
  if (o > 0.4) return ["Sessions feel harder for you than average", "I've tuned your plans to match"];
  if (o < -0.4) return ["You're stronger than your plan assumed", "I'm nudging your sessions up"];
  return ["Your plans are tuned to you", `Learned from ${n} rated sessions`];
}
function award(key, xp) {
  const d = dayIdx(); S.quests[d] = S.quests[d] || {};
  if (S.quests[d][key]) return 0;
  S.quests[d][key] = true; S.xp += xp; S.weeklyXp += xp; return xp;
}
function markActive() {
  const d = dayIdx();
  if (S.lastActive === d) return;
  const gap = d - S.lastActive;
  S.streak = gap <= 3 ? S.streak + gap : 1;
  S.lastActive = d; if (!S.active.includes(d)) S.active.push(d);
}
function streakAlive() { return dayIdx() - S.lastActive <= 3; }
function weekSessions() {
  const ws = weekStart(dayIdx());
  if (!S.weekSeed.week) S.weekSeed.week = ws;
  const seed = S.weekSeed.week === ws ? S.weekSeed.n : 0;
  return seed + S.sessions.filter(x => x.day >= ws).length;
}
function toast(msg) { const t = $("toast"); t.textContent = msg; t.classList.add("on"); clearTimeout(t._h); t._h = setTimeout(() => t.classList.remove("on"), 2400); }

// small (i) button: explanations live behind it instead of on screen
const INFO = {
  flare: ["Flare days", "On a pain 6+ day, check in and I'll swap in gentle moves. They still count toward your streak."],
  wear: ["Wearables", "Apple Health, Garmin and Oura can fill in your sleep and resting heart rate automatically (demo data in this prototype)."],
  hormone: ["At-home hormone tests", "Link a test kit to add hormone results to your check-ins. Coming soon."],
  rate: ["Why rate effort?", "I predicted how hard this would feel. The gap between my prediction and your rating is how your digital twin learns what training feels like for you."],
  streak: ["Streaks", "Rest days keep your streak alive. Up to two rest days in a row won't break it."],
  strength: ["Strength progress", "Dips line up with period and low-energy days, when your plan was eased on purpose. The overall trend keeps going up. Demo history plus your real sessions."],
  twin: ["Your digital twin", "Each dot is how hard a session felt vs what I predicted. The shaded band is my uncertainty: it shrinks as I learn you. Everything I learn stays on this phone."],
  rewards: ["Partner rewards", "Every 3 workouts unlocks a partner reward, like a Lululemon discount or a free coffee."],
  reminders: ["Gentle reminders", "One nudge before your free slot in the calendar."],
  swap: ["Swapping exercises", "Only trainer-reviewed alternatives for the same movement are shown."],
  water: ["Water", "Tap the tile to add a glass."],
};
const ib = k => `<button class="ib" data-info="${k}" aria-label="More info">i</button>`;
document.addEventListener("click", e => {
  const b = e.target.closest("[data-info]"); if (!b) return;
  e.stopPropagation(); e.preventDefault();
  const [t, x] = INFO[b.dataset.info] || ["", ""];
  openSheet(`<h2 style="font-size:20px;margin-bottom:8px">${esc(t)}</h2><p style="font-size:15px;line-height:1.5;margin:0 0 16px">${esc(x)}</p><button class="btn ink" id="ibOk">Got it</button>`, sh => sh.querySelector("#ibOk").onclick = closeSheet);
}, true);

// ------------------------------------------------------------------ navigation
const TABS = ["today", "progress", "gym", "league", "nutrition"];
let current = "today";
function go(name) {
  document.querySelectorAll(".screen").forEach(s => s.classList.toggle("on", s.id === name));
  $("nav").classList.toggle("hide", !TABS.includes(name) && name !== "coach");
  $("fab").classList.toggle("hide", !TABS.includes(name));
  document.querySelectorAll(".tab").forEach(t => t.classList.toggle("on", t.dataset.tab === name));
  current = name;
  ({ today: renderToday, progress: renderProgress, coach: renderChat, gym: renderGym, league: renderLeague, nutrition: renderNutrition })[name]?.();
  if (name === "nutrition") document.querySelector(".tabdot")?.remove();
  if (name === "coach") setTimeout(() => { const m = $("msgs"); m.scrollTop = m.scrollHeight; }, 0);
}
document.querySelectorAll(".tab").forEach(t => t.onclick = () => go(t.dataset.tab));
$("fab").onclick = () => go("coach");

// ------------------------------------------------------------------ planning (the coaching loop)
function makeCheckin(f) {
  return { date_index: dayIdx(), time_min: f.time_min, target_region: f.target_region, sleep: f.sleep, energy: f.energy,
    soreness: f.soreness, symptoms: [...f.symptoms] };
}
function chooseFlare(p, c) {
  // flare day: only the gentlest reviewed options, shortest volume, lightest load
  const [t, reasons] = Engine.targetRpe(p, c);
  const cands = Engine.generateCandidates(p, c).filter(k => k.gentle && k.items[0].sets === 2 && k.items[0].rel_intensity <= 0.6);
  if (!cands.length) return Engine.choose(p, c, S.history, S.twin);
  const best = cands.map(cd => { const [mu, sd] = Engine.predict(p, c, cd, S.history, S.twin); return { cd, mu, sd, s: Math.abs(mu + .5 * sd - t) }; }).sort((a, b) => a.s - b.s)[0];
  return { date_index: c.date_index, checkin: c, candidates_considered: cands.length, chosen: best.cd, target_rpe: t,
    predicted_rpe: Math.round(best.mu * 100) / 100, predicted_sd: Math.round(best.sd * 100) / 100,
    reasons: [...reasons, "it's a flare day, so this is gentle movement that still counts"], model_version: "shared-ridge+kalman/v0.1" };
}
async function explainPlan(d) {
  const ctx = Engine.planContext(d, S.lastFb);
  if (API.llm) {
    try { const r = await api("explain", { ctx, lighter: d.target_rpe < baseTarget() }); if (r.text) return [r.text, r.source]; } catch (e) {}
  }
  return [Engine.explain(d, S.lastFb), "template"];
}
const baseTarget = () => ({ strength: 7, hypertrophy: 7.5, general: 6.5 })[S.profile.goal] ?? 7;
async function planFrom(fields, extra = {}) {
  const p = engineProfile(), c = makeCheckin(fields);
  const d = extra.flare ? chooseFlare(p, c) : Engine.choose(p, c, S.history, S.twin);
  if (!d) return null;
  const [msg, src] = await explainPlan(d);
  S.checkin = { day: dayIdx(), ...fields, pain: fields.pain ?? (fields.symptoms.some(s => s === "joint_pain" || s === "cramps") ? 5 : 1),
    sleepH: fields.sleepH ?? null, flare: !!extra.flare, tags: fields.tags || [] };
  S.plan = { id: Date.now(), day: dayIdx(), d, msg, src, status: "planned", fields, flare: !!extra.flare, recT: d.target_rpe, lvl: null };
  { const cd = cycleDayOf(dayIdx()); if (cd && cd <= 7 && fields.pain != null) { S.painLog = S.painLog || {}; (S.painLog[cd] = S.painLog[cd] || []).push(fields.pain); } }
  award("checkin", 5); markActive(); save();
  return S.plan;
}

// ------------------------------------------------------------------ TODAY
function ring(pct, color, track = "#3A3A3A") {
  const r = 50, C = 2 * Math.PI * r;
  return `<svg viewBox="0 0 118 118" width="118" height="118"><circle cx="59" cy="59" r="${r}" fill="none" stroke="${track}" stroke-width="10"/>
  <circle cx="59" cy="59" r="${r}" fill="none" stroke="${color}" stroke-width="10" stroke-linecap="round" stroke-dasharray="${C * pct} ${C}" transform="rotate(-90 59 59)"/></svg>`;
}
function renderToday() {
  const ck = S.checkin && S.checkin.day === dayIdx() ? S.checkin : null;
  const plan = S.plan && S.plan.day === dayIdx() ? S.plan : null;
  const ready = readiness(ck), cyc = cycleInfo(), [ins, insSub] = insight(), lv = level(S.xp);
  const ringHtml = cyc
    ? `${ring(cyc.day / cyc.len, "#E8957C")}<div class="c"><b>${cyc.day}</b><span>${cyc.phase}</span></div>`
    : `${ring((ready ?? 0) / 100, "#9FE0CC")}<div class="c"><b>${ready ?? "–"}</b><span>${ready ? "readiness" : "check in"}</span></div>`;
  const wsd = weekStart(dayIdx());
  const dots = [0, 1, 2, 3, 4, 5, 6].map(i => { const di = wsd + i; return `<i class="${S.active.includes(di) ? "on" : ""} ${di === dayIdx() && !S.active.includes(di) ? "today" : ""}"></i>`; }).join("");
  const eased = plan ? Math.round((1 - plan.d.target_rpe / baseTarget()) * 100) : 0;
  const lastAi = [...S.chat].reverse().find(m => m.role === "ai" && !m.safety);
  const rank = leagueRows().findIndex(r => r.me) + 1;
  $("todayBody").innerHTML = `
  <div class="hero">
    <div class="row" style="justify-content:space-between;align-items:flex-start">
      <div><h1>${greet()}, ${esc(S.profile.name)}</h1><div class="sub">${dateLine()}</div></div>
      <div class="row" style="gap:8px">${ready !== null ? `<span class="pill dark"><i class="dot" style="background:var(--mint)"></i>Ready ${ready}</span>` : `<button class="pill coral" id="hCheck">Check in</button>`}
      <button id="gear" aria-label="Settings" style="color:#B8B4AE">${ICON.gear}</button></div>
    </div>
    <div class="ringwrap"><div class="ring">${ringHtml}</div>
      <div class="insight"><h3>${esc(ins)}</h3><div class="sub" style="margin-top:6px">${cyc ? `Period in about ${cyc.toNext} days · ` : ""}${esc(insSub)}</div>
      <div class="conf"><b>${confidence()}%</b> confident in my predictions for you</div></div></div>
  </div>
  <div class="card">
    <div class="row" style="justify-content:space-between"><div class="eyebrow">Daily check in</div>${ck ? `<span class="muted" style="font-size:12px">${ck.source === "watch" ? "synced from watch" : "done · +5 XP"}</span>` : `<span class="pill butter">+5 XP</span>`}</div>
    <div class="tiles" id="tiles">
      <button class="tile t-blue"><small>Sleep</small><b>${ck ? (ck.sleepH ? ck.sleepH + "h" : ["", "Poor", "Low", "OK", "Good", "Great"][ck.sleep]) : "–"}</b></button>
      <button class="tile t-butter"><small>Energy</small><b>${ck ? ck.energy * 2 + "/10" : "–"}</b></button>
      <button class="tile t-coral"><small>Pain</small><b>${ck ? (ck.pain ?? 0) + "/10" : "–"}</b></button>
    </div>
  </div>
  <div class="card today" id="todayCard">
    <div><div class="eyebrow">Today</div>
    ${plan ? `<h2>${REGION[plan.d.chosen.region]}${plan.flare ? ", gentle" : eased > 0 ? ", steady" : ""}</h2>
      <div class="muted">${plan.d.chosen.duration_min} min · ${plan.d.chosen.items.length} exercises${eased > 0 ? ` · eased ${eased}%` : ""}${plan.status === "done" ? " · done ✓" : ""}</div>`
    : `<h2>No plan yet</h2><div class="muted">Tell your coach how you feel</div>`}</div>
    <button class="play" id="playBtn" aria-label="Start">${plan && plan.status === "done" ? `<svg viewBox="0 0 24 24" fill="none" stroke="#1F1F1F" stroke-width="3" stroke-linecap="round" stroke-linejoin="round" style="fill:none"><path d="M5 12.5l4.5 4.5L19 7.5"/></svg>` : ICON.play}</button>
  </div>
  <div class="grid3" style="margin-bottom:12px">
    <div class="stat"><b>${streakAlive() ? S.streak : 0}</b> <span class="muted">days</span><div class="wk">${dots}</div><small>streak ${ib("streak")}</small></div>
    <button class="stat" style="text-align:left" data-go="progress"><b>Lv ${lv.lv}</b><small>${fmt(S.xp)} / ${fmt(lv.to)} XP</small><div class="bar butter" style="margin-top:6px;height:5px"><i style="width:${lv.pct * 100}%"></i></div></button>
    <button class="stat" style="text-align:left" data-go="league"><b>#${rank}</b><small>in league</small><span class="pill blue" style="margin-top:4px;padding:2px 8px;font-size:10px">Athlete</span></button>
  </div>
  <div class="coachcard">
    <div class="row" style="align-items:flex-start"><div class="ava">AI</div>
      <div style="flex:1"><div class="row" style="justify-content:space-between"><b class="h">Coach</b><span style="font-size:11px;color:#1d6e58">on-device · private</span></div>
      <div style="font-size:14px;margin-top:4px;line-height:1.4">${esc(lastAi ? lastAi.text.slice(0, 130) + (lastAi.text.length > 130 ? "…" : "") : "Tell me how you slept and how much time you have, and I'll build today's session around it.")}</div></div></div>
    <div class="row" style="margin-top:12px;gap:8px"><button class="btn ink sm" id="chatBtn">Chat with coach</button>${plan && plan.status !== "done" && plan.d.chosen.duration_min > 20 ? `<button class="btn ghost sm" id="shorterBtn">Make it shorter</button>` : ""}</div>
  </div>
  `;
  $("tiles").onclick = openCheckin;
  $("hCheck") && ($("hCheck").onclick = openCheckin);
  $("gear").onclick = openSettings;
  $("chatBtn").onclick = () => go("coach");
  $("shorterBtn") && ($("shorterBtn").onclick = () => { go("coach"); shorter(); });
  $("playBtn").onclick = () => plan ? (plan.status === "done" ? go("progress") : startWorkout()) : openCheckin();
  document.querySelectorAll("#todayBody [data-go]").forEach(b => b.onclick = () => go(b.dataset.go));
}

// ------------------------------------------------------------------ check-in sheet
function openSheet(html, bind) {
  $("sheet").innerHTML = `<div class="grab"></div>` + html; $("sheet").classList.add("on"); $("sheetBg").classList.add("on");
  $("sheet").scrollTop = 0; bind && bind($("sheet"));
}
function closeSheet() { $("sheet").classList.remove("on"); $("sheetBg").classList.remove("on"); }
$("sheetBg").onclick = closeSheet;

const TAGS = {
  mood: [["calm", "", "Calm"], ["happy", "", "Happy"], ["energetic", "", "Energetic"], ["irritated", "", "Irritated"], ["anxious", "", "Anxious"], ["sad", "", "Sad"], ["lowenergy", "", "Low energy"]],
  sym: [["fine", "", "Everything is fine"], ["cramps", "", "Cramps"], ["headache", "", "Headache"], ["backache", "", "Backache"], ["joint", "", "Joint pain"], ["fatigue", "", "Fatigue"],
    ["bloating", "", "Bloating"], ["hotflush", "", "Hot flushes"], ["nightsweats", "", "Night sweats"], ["insomnia", "", "Insomnia"], ["tender", "", "Tender breasts"], ["brainfog", "", "Brain fog"]],
  oth: [["travel", "", "Travel"], ["stress", "", "Stress"], ["alcohol", "", "Alcohol"], ["unwell", "", "Feeling unwell"]],
  act: [["none", "", "Didn't exercise"], ["walk", "", "Walking"], ["run", "", "Running"], ["yoga", "", "Yoga"], ["cycle", "", "Cycling"], ["team", "", "Team sports"]],
};
const TAGNAME = Object.fromEntries(Object.values(TAGS).flat().map(([k, e, l]) => [k, l]));
function openCheckin() {
  const prev = S.checkin && S.checkin.day === dayIdx() ? S.checkin : null;
  const f = { sleepH: prev?.sleepH ?? 7, energy: prev?.energy ?? 3, soreness: prev?.soreness ?? 2, pain: prev?.pain ?? 1,
    tags: [...(prev?.tags || [])], time_min: prev?.time_min ?? 45, target_region: prev?.target_region ?? "lower", source: "watch" };
  if (!prev) f.sleepH = 6.5;                                // pre-filled from the watch
  const s5 = (k, labels) => `<div class="scale5" data-k="${k}">${[1, 2, 3, 4, 5].map(v => `<button class="${f[k] === v ? "on" : ""}" data-v="${v}">${labels[v - 1]}</button>`).join("")}</div>`;
  const sec = (title, key, cls) => `<div class="fsec"><h4>${title}</h4><div class="fchips">${TAGS[key].map(([k, e, l]) => `<button class="fchip ${cls} ${f.tags.includes(k) ? "on" : ""}" data-tag="${k}">${e ? `<i>${e}</i>` : ""}${l}</button>`).join("")}</div></div>`;
  const draw = () => {
    const y = $("sheet").scrollTop;
    openSheet(`
    <div class="row" style="justify-content:space-between;margin-bottom:12px"><div><h2 style="font-size:22px">Daily check in</h2><div class="muted">${dateLine()}</div></div><span class="pill butter">+5 XP</span></div>
    <div class="toggle" style="margin-bottom:6px"><div class="row" style="gap:10px"><span class="watch"></span><div><b>Synced with ${esc(S.profile.name || "your")}'s Apple Watch</b><small class="muted" style="display:block;font-size:12px">Sleep ${f.sleepH}h · resting HR 61</small></div></div><button class="plusb" id="sync" aria-label="More Apple Watch data">+</button></div>
    <div class="toggle" style="opacity:.75"><div><b>At-home hormone test ${ib("hormone")}</b></div><span class="pill butter">Coming soon</span></div>
    <div class="fsec"><div class="field"><label>Sleep last night</label><div class="stepper"><button data-s="-0.5">−</button><b>${f.sleepH}h</b><button data-s="0.5">+</button></div></div>
    <div class="field"><label>Energy</label>${s5("energy", ["Empty", "Low", "OK", "Good", "Great"])}</div>
    <div class="field"><label>Muscle soreness</label>${s5("soreness", ["None", "Mild", "Some", "Sore", "Very"])}</div>
    <div class="field" style="margin:0"><label>Pain today: <span id="pv">${f.pain}</span>/10</label><input type="range" min="0" max="10" value="${f.pain}" id="pain">
      ${f.pain >= 6 ? `<div class="tip" style="margin-top:10px">Flare day: I'll swap in gentle moves. It still counts toward your streak.</div>` : ""}</div></div>
    ${sec("Mood", "mood", "mood")}${sec("Symptoms", "sym", "sym")}${sec("Other", "oth", "oth")}${sec("Activity so far today", "act", "act")}
    ${f.tags.includes("unwell") ? `<div class="tip" style="margin-bottom:12px">Feeling unwell? Resting is a good choice too. If you train, I'll keep it gentle.</div>` : ""}
    <div class="fsec"><div class="field"><label>How long can you train today?</label><div class="chips" data-k="time_min">${[20, 30, 45, 60].map(v => `<button class="chip ${f.time_min === v ? "on" : ""}" data-v="${v}">${v} min</button>`).join("")}</div></div>
    <div class="field" style="margin:0"><label>What do you want to train?</label><div class="chips" data-k="target_region">${[["lower", "Legs & glutes"], ["upper", "Upper body"], ["full", "Full body"]].map(([v, l]) => `<button class="chip ${f.target_region === v ? "on" : ""}" data-v="${v}">${l}</button>`).join("")}</div></div></div>
    <button class="btn coral" id="build">Build today's session</button>`, sh => {
      sh.querySelector("#sync").onclick = () => toast("More Apple Watch data (HRV, steps) coming soon");
      sh.querySelectorAll("[data-s]").forEach(b => b.onclick = () => { f.sleepH = clamp(f.sleepH + +b.dataset.s, 3, 11); draw(); });
      sh.querySelectorAll("[data-k]").forEach(g => g.onclick = e => {
        const b = e.target.closest("button"); if (!b) return; const v = b.dataset.v; f[g.dataset.k] = isNaN(+v) ? v : +v; draw();
      });
      sh.querySelectorAll("[data-tag]").forEach(b => b.onclick = () => {
        const k = b.dataset.tag;
        if (f.tags.includes(k)) f.tags = f.tags.filter(x => x !== k);
        else {
          if (k === "fine") f.tags = f.tags.filter(x => !TAGS.sym.some(t => t[0] === x));
          else if (TAGS.sym.some(t => t[0] === k)) f.tags = f.tags.filter(x => x !== "fine");
          if (k === "none") f.tags = f.tags.filter(x => !TAGS.act.some(t => t[0] === x));
          else if (TAGS.act.some(t => t[0] === k)) f.tags = f.tags.filter(x => x !== "none");
          f.tags.push(k);
        }
        draw();
      });
      const pr = sh.querySelector("#pain");
      pr.oninput = () => { sh.querySelector("#pv").textContent = pr.value; };
      pr.onchange = () => { f.pain = +pr.value; draw(); };
      sh.querySelector("#build").onclick = async () => {
        const T = k => f.tags.includes(k);
        // map what she logged onto the engine's check-in
        const symptoms = new Set();
        if (T("cramps")) symptoms.add("cramps");
        if (T("headache")) symptoms.add("headache");
        if (T("joint") || T("backache")) symptoms.add("joint_pain");
        if (T("bloating")) symptoms.add("bloating");
        if (T("hotflush") || T("nightsweats")) symptoms.add("hot_flush");
        if (f.pain >= 6 && !symptoms.has("joint_pain") && !symptoms.has("cramps")) symptoms.add("joint_pain");
        let sleep = sleepScore(f.sleepH); if (T("insomnia") || T("nightsweats")) sleep = Math.min(sleep, 2);
        let energy = f.energy;
        if (T("fatigue") || T("lowenergy") || T("brainfog") || T("alcohol") || T("unwell")) energy = Math.max(1, energy - 1);
        if (T("energetic") && energy < 5) energy += 1;
        let soreness = f.soreness; if (T("run") || T("cycle") || T("team")) soreness = Math.min(5, soreness + 1);
        const fields = { time_min: f.time_min, target_region: f.target_region, sleep, energy, soreness, symptoms: [...symptoms],
          pain: f.pain, sleepH: f.sleepH, source: f.source, tags: [...f.tags] };
        closeSheet(); go("coach");
        const tagTxt = f.tags.filter(t => t !== "fine" && t !== "none").map(t => TAGNAME[t].toLowerCase());
        pushMsg({ role: "me", text: `Checked in: ${f.sleepH}h sleep, energy ${f.energy * 2}/10, pain ${f.pain}/10${tagTxt.length ? ", " + tagTxt.join(", ") : ""}. ${f.time_min} min, ${REGION[f.target_region].toLowerCase()}.` });
        await planAndReply(fields, { flare: f.pain >= 6 || T("unwell") });
      };
    });
    $("sheet").scrollTop = y;
  };
  draw();
}

// ------------------------------------------------------------------ COACH chat
const QUESTION = /\?\s*$|^(what|why|how|can|is|should|do|does|will|when|who|are)\b/i;
const SAFETY = "I'm sorry you're dealing with that. I can't safely plan training around it, so please check in with a GP or physio first (or call emergency services if it's sudden or severe). When you've been cleared, I'll be here to build sessions around what they recommend.";
const FAQ = [
  [/rpe|effort|how hard/i, "RPE is how hard a session feels on a 0-10 scale: 0 is resting, 5 is hard but comfortable, 10 is your absolute max. After each session you rate it, and I use the gap between my prediction and your rating to learn how training feels for you."],
  [/rest|day off|recover/i, "Rest days are part of training, and they keep your streak alive. Two or three lifting days a week with recovery in between is a great rhythm."],
  [/period|cycle|cramp/i, "You can train at any point in your cycle. I don't plan by phase: I adapt to how you actually feel each day. If cramps or pain are high, use check in and I'll swap in gentler moves."],
];
function renderModelPill() {
  const line = $("syncLine"); if (!line) return;
  line.style.display = "none";
}
function pushMsg(m) { S.chat.push(m); if (S.chat.length > 80) S.chat = S.chat.slice(-80); save(); renderChat(); }
function planDiff(d) {
  // what the programme would prescribe on a neutral day vs what she gets today
  const c = d.checkin, p = engineProfile();
  const base = Engine.choose(p, { ...c, sleep: 3, energy: 3, soreness: 2, symptoms: [] }, S.history, S.twin);
  if (!base) return { lines: [], base: null };
  const lines = [], a = base.chosen.items, b = d.chosen.items;
  if (a[0].sets !== b[0].sets) lines.push(`Sets ${a[0].sets} → ${b[0].sets}`);
  if (a[0].rel_intensity !== b[0].rel_intensity) lines.push(`Load ${["light", "moderate", "heavy"][a[0].rel_intensity <= .6 ? 0 : a[0].rel_intensity <= .7 ? 1 : 2]} → ${["light", "moderate", "heavy"][b[0].rel_intensity <= .6 ? 0 : b[0].rel_intensity <= .7 ? 1 : 2]}`);
  for (let i = 0; i < Math.max(a.length, b.length); i++) {
    const x = a[i] && BY[a[i].exercise_id].name, y = b[i] && BY[b[i].exercise_id].name;
    if (x && y && x !== y) lines.push(`${x} → ${y}`); else if (x && !y) lines.push(`− ${x}`); else if (!x && y) lines.push(`+ ${y}`);
  }
  if (Math.abs(base.target_rpe - d.target_rpe) >= 0.25) lines.push(`Target effort ${base.target_rpe} → ${d.target_rpe}`);
  return { lines, base };
}
// intensity scale 1-10: 7 = her usual plan, 5 = recommended on an eased day; each step outside that = 0.5 effort
function intensityStops(plan) {
  const c = plan.d.checkin, p = engineProfile(), rec = plan.recT ?? plan.d.target_rpe;
  const usual = Engine.targetRpe(p, { ...c, sleep: 3, energy: 3, soreness: 2, symptoms: [] })[0];
  const recL = usual > rec + 0.1 ? 5 : 7;   // 7 = usual plan; an eased day is recommended at 5
  const r4 = v => Math.round(Math.max(3, Math.min(9.5, v)) * 4) / 4;
  const t = L => L === recL ? rec : L === 7 ? usual : L < recL ? r4(rec - (recL - L) * 0.5) : L < 7 ? r4(rec + (usual - rec) * (L - recL) / (7 - recL)) : r4(usual + (L - 7) * 0.5);
  return { recL, t, label: L => L === recL && L !== 7 ? "Recommended" : L === 7 ? (recL === 7 ? "Recommended · usual plan" : "Usual plan") : L < recL ? "Easier" : "Harder" };
}
function rechoose(plan, t) {
  const p = engineProfile(), c = plan.d.checkin, cands = Engine.generateCandidates(p, c);
  const best = cands.map(cd => { const [mu, sd] = Engine.predict(p, c, cd, S.history, S.twin); const cau = mu + 0.5 * sd;
    return { cd, mu, sd, s: Math.abs(cau - t) + 0.5 * Math.max(0, cau - t) - 0.01 * Engine.hardSets(cd) }; }).sort((a, b) => a.s - b.s)[0];
  if (!best) return;
  Object.assign(plan.d, { chosen: best.cd, target_rpe: t, predicted_rpe: Math.round(best.mu * 100) / 100, predicted_sd: Math.round(best.sd * 100) / 100 });
}
// keep the card short: exercise swaps/additions are summarised in one chip so the intensity bar stays in view
function compactDiff(lines) {
  const sw = lines.filter(l => / → /.test(l) && !/^(Sets|Load|Target)/.test(l)).length, add = lines.filter(l => /^\+ /.test(l)).length, rm = lines.filter(l => /^− /.test(l)).length;
  const keep = lines.filter(l => /^(Sets|Load|Target)/.test(l)), ex = [];
  if (sw) ex.push(`${sw} exercise${sw > 1 ? "s" : ""} swapped`); if (add) ex.push(`${add} added`); if (rm) ex.push(`${rm} removed`);
  return ex.length ? [...keep.filter(l => !/^Target/.test(l)), ex.join(", "), ...keep.filter(l => /^Target/.test(l))] : keep;
}
function planCardHtml(plan, live) {
  const d = plan.d, c = d.chosen;
  const diff = planDiff(d), pp = periodPain(d.checkin.date_index), wk = Math.floor(dayIdx() / 7) % 4 + 1;
  const ex = c.items.map(i => `<div class="ex"><b><i class="dot"></i>${esc(BY[i.exercise_id].name)}</b><span>${i.sets} × ${i.reps}</span></div>`).join("");
  const eased = Math.round((1 - d.target_rpe / baseTarget()) * 100);
  return `<div class="plancard fade">
    <div class="eyebrow mint">Today's plan${plan.flare ? " · flare day" : ""}</div>
    <h3>${REGION[c.region]}${eased > 0 ? ", gentle" : ""}</h3>
    <div class="muted">${c.duration_min} min · ${c.items.length} exercises${eased > 0 ? ` · ${eased}% lighter target` : ""}</div>
    ${ex}
    <div class="adj"><div class="row" style="justify-content:space-between"><b>${diff.lines.length ? "Adjusted from your plan" : "Matches your plan"}</b><span class="muted" style="font-size:11px">Programme: week ${wk} · ${REGION[c.region]} A</span></div>
      ${pp ? `<span class="pill" style="background:${periodBg(pp.v).bg};color:${periodBg(pp.v).fg};margin-top:6px">Period day ${pp.cd} · ${PAINWORD(pp.v)}</span>` : ""}
      ${diff.lines.length ? `<div class="adjl">${compactDiff(diff.lines).map(l => `<span>${esc(l)}</span>`).join("")}</div>` : `<div class="muted" style="font-size:12px;margin-top:4px">You're good to go: no changes needed today.</div>`}</div>
    ${live ? (() => { const st = intensityStops(plan), v = plan.lvl ?? st.recL;
      return `<div class="intens"><div class="row" style="justify-content:space-between"><b style="font-size:13px">Intensity <span style="color:var(--coral)">${v}</span>/10</b><span class="muted" style="font-size:12px">${st.label(v)} · effort ${st.t(v)}/10</span></div>
      <input type="range" min="1" max="10" step="1" value="${v}" data-int aria-label="Session intensity 1 to 10">
      <div class="nums">${[1,2,3,4,5,6,7,8,9,10].map(i => `<span class="${i === v ? "on" : ""}">${i}</span>`).join("")}</div>
      <div class="nums lab">${[1,2,3,4,5,6,7,8,9,10].map(i => `<span>${i === st.recL ? "Recom&shy;mended" : i === 7 ? "Usual" : ""}</span>`).join("")}</div></div>`; })() : ""}
    <div class="effort">Predicted effort for you <b>${Math.round(d.predicted_rpe)} / 10</b></div>
    <div class="why"><b>Why:</b> ${esc(d.reasons.length ? d.reasons.join("; ") : "you're good to go today; I matched the session to your usual effort")}.${S.lastFb ? ` Last time you rated ${Math.round(S.lastFb[1])} vs my ${Math.round(S.lastFb[0])}.` : ""}</div>
    ${live ? `<div class="actions"><button class="btn ink sm" data-a="start">Start session</button><button class="chip" data-a="shorter">Make it shorter</button><button class="chip" data-a="swap">Swap an exercise</button></div>` :
      plan.status === "done" ? `<div class="muted" style="margin-top:8px">Done ✓</div>` : ""}
  </div>`;
}
function renderChat() {
  const box = $("msgs"); if (!box) return;
  if (!S.chat.length) S.chat.push({ role: "ai", text: `Hi ${S.profile.name}! Tell me how you slept, how much time you have and what you'd like to train. I'll build today's session around how you feel.`, src: "app" });
  box.innerHTML = S.chat.map(m => {
    if (m.role === "plan") { const live = S.plan && S.plan.id === m.id && S.plan.status === "planned"; const pl = live || (S.plan && S.plan.id === m.id) ? S.plan : m.snap; return pl ? planCardHtml(pl, live) : ""; }
    return `<div class="msg ${m.role} ${m.safety ? "safety" : ""}">${esc(m.text)}${m.role === "ai" && m.src && m.src !== "app" ? `<span class="src">${m.src === "ero-local-model" ? "ERO model · local" : m.src === "template" ? "rules engine" : esc(m.src)}</span>` : ""}</div>`;
  }).join("") + (busy ? `<div class="typing"><i></i><i></i><i></i></div>` : "");
  box.scrollTop = box.scrollHeight;
  box.querySelectorAll("[data-a]").forEach(b => b.onclick = () => ({ start: startWorkout, shorter, swap: openSwap })[b.dataset.a]());
  box.querySelectorAll("[data-int]").forEach(r => r.onchange = () => {
    const st = intensityStops(S.plan), i = +r.value; S.plan.recT = S.plan.recT ?? S.plan.d.target_rpe;
    rechoose(S.plan, st.t(i)); S.plan.lvl = i; save(); const y = box.scrollTop; renderChat(); box.scrollTop = y; });
  const qs = S.plan && S.plan.day === dayIdx() && S.plan.status === "planned"
    ? ["Start session", "Make it shorter", "My knee hurts when I squat", "What is RPE?"]
    : ["30 mins, slept badly, legs", "45 min upper body, feeling great", "On my period, cramps, 20 min", "What is RPE?"];
  $("quick").innerHTML = qs.map(q => `<button class="chip">${esc(q)}</button>`).join("");
  $("quick").querySelectorAll("button").forEach(b => b.onclick = () => {
    if (b.textContent === "Start session") return startWorkout();
    if (b.textContent === "Make it shorter") return shorter();
    send(b.textContent);
  });
}
let busy = false;
$("chatForm").onsubmit = e => { e.preventDefault(); const v = $("chatIn").value.trim(); if (v) { $("chatIn").value = ""; send(v); } };

async function parseText(text) {
  if (API.ok) { try { const r = await api("parse", { text }); return [r.fields, r.source]; } catch (e) {} }
  return [Engine.parseOffline(text), "offline"];
}
async function planAndReply(fields, extra = {}) {
  busy = true; renderChat();
  try {
    const plan = await planFrom(fields, extra);
    busy = false;
    if (!plan) { pushMsg({ role: "ai", text: "That's not quite enough time for a full session. Could you do 20 minutes or more?", src: "app" }); return; }
    S.chat.push({ role: "ai", text: plan.msg, src: plan.src });
    pushMsg({ role: "plan", id: plan.id, snap: plan });
  } finally { busy = false; renderChat(); }
}
async function send(text) {
  pushMsg({ role: "me", text });
  busy = true; renderChat();
  let fields, src;
  try { [fields, src] = await parseText(text); } catch (e) { fields = Engine.parseOffline(text); src = "offline"; }
  const live = S.plan && S.plan.day === dayIdx() && S.plan.status === "planned";
  const off = Engine.parseOffline(text);
  if (off.refuse) fields.refuse = true;                       // hard red flags always win
  // pain mentioned while a plan is live -> swap to joint-friendly moves (keep her time and focus)
  if (!off.refuse && live && (fields.symptoms.includes("joint_pain") || off.symptoms.includes("joint_pain"))) {
    busy = false;
    const f = { ...S.plan.fields, symptoms: [...new Set([...(S.plan.fields.symptoms || []), "joint_pain"])] };
    S.chat.push({ role: "ai", text: "Thanks for telling me. I've swapped in knee-friendly moves. If it's a sharp pain, or it's still there in a few days, please see a GP or physio.", src: "app" });
    return planAndReply(f);
  }
  if (fields.refuse) { busy = false; return pushMsg({ role: "ai", text: SAFETY, src: "safety rule", safety: true }); }
  // a question with no time/focus in it is a question, even if the model read it as a check-in
  const isQuestion = QUESTION.test(text) && off.needs_clarification;
  if (fields.needs_clarification || isQuestion) {
    if (isQuestion || QUESTION.test(text)) {
      let reply = null, rs = "app";
      if (API.llm) { try { const r = await api("chat", { text }); reply = r.text; rs = r.source; } catch (e) {} }
      if (!reply) { const hit = FAQ.find(([re]) => re.test(text)); reply = hit ? hit[1] : "I can plan and adapt sessions any time. For open questions I need the ERO model connected, which isn't reachable right now."; }
      busy = false; return pushMsg({ role: "ai", text: reply, src: rs });
    }
    busy = false;
    return pushMsg({ role: "ai", text: "How much time do you have today, and what would you like to train: legs, upper body or full body?", src: "app" });
  }
  await planAndReply(fields);
}
async function shorter() {
  if (!S.plan) return;
  const f = { ...S.plan.fields, time_min: Math.max(15, S.plan.d.chosen.duration_min - 10) };
  pushMsg({ role: "me", text: `Make it shorter (${f.time_min} min)` });
  await planAndReply(f, { flare: S.plan.flare });
}
function openSwap() {
  const pl = S.plan, allowed = Engine.allowedExercises(engineProfile(), pl.d.checkin);
  openSheet(`<h2 style="font-size:22px;margin-bottom:14px">Swap an exercise ${ib("swap")}</h2>
    ${pl.d.chosen.items.map((it, i) => {
      const e = BY[it.exercise_id]; const alts = Engine.LIB.filter(x => x.pattern === e.pattern && x.id !== e.id && allowed.has(x.id) && !pl.d.chosen.items.some(y => y.exercise_id === x.id));
      return `<div class="card" style="padding:12px"><b>${esc(e.name)}</b><div class="chips" style="margin-top:8px">${alts.length ? alts.map(a => `<button class="chip" data-i="${i}" data-x="${a.id}">${esc(a.name)}</button>`).join("") : `<span class="muted">No alternative for this one</span>`}</div></div>`;
    }).join("")}`, sh => sh.querySelectorAll("[data-x]").forEach(b => b.onclick = () => {
      const i = +b.dataset.i, old = BY[pl.d.chosen.items[i].exercise_id].name;
      pl.d.chosen.items[i] = { ...pl.d.chosen.items[i], exercise_id: b.dataset.x };
      const [mu, sd] = Engine.predict(engineProfile(), pl.d.checkin, pl.d.chosen, S.history, S.twin);
      pl.d.predicted_rpe = Math.round(mu * 100) / 100; pl.d.predicted_sd = Math.round(sd * 100) / 100;
      S.chat.push({ role: "ai", text: `Swapped ${old} for ${BY[b.dataset.x].name}. Predicted effort is now about ${Math.round(mu)}/10.`, src: "app" });
      save(); closeSheet(); renderChat();
    }));
}

// ------------------------------------------------------------------ WORKOUT
const CUES = { bw_squat: "Sit back like there's a chair, chest proud", box_squat: "Touch the bench lightly, drive up through your heels",
  goblet_squat: "Hold the weight at your chest, knees track over toes", leg_press: "Push through your whole foot, don't lock your knees",
  back_squat: "Brace before you descend, hips and chest rise together", glute_bridge: "Squeeze your glutes at the top, ribs down",
  hamstring_curl: "Slow on the way back, feel the hamstrings", db_rdl: "Push your hips back, keep the weights close to your legs",
  hip_thrust: "Chin tucked, squeeze your glutes, keep your back flat", deadlift: "Squeeze your glutes, keep your back flat",
  step_up: "Drive through the front heel, control the way down", split_squat: "Back knee drops straight down, front shin stays tall",
  incline_pushup: "Body in one line, lower your chest to the bar", db_bench: "Shoulder blades back, press up and slightly in",
  bench_press: "Feet planted, bar to mid-chest, press up", db_ohp: "Ribs down, press straight overhead", lat_pulldown: "Pull elbows down to your pockets",
  cable_row: "Tall spine, squeeze shoulder blades together", db_row: "Pull the weight to your hip, not your chest", band_pullapart: "Arms long, open the band wide",
  dead_bug: "Lower back stays pressed into the floor", plank: "Squeeze glutes, push the floor away", farmer_carry: "Tall posture, small steady steps" };
const MUSCLE = { squat: "Quads & glutes", hinge: "Glutes & hamstrings", lunge: "Legs, one side at a time", push: "Chest, shoulders & triceps", pull: "Back & biceps", core: "Deep core", carry: "Grip & core" };
function poseSvg(pattern, phase) {
  const P = { // stick figure keypoints [head, neck, hip, knee, foot, hand]
    squat: [[[120, 60], [120, 78], [118, 130], [150, 160], [140, 205], [150, 95]], [[128, 92], [124, 108], [100, 150], [146, 160], [140, 205], [162, 118]]],
    hinge: [[[120, 60], [120, 78], [120, 132], [124, 170], [122, 205], [122, 135]], [[160, 98], [146, 104], [112, 136], [122, 170], [122, 205], [148, 165]]],
    lunge: [[[120, 58], [120, 76], [120, 130], [150, 160], [152, 205], [112, 125]], [[120, 72], [120, 90], [118, 146], [154, 170], [154, 205], [110, 140]]],
    push: [[[70, 120], [86, 126], [150, 150], [180, 165], [205, 178], [92, 180]], [[78, 140], [92, 144], [150, 158], [180, 168], [205, 178], [92, 180]]],
    pull: [[[120, 70], [120, 88], [120, 140], [150, 150], [150, 200], [140, 40]], [[120, 70], [120, 88], [120, 140], [150, 150], [150, 200], [138, 84]]],
    core: [[[70, 160], [88, 160], [140, 160], [150, 120], [185, 118], [100, 110]], [[70, 160], [88, 160], [140, 160], [165, 150], [200, 158], [100, 110]]],
    carry: [[[120, 56], [120, 74], [120, 128], [126, 166], [118, 205], [140, 132]], [[122, 56], [122, 74], [122, 128], [114, 166], [126, 205], [142, 132]]],
  }[pattern] || [];
  const k = P[phase % 2]; if (!k) return "";
  const [h, n, hip, kn, ft, hd] = k;
  const L = (a, b, c = "#1F1F1F", w = 7) => `<line x1="${a[0]}" y1="${a[1]}" x2="${b[0]}" y2="${b[1]}" stroke="${c}" stroke-width="${w}" stroke-linecap="round"/>`;
  return `<svg viewBox="0 0 240 230" width="240" height="230" style="transition:all .6s">
    <line x1="20" y1="208" x2="220" y2="208" stroke="#D9D4CD" stroke-width="3"/>
    ${L(n, hip, "#E8957C", 9)}${L(hip, kn)}${L(kn, ft)}${L(n, hd)}
    <circle cx="${h[0]}" cy="${h[1]}" r="13" fill="#1F1F1F"/>${pattern === "carry" || pattern === "hinge" || pattern === "squat" ? `<rect x="${hd[0] - 8}" y="${hd[1] - 6}" width="16" height="12" rx="3" fill="#3FAF8F"/>` : ""}</svg>`;
}
let W = null;
const KG_STEP = { dumbbell: 1, barbell: 2.5, machine: 2.5, cable: 2.5 };
const KG_BASE = { dumbbell: [4, 6, 8], barbell: [15, 25, 35], machine: [15, 25, 35], cable: [10, 15, 20] };
function startKg(ex, it) {
  if (ex.equipment === "bodyweight") return null;
  const last = (S.lifts || {})[ex.id]; if (last && last.kg) return last.kg;
  const st = KG_STEP[ex.equipment], base = KG_BASE[ex.equipment][S.profile.experience] * it.rel_intensity / 0.7;
  return Math.max(st, Math.round(base / st) * st);
}
function startWorkout() {
  if (!S.plan) return openCheckin();
  S.plan.status = "started"; S.lifts = S.lifts || {}; S.pbs = S.pbs || {}; save();
  W = { i: 0, set: 1, rest: 0, paused: false, elapsed: 0, phase: 0, log: {}, pbs: [], pbFlash: null };
  primeSet(); go("workout"); renderWorkout(); tick();
}
function primeSet() {
  const it = S.plan.d.chosen.items[W.i], ex = BY[it.exercise_id], prev = (W.log[ex.id] || []).slice(-1)[0];
  W.kg = prev ? prev.kg : startKg(ex, it); W.reps = prev ? prev.reps : it.reps;
}
function tick() {
  clearInterval(W._t);
  W._t = setInterval(() => {
    if (!W || current !== "workout") return clearInterval(W && W._t);
    if (!W.paused) { W.elapsed++; W.phase++; if (W.rest > 0) { W.rest--; if (W.rest === 0) toast("Rest done. Next set!"); } }
    renderWorkout(true);
  }, 1000);
}
function renderWorkout(soft) {
  const items = S.plan.d.chosen.items, it = items[W.i], e = BY[it.exercise_id];
  const load = it.rel_intensity <= 0.6 ? "light" : it.rel_intensity <= 0.7 ? "moderate" : "heavy";
  const mm = String(Math.floor(W.elapsed / 60)).padStart(2, "0") + ":" + String(W.elapsed % 60).padStart(2, "0");
  if (soft && $("wclock")) {
    $("wclock").textContent = mm; $("pose").innerHTML = poseSvg(e.pattern, Math.floor(W.phase / 2));
    $("restbox").classList.toggle("on", W.rest > 0); $("restn").textContent = W.rest; return;
  }
  const last = (S.lifts || {})[e.id], bw = e.equipment === "bodyweight";
  const lastTxt = last ? (bw ? `${last.reps} reps` : `${last.kg} kg × ${last.reps}`) : "First time";
  const isLast = W.i === items.length - 1 && W.set === it.sets;
  const upnext = items.slice(W.i + 1);
  $("workout").innerHTML = `
  <div class="wtop2"><button id="wx" aria-label="Exit">${ICON.back}</button><div style="text-align:center"><b>${REGION[S.plan.d.chosen.region]}${S.plan.flare ? " · flare day" : ""}</b><div class="muted" id="wclock">${mm}</div></div><button id="wpause" class="wicon">${W.paused ? "▶" : "❚❚"}</button></div>
  <div class="wscroll">
  <div class="stage2 video" id="vid"><span class="pill dark tag">Form video · Coach Maya</span><span class="pill grey tag" style="left:auto;right:12px">${esc(MUSCLE[e.pattern] || "")}</span>
    <div id="pose" style="${W.vidOn ? "" : "visibility:hidden"}">${poseSvg(e.pattern, 0)}</div>
    ${W.vidOn ? "" : `<div class="vload" id="vplay" role="button" aria-label="Form video loading"><i class="spin"></i><b>Loading form video…</b><small>${esc(e.name)} · real coach demo</small></div>`}
    <div class="vbar"><i style="width:${W.vidOn ? (W.phase % 45) / 45 * 100 : 0}%"></i></div><span class="vtime">0:${String(W.vidOn ? W.phase % 45 : 0).padStart(2, "0")} / 0:45</span>
    ${W.pbFlash ? `<div class="pbcard pop"><div><span class="newtag">NEW PB</span><b>${W.pbFlash.kg} KG</b><small>${esc(W.pbFlash.name)}</small></div><div style="text-align:right">🏆<small>${W.pbFlash.reps} REPS</small></div></div>` : ""}
    <div class="rest ${W.rest > 0 ? "on" : ""}" id="restbox"><div class="eyebrow mint">Rest</div><div class="big" id="restn">${W.rest}</div><button class="btn ghost sm" id="skipRest" style="color:#fff;border-color:#555">Skip rest</button></div></div>
  <div style="text-align:center;margin-top:14px"><h2 style="font-size:22px">${esc(e.name)}</h2><div class="muted" style="font-weight:600;letter-spacing:.04em">${it.sets} SETS · ${load.toUpperCase()} LOAD</div></div>
  <div class="setcard">
    <div class="settabs">${Array.from({ length: it.sets }, (_, k) => `<span class="${k + 1 < W.set ? "done" : k + 1 === W.set ? "cur" : ""}">${k + 1 < W.set ? "✓" : k + 1}</span>`).join("")}</div>
    <div class="entries">
      <div><small>LAST ENTRY</small><div class="ebox ro">${lastTxt}</div></div>
      <div><small>THIS SET</small><div class="ebox">${bw ? "" : `<button data-kg="-1">−</button><b>${W.kg} kg</b><button data-kg="1">+</button><span class="x">×</span>`}<button data-r="-1">−</button><b>${W.reps}</b><button data-r="1">+</button></div></div>
    </div>
    <div class="cue2">“${esc(CUES[e.id] || "Move with control")}”</div>
  </div>
  <div class="wbtns2"><button class="btn coral" id="wnext">${isLast ? "Finish session" : "Next"}</button></div>
  ${upnext.length ? `<div class="upnext"><div class="eyebrow grey">Up next</div>${upnext.map(x => `<div class="unrow"><span class="unic">${BY[x.exercise_id].pattern === "core" ? "◎" : "▲"}</span><b>${esc(BY[x.exercise_id].name)}</b><span class="muted">${x.sets} × ${x.reps}</span></div>`).join("")}</div>` : ""}
  </div>`;
  $("wx").onclick = () => { if (confirm("Leave the session? Progress on this session won't be saved.")) { clearInterval(W._t); S.plan.status = "planned"; save(); go("today"); } };
  $("wpause").onclick = () => { W.paused = !W.paused; renderWorkout(); };
  $("vplay") && ($("vplay").onclick = () => { W.vidOn = true; renderWorkout(); });
  $("skipRest").onclick = () => { W.rest = 0; renderWorkout(); };
  $("workout").querySelectorAll("[data-kg]").forEach(b => b.onclick = () => { const st = KG_STEP[e.equipment] || 1; W.kg = Math.max(st, Math.round((W.kg + st * +b.dataset.kg) * 10) / 10); renderWorkout(); });
  $("workout").querySelectorAll("[data-r]").forEach(b => b.onclick = () => { W.reps = clamp(W.reps + +b.dataset.r, 1, 30); renderWorkout(); });
  $("wnext").onclick = () => {
    (W.log[e.id] = W.log[e.id] || []).push({ kg: W.kg, reps: W.reps });
    W.pbFlash = null;
    if (!bw && W.kg && W.kg > (S.pbs[e.id] || 0) && last) { W.pbFlash = { kg: W.kg, reps: W.reps, name: e.name }; W.pbs.push({ name: e.name, kg: W.kg }); }
    if (!bw && W.kg) S.pbs[e.id] = Math.max(S.pbs[e.id] || 0, W.kg);
    S.lifts[e.id] = { kg: W.kg, reps: W.reps };
    if (W.set < it.sets) { W.set++; W.rest = it.rel_intensity <= 0.6 ? 60 : 90; }
    else if (W.i < items.length - 1) { W.i++; W.set = 1; W.rest = 60; primeSet(); }
    else { clearInterval(W._t); save(); return openRate(); }
    save(); renderWorkout();
  };
}

// ------------------------------------------------------------------ RATE
let R = null;
const RPE_LABEL = ["Rest", "Very easy", "Easy", "Moderate", "Somewhat hard", "Hard", "Hard+", "Very hard", "Very hard+", "Near max", "Max effort"];
function openRate() {
  R = { rpe: null, liked: [] }; go("rate"); renderRate();
}
function renderRate() {
  const items = S.plan.d.chosen.items;
  $("rateBody").innerHTML = `
  <div class="eyebrow">Workout done</div><h1 style="font-size:28px;margin-bottom:16px">How hard did that feel?</h1>
  <div class="card"><div class="rpe">${Array.from({ length: 11 }, (_, v) => `<button class="${R.rpe === v ? "on" : ""}" data-v="${v}">${v}</button>`).join("")}</div>
    <div class="row" style="justify-content:space-between;margin-top:8px;font-size:12px;color:var(--grey)"><span>Easy</span><span>Max effort</span></div>
    <div class="rpelabel">${R.rpe === null ? "Tap a number. Be honest: there's no right answer." : `<b style="color:var(--ink)">${R.rpe} · ${RPE_LABEL[R.rpe]}</b>`}</div></div>
  <div class="card"><div class="sec-title" style="margin-top:0">Which exercises did you enjoy?</div>
    <div class="chips">${items.map(i => `<button class="chip ${R.liked.includes(i.exercise_id) ? "on" : ""}" data-l="${i.exercise_id}">${esc(BY[i.exercise_id].name)}${R.liked.includes(i.exercise_id) ? " ♥" : ""}</button>`).join("")}</div></div>
  <div class="coachcard row" style="align-items:center"><div class="ava">AI</div><div style="font-size:14px;flex:1"><b>I predicted ~${Math.round(S.plan.d.predicted_rpe)}/10</b></div>${ib("rate")}</div>
  <button class="btn ink" id="saveRate" ${R.rpe === null ? 'style="opacity:.4"' : ""}>Save and claim ${S.quests[dayIdx()]?.session ? 5 : 45} XP</button>`;
  $("rateBody").querySelectorAll("[data-v]").forEach(b => b.onclick = () => { R.rpe = +b.dataset.v; renderRate(); });
  $("rateBody").querySelectorAll("[data-l]").forEach(b => b.onclick = () => { const x = b.dataset.l; R.liked = R.liked.includes(x) ? R.liked.filter(y => y !== x) : [...R.liked, x]; renderRate(); });
  $("saveRate").onclick = () => { if (R.rpe === null) return toast("Pick a number from 0 to 10 first"); finishSession(); };
}
function finishSession() {
  const pl = S.plan, d = pl.d, p = engineProfile(), c = d.checkin, rpe = R.rpe;
  const before = Engine.predict(p, c, d.chosen, S.history, S.twin)[0];
  const sdBefore = Math.sqrt(S.twin.P[0][0]);
  Engine.observe(p, c, d.chosen, S.history, S.twin, rpe);          // Kalman update of the digital twin
  const after = Engine.predict(p, c, d.chosen, S.history, S.twin)[0];
  Engine.historyUpdate(S.history, c.date_index, rpe, d.chosen.duration_min);
  S.lastFb = [d.predicted_rpe, rpe];
  S.sessions.push({ day: dayIdx(), region: d.chosen.region, dur: d.chosen.duration_min, pred: d.predicted_rpe, sd: d.predicted_sd, rpe, liked: R.liked });
  pl.status = "done";
  const xpS = award("session", 40), xpR = award("rated" + S.sessions.length, 5);
  markActive();
  const newBadges = [];
  const give = b => { if (!S.badges.includes(b)) { S.badges.push(b); newBadges.push(b); } };
  if (S.streak >= 13) give("Steady Streak");
  if (S.sessions.length >= 3) give("Twin trained");
  if (new Date(now()).getHours() < 9) give("Early bird");
  if (pl.flare) give("Flare-day hero");
  S.cashStep += 1; let reward = null;
  if (S.cashStep >= 3) { S.cashStep = 0; reward = REWARDS[S.rewards.length % REWARDS.length]; S.rewards.push(reward); }
  save();
  renderCelebrate({ rpe, pred: d.predicted_rpe, delta: after - before, sdBefore, sdAfter: Math.sqrt(S.twin.P[0][0]), xp: [xpS, 0, xpR], newBadges, reward, pbs: (W && W.pbs) || [] });
}

// ------------------------------------------------------------------ CELEBRATE
function renderCelebrate(o) {
  go("celebrate");
  const lv = level(S.xp);
  const gap = o.rpe - o.pred;
  let learned;
  if (Math.abs(gap) < 0.75) learned = `Spot on: you rated ${o.rpe}, I predicted ${Math.round(o.pred)}. I'm now ${Math.round((1 - o.sdAfter / o.sdBefore) * 100) || 1}% more certain about you.`;
  else if (gap > 0) learned = `It felt harder than I predicted (${o.rpe} vs ${Math.round(o.pred)}). ${o.delta > 0.15 ? `Your twin now expects sessions like this to feel about ${o.delta.toFixed(1)} points harder, so your next one will be a little gentler.` : "I'll watch for this next time."}`;
  else learned = `It felt easier than I predicted (${o.rpe} vs ${Math.round(o.pred)}). ${o.delta < -0.15 ? `There's room to progress, so I'll nudge your next session up.` : "If that happens again I'll step things up."}`;
  const wsd = weekStart(dayIdx());
  const dots = "MTWTFSS".split("").map((l, i) => `<div style="text-align:center"><i style="display:block;width:16px;height:16px;border-radius:50%;background:${S.active.includes(wsd + i) ? "var(--coral)" : "#3A3A3A"}"></i><small style="font-size:9px;color:#B8B4AE">${l}</small></div>`).join("");
  $("celebrateBody").innerHTML = `
  <div class="eyebrow mint" style="margin-top:6px">Session saved</div><h1 style="font-size:28px">Nice work, ${esc(S.profile.name)}</h1>
  <div class="xp pop">+${o.xp[0] + o.xp[2] || 5} XP</div>
  <div class="xpbreak"><span class="pill dark">Workout +${o.xp[0]}</span><span class="pill dark">Rated effort +${o.xp[2]}</span></div>
  <div class="card" style="background:#2A2A2A;color:#fff"><div class="row" style="justify-content:space-between"><b class="h" style="font-size:18px">Lv ${lv.lv} <span style="font-size:12px;color:#B8B4AE;font-weight:500">${lv.name}</span></b><span style="font-size:12px;color:#B8B4AE">${fmt(S.xp)} / ${fmt(lv.to)} XP</span></div>
    <div class="bar butter" style="margin-top:10px;background:#3A3A3A"><i style="width:${lv.pct * 100}%"></i></div></div>
  <div class="card" style="background:#2A2A2A;color:#fff"><div class="row" style="justify-content:space-between"><div><b class="h" style="font-size:24px;color:var(--coral)">${S.streak}</b> <span>day streak</span></div><div class="row" style="gap:5px">${dots}</div></div></div>
  ${o.newBadges.map(b => `<div class="badgecard pop"><div class="medal">${b === "Steady Streak" ? "2W" : b.split(" ").map(w => w[0]).join("")}</div><div><div class="eyebrow" style="color:var(--butter)">Badge unlocked</div><b class="h" style="font-size:17px">${esc(b)}</b><div style="font-size:12px;color:#B8B4AE">${BADGES.find(x => x[0] === b)?.[2] || ""}</div></div></div>`).join("")}
  ${o.pbs && o.pbs.length ? `<div class="badgecard pop" style="border-color:var(--mint)"><div class="medal" style="background:var(--mint)">PB</div><div><div class="eyebrow mint">New personal best${o.pbs.length > 1 ? "s" : ""}</div><b class="h" style="font-size:16px">${o.pbs.map(x => esc(x.name) + " " + x.kg + " kg").join(" · ")}</b></div></div>` : ""}
  <div class="learned"><div class="ava">AI</div><div style="font-size:14px;line-height:1.4"><b>Your coach learned something</b><br>${esc(learned)}</div></div>
  <div class="cash">${o.reward ? `<div><div class="eyebrow" style="color:#8a6420;margin-bottom:2px">Reward unlocked</div><b style="font-size:18px">${esc(o.reward[0])}</b><div style="font-size:12px">${esc(o.reward[1])}</div></div><span style="font-size:30px">${o.reward[2]}</span>` :
    `<div><div class="eyebrow" style="color:#8a6420;margin-bottom:2px">Partner rewards</div><b style="font-size:16px">${3 - S.cashStep} more workout${3 - S.cashStep === 1 ? "" : "s"}</b><div style="font-size:12px">to unlock ${esc(REWARDS[S.rewards.length % REWARDS.length][0].toLowerCase())}</div></div><span style="font-size:30px">${REWARDS[S.rewards.length % REWARDS.length][2]}</span>`}</div>
  <button class="btn" style="color:var(--mint);margin-bottom:8px;height:40px" id="share">Share with your league ›</button>
  <button class="btn coral" id="backToday">Back to today</button>`;
  $("backToday").onclick = () => go("today");
  $("share").onclick = () => toast("Shared with your league 🎉");
}

// ------------------------------------------------------------------ PROGRESS
const REWARDS = [["15% off at Lululemon", "Use code in the Lululemon app (partner offer)", ""], ["Free coffee", "At our partner cafés near campus", ""], ["20% off a class pass", "Partner studios: yoga, pilates, spin", ""]];
const BADGES = [["First week", "1W", "Seven days with Rythmic"], ["Steady Streak", "2W", "Two weeks of check-ins, rest days included"], ["Twin trained", "TT", "3 rated sessions: your plans are personal now"],
  ["Early bird", "6am", "A session before 9am"], ["Flare-day hero", "FD", "Showed up gently on a hard day"], ["Comeback", "CB", "Back after a break"]];
let PR = { ex: 0 };
function renderProgress() {
  const lv = level(S.xp), q = S.quests[dayIdx()] || {}, ws = weekSessions(), sm = Engine.twinSummary(S.twin);
  const today = S.plan && S.plan.day === dayIdx() ? S.plan : null;
  const quests = [["Check in with your coach", 5, q.checkin], ["Finish today's session", 40, q.session], ["Rate how hard it felt", 5, today && today.status === "done"]];
  const sess = S.sessions.slice(-10);
  let chart = `<div class="muted" style="padding:16px 0;text-align:center">Rate your first session to see how your twin learns.</div>`;
  if (sess.length) {
    const W = 320, H = 130, x = i => 20 + (sess.length === 1 ? (W - 40) / 2 : i * (W - 40) / (sess.length - 1)), y = v => H - 14 - v / 10 * (H - 28);
    const band = sess.map((s, i) => `${x(i)},${y(Math.min(10, s.pred + s.sd))}`).join(" ") + " " + sess.map((s, i) => `${x(i)},${y(Math.max(0, s.pred - s.sd))}`).reverse().join(" ");
    chart = `<svg viewBox="0 0 ${W} ${H}" width="100%">
      ${[0, 5, 10].map(v => `<line x1="14" x2="${W - 6}" y1="${y(v)}" y2="${y(v)}" stroke="#ECE9E5"/><text x="0" y="${y(v) + 4}" font-size="10" fill="#B8B4AE">${v}</text>`).join("")}
      <polygon points="${band}" fill="#CDEFE5"/><text x="${W - 4}" y="${H - 1}" font-size="9" fill="#B8B4AE" text-anchor="end">sessions →</text>
      <polyline points="${sess.map((s, i) => `${x(i)},${y(s.pred)}`).join(" ")}" fill="none" stroke="#3FAF8F" stroke-width="2" stroke-dasharray="5 4"/>
      <polyline points="${sess.map((s, i) => `${x(i)},${y(s.rpe)}`).join(" ")}" fill="none" stroke="#1F1F1F" stroke-width="2"/>
      ${sess.map((s, i) => `<circle cx="${x(i)}" cy="${y(s.pred)}" r="4" fill="#fff" stroke="#3FAF8F" stroke-width="2"/>`).join("")}${sess.map((s, i) => `<circle cx="${x(i)}" cy="${y(s.rpe)}" r="5" fill="#1F1F1F" stroke="#fff" stroke-width="2"/>`).join("")}</svg>
      <div class="row" style="gap:14px;font-size:12px;color:var(--grey)"><span><b style="color:var(--ink)">●</b> effort you felt (0–10)</span><span style="color:var(--mint3)">- - my prediction ± uncertainty</span></div>`;
  }
  // ---- strength progress: combined strength score (estimated 1-rep max from weight AND reps), cycle-aware
  const exList = [BY.hip_thrust, ...((today && today.d.chosen.items.map(i => BY[i.exercise_id]).filter(x => x.equipment !== "bodyweight" && x.id !== "hip_thrust")) || [BY.goblet_squat, BY.db_rdl])].slice(0, 5);
  PR.ex = Math.min(PR.ex, exList.length - 1);
  const exS = exList[PR.ex], bw = exS.equipment === "bodyweight";
  const today0 = dayIdx(), pts = [];
  const GROW = i => 1 + 0.6 * (1 - Math.exp(-i / 7));   // newbie gains: fast at first, then levelling off
  const days = []; for (let k = 54; k >= 1; k -= 2.5) days.push(Math.round(today0 - k));
  const realL = (S.lifts || {})[exS.id];   // anchor the demo history to what she actually lifts now
  const base = bw ? 0 : realL && realL.kg ? realL.kg / GROW(days.length) : (({ dumbbell: 8, barbell: 30, machine: 30, cable: 15 })[exS.equipment] || 20);
  days.forEach((di, i) => { const pp = periodPain(di), dip = pp ? pp.v : (i % 7 === 4 ? 0.5 : 0);
    const reps = bw ? 10 + Math.round(6 * (1 - Math.exp(-i / 7))) - Math.round(dip * 3) : 8 + (i % 3) - Math.round(dip * 2);
    const kg = bw ? 0 : Math.round((base * GROW(i) - dip * base * 0.12) / 1.25) * 1.25;
    pts.push({ di, kg, reps, eased: dip > 0, score: bw ? reps : kg * (1 + reps / 30) }); });
  const real = (S.lifts || {})[exS.id];
  if (real) pts.push({ di: today0, kg: real.kg || 0, reps: real.reps, eased: false, real: true, score: bw ? real.reps : (real.kg || 0) * (1 + real.reps / 30) });
  const last = pts[pts.length - 1], first = pts[0];
  // expected trend: fitted on normal days only, so the dashed line shows where she'd be without the cycle dips
  // curved fit a + b·(1 − e^(−t/τ)): quick early gains, slower later (least squares on normal days)
  const TAU = 17.5, f0 = di => 1 - Math.exp(-(di - pts[0].di) / TAU);
  const nrm = pts.filter(p => !p.eased), n = nrm.length, mx = nrm.reduce((a, p) => a + f0(p.di), 0) / n, my = nrm.reduce((a, p) => a + p.score, 0) / n;
  const slope = nrm.reduce((a, p) => a + (f0(p.di) - mx) * (p.score - my), 0) / (nrm.reduce((a, p) => a + (f0(p.di) - mx) ** 2, 0) || 1), fit = di => my + slope * (f0(di) - mx);
  const TW = 330, TH = 140, d0 = today0 - 56, kx = di => 30 + (di - d0) / 56 * (TW - 38);
  const lo = Math.min(...pts.map(p => p.score)) * 0.94, hi = Math.max(...pts.map(p => Math.max(p.score, fit(p.di)))) * 1.04, ky = v => TH - 22 - (v - lo) / (hi - lo) * (TH - 32);
  let bands = ""; for (let di = d0; di <= today0; di++) { const pp = periodPain(di); if (pp) bands += `<rect x="${kx(di) - 2.5}" y="4" width="${(TW - 38) / 56 + 0.5}" height="${TH - 26}" fill="${periodBg(pp.v * 0.6).bg}" opacity=".8"/>`; }
  const unit = bw ? "reps" : "kg";
  const strengthCard = `<div class="card">
    <div class="srch"><svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="#6B6966" stroke-width="2.2" stroke-linecap="round"><circle cx="11" cy="11" r="7"/><path d="M20 20l-4-4"/></svg><input placeholder="Search all exercises" aria-label="Search all exercises"></div>
    <div class="row" style="justify-content:space-between;margin-top:12px"><div class="eyebrow" style="margin:0">Strength progress</div><span class="row" style="gap:6px"><span class="muted" style="font-size:12px">last 8 weeks</span>${ib("strength")}</span></div>
    <b class="h" style="font-size:18px">${esc(exS.name)}</b>
    <div class="grid3" style="grid-template-columns:1.3fr 1fr 1fr;margin:10px 0">
      <div class="stat" style="background:var(--ink);color:#fff"><b>${bw ? last.reps : last.kg}<span style="font-size:13px"> ${bw ? "reps" : "kg"}</span></b>${bw ? "" : `<b style="font-size:16px"> × ${last.reps} reps</b>`}<small style="color:#B8B4AE">last best set</small></div>
      <div class="stat" style="background:var(--mint2)"><b>${Math.round(last.score)}</b><small>strength score ${bw ? "" : "(est. 1RM kg)"}</small></div>
      <div class="stat" style="background:var(--mint2)"><b>${last.score >= first.score ? "+" : ""}${Math.round((last.score / first.score - 1) * 100)}%</b><small>in 8 weeks</small></div></div>
    <svg viewBox="0 0 ${TW} ${TH}" width="100%">${bands}
      ${[lo * 1.03, (lo + hi) / 2, hi * 0.97].map(v => `<line x1="28" x2="${TW - 4}" y1="${ky(v)}" y2="${ky(v)}" stroke="#ECE9E5"/><text x="0" y="${ky(v) + 4}" font-size="9" fill="#B8B4AE">${Math.round(v)}</text>`).join("")}
      <polyline points="${Array.from({ length: 41 }, (_, k) => { const di = first.di + (last.di - first.di) * k / 40; return `${kx(di)},${ky(fit(di))}`; }).join(" ")}" fill="none" stroke="#3FAF8F" stroke-width="2" stroke-dasharray="5 4"/>
      <polyline points="${pts.map(p => `${kx(p.di)},${ky(p.score)}`).join(" ")}" fill="none" stroke="#1F1F1F" stroke-width="2"/>
      ${pts.map(p => p.eased ? `<circle cx="${kx(p.di)}" cy="${ky(p.score)}" r="4.5" fill="#fff" stroke="#C0533A" stroke-width="2"/>` : `<circle cx="${kx(p.di)}" cy="${ky(p.score)}" r="4" fill="${p.real ? "#3FAF8F" : "#1F1F1F"}"/>`).join("")}
      <text x="30" y="${TH - 6}" font-size="9" fill="#B8B4AE">8 weeks ago</text><text x="${TW - 4}" y="${TH - 6}" font-size="9" fill="#B8B4AE" text-anchor="end">today</text></svg>
    <div class="legend" style="margin:6px 0 0;flex-wrap:wrap;gap:10px"><span><i style="background:#1F1F1F"></i>strength score</span><span><i style="background:#fff;border:2px solid #C0533A;width:7px;height:7px"></i>plan eased</span><span><i style="background:#3FAF8F;height:3px;border-radius:0"></i>expected trend</span>${S.profile.shareCycle ? `<span><i style="background:${periodBg(.5).bg}"></i>period</span>` : ""}</div>
    <div class="pdots">${exList.map((x, i) => `<button data-ex="${i}" class="${i === PR.ex ? "on" : ""}" aria-label="${esc(x.name)}"></button>`).join("")}</div>
  </div>`;
  const sens = [["overall_offset", "Sessions feel", "easier", "harder", 1.5], ["sleep_sensitivity", "Effect of poor sleep", "less", "more", 0.6], ["symptom_sensitivity", "Effect of symptoms", "less", "more", 0.6], ["load_sensitivity", "Recent training load", "less", "more", 0.3]];
  setTimeout(() => $("progressBody").querySelectorAll("[data-ex]").forEach(b => b.onclick = () => { PR.ex = +b.dataset.ex; renderProgress(); }), 0);
  $("progressBody").innerHTML = `
  <div class="eyebrow">Progress</div><h1 style="font-size:28px;margin-bottom:14px">Your journey</h1>
  <div class="lvl"><div class="lvring"><small>Lv</small><b>${lv.lv}</b></div><div style="flex:1"><b class="h" style="font-size:19px">${lv.name}</b>
    <div style="font-size:12px;color:#B8B4AE">${fmt(S.xp)} XP · ${fmt(lv.to - S.xp)} to Lv ${lv.lv + 1}${lv.next ? ": " + lv.next : ""}</div>
    <div class="bar butter" style="margin-top:10px;background:#3A3A3A"><i style="width:${lv.pct * 100}%"></i></div></div></div>
  <div class="card"><div class="row" style="justify-content:space-between"><div class="eyebrow">Daily quests</div><span class="muted" style="font-size:12px">resets at midnight</span></div>
    ${quests.map(([t, x, on]) => `<div class="quest"><span class="qc ${on ? "on" : ""}">${on ? ICON.check : ""}</span>${t}<span class="xpv">+${x} XP</span></div>`).join("")}
    <div class="row" style="justify-content:space-between;margin-top:10px;font-size:13px"><b>Weekly goal</b><span class="muted">${Math.min(ws, 3)} of 3 sessions</span></div>
    <div class="bar" style="margin-top:6px"><i style="width:${Math.min(1, ws / 3) * 100}%"></i></div></div>
  ${strengthCard}
  <div class="card"><div class="row" style="justify-content:space-between"><div class="eyebrow mint">Your digital twin</div><span class="row" style="gap:6px"><span class="pill mint">${confidence()}% confident</span>${ib("twin")}</span></div>
    ${chart}
    <div class="sec-title" style="margin-top:14px">What I've learned about you</div>
    ${sens.map(([k, l, lo, hi, span]) => { const [m, sd] = sm[k]; const pos = clamp(50 + m / span * 50, 4, 96), w = clamp(sd / span * 50 * 2, 6, 92);
      return `<div class="sens"><span>${l}<br><small class="muted">${lo} ↔ ${hi}</small></span><div class="scale"><i style="left:${clamp(pos - w / 2, 0, 100 - w)}%;width:${w}%"></i><b style="left:${pos}%"></b></div></div>`; }).join("")}</div>
  <div class="card"><div class="row" style="justify-content:space-between"><div class="eyebrow">Badges</div><span class="muted" style="font-size:12px">${S.badges.length} of ${BADGES.length}</span></div>
    <div class="badges" style="margin-top:8px">${BADGES.map(([n, ab], i) => { const on = S.badges.includes(n), col = ["var(--coral2)", "var(--butter)", "var(--mint)", "var(--blue)", "var(--coral3)", "var(--mint2)"][i];
      return `<div class="bdg ${on ? "" : "off"}"><i style="${on ? `background:${col}` : ""}">${on ? ab : "?"}</i>${n}</div>`; }).join("")}</div></div>
`;
}

// ------------------------------------------------------------------ LEAGUE
const PEERS = [["Jess L", "JL", 1240, "var(--blue)"], ["Priya K", "PK", 960, "var(--mint2)"], ["Rosie B", "RB", 910, "var(--coral3)"], ["Mei T", "MT", 870, "var(--butter2)"], ["Hannah O", "HO", 805, "var(--blue2)"]];
function leagueRows() {
  return [...PEERS.map(([n, a, x, c]) => ({ n, a, x, c })), { n: "You", a: (S.profile.name || "Y").slice(0, 2).toUpperCase(), x: S.weeklyXp, c: "var(--ink)", me: true }].sort((a, b) => b.x - a.x);
}
let LG = { view: "leagues", sel: "public", kudos: {} };
const FEED = [
  { n: "Lily W", a: "LW", c: "var(--mint2)", t: "Lower body, steady", min: 34, eff: 7, when: "2h ago", pb: "Hip thrust 40 kg", k: 6 },
  { n: "Sara H", a: "SH", c: "var(--coral2)", t: "Flare-day mobility", min: 20, eff: 4, when: "5h ago", note: "Showed up on a hard day 💪", k: 9 },
  { n: "Jess L", a: "JL", c: "var(--blue)", t: "Upper body", min: 45, eff: 8, when: "Yesterday", pb: "Lat pulldown 35 kg", k: 4 },
  { n: "Zara K", a: "ZK", c: "var(--butter2)", t: "Full body", min: 30, eff: 6, when: "Yesterday", note: "13-day streak 🔥", k: 3 },
];
function renderLeague() {
  const d = new Date(now()), left = (7 - ((d.getDay() + 6) % 7)) % 7 || 7;
  const me = { n: "You", a: (S.profile.name || "Y").slice(0, 2).toUpperCase(), x: S.weeklyXp, c: "var(--ink)", me: true };
  const row = (r, i) => `<div class="lrow ${r.me ? "me" : ""}"><span class="n">${r.pending ? "–" : i + 1}</span><span class="av" style="background:${r.c};color:${r.me ? "#fff" : "var(--ink)"}">${esc(r.a)}</span>${esc(r.n)}${r.pending ? `<span class="pill grey" style="margin-left:6px;padding:2px 8px">invited</span>` : ""}<span class="x">${r.pending ? "" : fmt(r.x) + " XP"}</span></div>`;
  let body;
  if (LG.view === "feed") {
    const mine = S.sessions.slice(-1).map(x => ({ n: "You", a: me.a, c: "var(--ink)", t: `${REGION[x.region]} session`, min: x.dur, eff: x.rpe, when: "Today", me: true, k: 0 }));
    body = [...mine, ...FEED].map((f, i) => { const on = !!LG.kudos[f.n + i];
      return `<div class="feed"><div class="top"><span class="av" style="background:${f.c};color:${f.me ? "#fff" : "var(--ink)"}">${esc(f.a)}</span><div style="flex:1"><b>${esc(f.n)}</b><div class="muted" style="font-size:12px">${f.when}</div></div>${f.pb ? `<span class="pill mint">🏆 PB</span>` : ""}</div>
        <div style="font-family:var(--head);font-weight:700;font-size:16px;margin-top:10px">${esc(f.t)}</div>
        <div class="stats"><span>Time<b>${f.min} min</b></span><span>Effort<b>${f.eff}/10</b></span>${f.pb ? `<span>New PB<b>${esc(f.pb)}</b></span>` : ""}</div>
        ${f.note ? `<div style="font-size:13px;margin-bottom:10px">${esc(f.note)}</div>` : ""}
        <div class="acts"><button data-k="${esc(f.n + i)}" class="${on ? "on" : ""}">👏 ${f.k + (on ? 1 : 0)}</button><button>💬 Comment</button></div></div>`; }).join("");
  } else {
    const chips = `<div class="lgchips"><button data-s="public" class="${LG.sel === "public" ? "on" : ""}">Ethos Gym · local</button>${S.privateLeagues.map((L, i) => `<button data-s="${i}" class="${LG.sel === String(i) ? "on" : ""}">${esc(L.name)}</button>`).join("")}<button data-s="new" class="${LG.sel === "new" ? "on" : ""}">＋ New league</button></div>`;
    let inner;
    if (LG.sel === "public") {
      inner = `<div class="tiers"><span class="chip" style="background:var(--mint2)">New</span><span class="chip" style="background:var(--butter)">Experienced</span><span class="chip" style="background:var(--blue);outline:2px solid var(--ink)">Athlete</span><span class="chip" style="background:var(--coral2)">Bodybuilder</span></div>
      <div class="card" style="padding:6px">${leagueRows().map(row).join("")}</div>
      <div class="buddy"><div class="eyebrow mint">Workout buddy match</div>
      <div class="row" style="margin:10px 0"><span class="lrow" style="padding:0"><span class="av" style="background:var(--coral2);color:var(--ink);width:44px;height:44px">SH</span></span><div><b class="h" style="font-size:17px">Sara H</b><div style="font-size:12px;color:#B8B4AE">Same gym · similar goals · free at 18:30</div></div></div>
      <button class="btn mint" id="invite">Invite to train together</button></div>`;
    } else if (LG.sel === "new") {
      inner = `<div class="card"><b class="h">Create a private league</b><div class="muted" style="margin:4px 0 10px">Just you and your friends. Invite them with a link.</div>
        <input class="text-in" id="lgName" placeholder="e.g. Girls who lift" maxlength="30"><button class="btn coral" id="lgMake" style="margin-top:10px">Create league</button></div>`;
    } else {
      const L = S.privateLeagues[+LG.sel];
      const rows = [...L.members.filter(m => !m.pending), me].sort((a, b) => b.x - a.x).concat(L.members.filter(m => m.pending));
      inner = `<div class="card"><div class="row" style="justify-content:space-between"><div><b class="h" style="font-size:19px">${esc(L.name)}</b><div class="muted">Private · code ${esc(L.code)}</div></div><span class="pill blue">${rows.length} members</span></div>
        <div style="margin-top:8px">${rows.map(row).join("")}</div><button class="btn ink sm" id="lgInv" style="margin-top:10px">Invite friends</button></div>`;
    }
    body = chips + inner;
  }
  $("leagueBody").innerHTML = `
  <div class="row" style="justify-content:space-between;align-items:flex-end;margin-bottom:10px"><h1 style="font-size:28px">${LG.view === "feed" ? "Friends" : "Weekly league"}</h1><span class="muted">${LG.view === "feed" ? "activity" : `Ends in ${left} day${left === 1 ? "" : "s"}`}</span></div>
  <div class="seg" style="margin-bottom:12px"><button data-v="leagues" class="${LG.view === "leagues" ? "on" : ""}">Leagues</button><button data-v="feed" class="${LG.view === "feed" ? "on" : ""}">Feed</button></div>
  ${body}`;
  $("leagueBody").querySelectorAll(".seg [data-v]").forEach(b => b.onclick = () => { LG.view = b.dataset.v; renderLeague(); });
  $("leagueBody").querySelectorAll("[data-s]").forEach(b => b.onclick = () => { LG.sel = b.dataset.s; renderLeague(); });
  $("leagueBody").querySelectorAll(".acts [data-k]").forEach(b => b.onclick = () => { LG.kudos[b.dataset.k] = !LG.kudos[b.dataset.k]; renderLeague(); });
  $("invite") && ($("invite").onclick = () => toast("Invite sent to Sara"));
  $("lgMake") && ($("lgMake").onclick = () => {
    const name = $("lgName").value.trim() || "My private league";
    const code = Math.random().toString(36).slice(2, 7).toUpperCase();
    S.privateLeagues.push({ name, code, members: [{ n: "Lily W", a: "LW", x: Math.round(S.weeklyXp * 0.7), c: "var(--mint2)" }, { n: "Zara K", a: "ZK", x: 0, c: "var(--butter2)", pending: true }] });
    LG.sel = String(S.privateLeagues.length - 1); save(); renderLeague(); toast(`"${name}" created`);
  });
  $("lgInv") && ($("lgInv").onclick = async () => {
    const L = S.privateLeagues[+LG.sel], text = `Join my private league "${L.name}" on Rythmic! Code: ${L.code}`;
    try { if (navigator.share) { await navigator.share({ title: "Rythmic league", text }); return; } } catch (e) { return; }
    try { await navigator.clipboard.writeText(text); toast("Invite copied, paste it to your friends"); } catch (e) { toast(`Share code ${L.code} with your friends`); }
  });
}

// ------------------------------------------------------------------ WORKOUT tab: Apple-style calendar that fits training into her day
let CAL = { view: "day", sel: null };
const pad2 = n => String(n).padStart(2, "0");
const hm = h => `${pad2(Math.floor(h))}:${pad2(Math.round((h % 1) * 60))}`;
// training days: 3 a week (Mon / Wed / Sat). A day with high expected period pain is shifted to the next
// calmer day that week; at most 2 sessions land inside a period, and those are gentle ones.
const HIGH_PAIN = 0.5;
function gymWeek(ws) {
  const out = new Set();
  for (const wd of [0, 2, 5]) {
    let di = ws + wd;
    for (let k = 0; k < 3 && periodPain(di) && periodPain(di).v > HIGH_PAIN; k++) di++;
    if (di >= ws + 7 || (periodPain(di) && periodPain(di).v > HIGH_PAIN) || out.has(di)) continue;
    out.add(di);
  }
  return out;
}
// demo tweaks for the user-journey screens (Ben): sessions moved a day later, one dropped before the fun run
const ymd = di => { const d = dateOf(di); return `${d.getFullYear()}-${pad2(d.getMonth() + 1)}-${pad2(d.getDate())}`; };
const MOVED = { "2026-12-07": "2026-12-08", "2026-12-09": "2026-12-10" }, DROPPED = ["2026-12-26"];
const FUN = { "2026-12-27": { s: 9, e: 10.5, t: "Fun run · 5K", sub: "Hyde Park, with Lily" } };
function gymDay(di) {
  const k = ymd(di);
  if (MOVED[k] || DROPPED.includes(k)) return false;
  if (Object.values(MOVED).includes(k)) return true;
  if (!gymWeek(weekStart(di)).has(di)) return false;
  const pp = periodPain(di); if (!pp) return true;
  let n = 0; for (let d = di - pp.cd + 1; d < di; d++) if (gymWeek(weekStart(d)).has(d)) n++;   // earlier sessions this period
  return n < 2;
}
const missed = di => di % 11 === 0;   // demo: the odd skipped session
function rolling30() {
  const today = dayIdx(); let done = 0, plan = 0;
  for (let di = today - 30; di < today; di++) if (gymDay(di)) { plan++; if (!missed(di)) done++; }
  const pl = S.plan && S.plan.day === today; return [done + (pl && S.plan.status === "done" ? 1 : 0), plan + (pl ? 1 : 0)];
}
function eventsFor(di) {
  const d = dateOf(di), wd = (d.getDay() + 6) % 7, ev = [];   // wd: 0 = Monday
  if (wd < 5) ev.push({ s: 9, e: 9.5, t: "Team stand-up", k: "other" });
  if (wd === 0 || wd === 2) ev.push({ s: 11, e: 12.5, t: "Lecture", sub: "Dyson building", k: "other" });
  if (wd === 1 || wd === 3) ev.push({ s: 13, e: 14, t: "Client call", sub: "Teams", k: "other" });
  if (wd === 4) ev.push({ s: 15, e: 16, t: "Group project", sub: "Library", k: "other" });
  if (wd === 5) ev.push({ s: 11, e: 12.5, t: "Brunch with Lily", k: "other" }, { s: 15, e: 16, t: "Groceries", k: "other" });
  if (wd === 3 || wd === 5) ev.push({ s: 20, e: 21.5, t: "Dinner with Lily", k: "other" });
  if (wd === 6) ev.push({ s: 17, e: 18, t: "Call home", k: "other" });
  const today = dayIdx(), pl = S.plan && S.plan.day === di ? S.plan : null;
  const gymS = wd >= 5 ? 10 : 18.5;
  if (FUN[ymd(di)]) ev.push({ ...FUN[ymd(di)], k: "fun" });
  const pp = periodPain(di), soft = pp ? " · gentle" : "";
  if (pl) ev.push({ s: gymS, e: gymS + (pl.d.chosen.duration_min + 10) / 60, t: `Gym · ${REGION[pl.d.chosen.region]}${soft}${pl.status === "done" ? " ✓" : ""}`, sub: `${pl.d.chosen.items.length} exercises · effort ~${Math.round(pl.d.predicted_rpe)}/10${pp ? " · matched to lighter pain" : ""}`, k: "gym" });
  else if (di < today && gymDay(di) && !missed(di)) ev.push({ s: gymS, e: gymS + (pp ? 0.5 : 0.75), t: `Gym session${soft} ✓`, sub: pp ? `Period day ${pp.cd} · lighter load` : "", k: "gym" });
  else if (di > today && gymDay(di)) ev.push({ s: gymS, e: gymS + (pp ? 0.5 : 0.75), t: pp ? "Suggested: gentle session" : "Suggested: gym", sub: pp ? `Period day ${pp.cd} · ${PAINWORD(pp.v)}` : "Free slot, gym is quiet", k: "gym", sugg: true });
  return ev.sort((a, b) => a.s - b.s);
}
function dots(di) {                                       // one dot per event, in time order (max 4)
  return `<span class="cdots">${eventsFor(di).slice(0, 4).map(e => `<i style="background:${e.k === "gym" ? "#34C759" : e.k === "fun" ? "#007AFF" : "#FF3B30"}"></i>`).join("")}</span>`; }
function periodStyle(di, sel) {                            // band behind period days, darker = more pain expected
  const pp = periodPain(di); if (!pp) return "";
  const { bg, fg } = periodBg(pp.v), prev = periodPain(di - 1), next = periodPain(di + 1);
  const r = `${prev ? 0 : 14}px ${next ? 0 : 14}px ${next ? 0 : 14}px ${prev ? 0 : 14}px`;
  return ` style="background:${bg};color:${fg};border-radius:${r}" data-pp="1"`;
}
function renderGym() {
  const today = dayIdx(); if (CAL.sel === null) CAL.sel = today;
  const sd = dateOf(CAL.sel), pl = S.plan && S.plan.day === today ? S.plan : null;
  const month = sd.toLocaleDateString("en-GB", { month: "long" }), year = sd.getFullYear();
  let body;
  if (CAL.view === "day") {
    const ws = weekStart(CAL.sel);
    const strip = "MTWTFSS".split("").map((l, i) => { const di = ws + i, dd = dateOf(di);
      return `<button data-d="${di}" class="${di === CAL.sel ? "sel" : ""} ${di === today ? "today" : ""}"${periodStyle(di)}><small>${l}</small><b>${dd.getDate()}</b>${dots(di)}</button>`; }).join("");
    const H0 = 7, H1 = 23, PX = 46;
    const hours = Array.from({ length: H1 - H0 }, (_, i) => `<div class="hour"><span>${pad2(H0 + i)}:00</span></div>`).join("");
    const evs = eventsFor(CAL.sel).map(e => `<div class="ev ${e.k} ${e.sugg ? "sugg" : ""}" style="top:${(e.s - H0) * PX + 1}px;height:${Math.max(22, (e.e - e.s) * PX - 2)}px"><b>${esc(e.t)}</b><small>${hm(e.s)}–${hm(e.e)}${e.sub ? " · " + esc(e.sub) : ""}</small></div>`).join("");
    const nd = new Date(now()), nh = nd.getHours() + nd.getMinutes() / 60;
    const nowl = CAL.sel === today && nh >= H0 && nh < H1 ? `<div class="nowline" style="top:${(nh - H0) * PX}px"></div>` : "";
    body = `<div class="wstrip">${strip}</div>
      <div class="row" style="justify-content:space-between;margin:0 4px 8px"><b style="font-size:14px">${sd.toLocaleDateString("en-GB", { weekday: "long", day: "numeric", month: "long" })}</b>${(() => { const pp = periodPain(CAL.sel); if (!pp) return ""; const c = periodBg(pp.v); return `<span class="pill" style="background:${c.bg};color:${c.fg}">Period day ${pp.cd} · ${PAINWORD(pp.v)}</span>`; })()}</div>
      <div class="dayview" id="dayview">${hours}${evs}${nowl}</div>`;
  } else {
    const first = new Date(year, sd.getMonth(), 1), lead = (first.getDay() + 6) % 7, days = new Date(year, sd.getMonth() + 1, 0).getDate();
    const firstIdx = CAL.sel - (sd.getDate() - 1);
    const cells = Array.from({ length: lead }, () => `<button class="dim"><b>.</b></button>`).join("") +
      Array.from({ length: days }, (_, i) => { const di = firstIdx + i; return `<button data-d="${di}" class="${di === today ? "today" : ""}"${periodStyle(di)}><b>${i + 1}</b>${dots(di)}</button>`; }).join("");
    const roll = rolling30();   // rolling 30-day total
    const gymDays = Array.from({ length: days }, (_, i) => firstIdx + i).filter(di => eventsFor(di).some(e => e.k === "gym" && !e.sugg)).length;
    body = `<div class="mgrid">${"MTWTFSS".split("").map(l => `<small>${l}</small>`).join("")}${cells}</div>
      <div class="card row" style="justify-content:space-between"><div><b class="h" style="font-size:22px;color:#1E7B37">${roll[0]}/${roll[1]}</b> <span class="muted">workouts done, last 30 days</span></div><span class="pill mint">on track</span></div>`;
  }
  const stations = pl ? pl.d.chosen.items.map(i => BY[i.exercise_id].name) : null;
  $("gymBody").innerHTML = `
  <div class="calhead"><div><div class="eyebrow">Workout</div><h1>${month} <span>${year}</span></h1></div>
    <div class="seg" style="width:140px"><button data-v="day" class="${CAL.view === "day" ? "on" : ""}">Day</button><button data-v="month" class="${CAL.view === "month" ? "on" : ""}">Month</button></div></div>
  <div class="legend"><span><i style="background:#34C759"></i>Gym</span><span><i style="background:#FF3B30"></i>Other plans</span><span><i style="background:#007AFF"></i>Events</span><span style="margin-left:auto">Apple Calendar · demo</span></div>
  ${S.profile.shareCycle && S.profile.periodStart ? `<div class="legend" style="align-items:center"><span>Period</span><span class="pgrad"></span><span>darker = more pain expected</span></div>` : `<div class="legend"><span>Turn on cycle sharing in settings to see your period here</span></div>`}
  ${body}
  ${pl ? `<div class="card"><b class="h">Today: ${REGION[pl.d.chosen.region]}</b>
    <div class="route" style="margin-top:10px">${stations.map((s, i) => `<span class="pill grey"><b style="color:var(--ink)">${i + 1}</b> ${esc(s)}</span>`).join("")}</div>
    <div class="row" style="gap:8px;margin-top:12px">${pl.status !== "done" ? `<button class="btn coral sm" id="gStart">Start session</button>` : `<span class="pill mint">Done ✓</span>`}<button class="btn ghost sm" id="cal">Add to calendar</button></div></div>`
    : `<button class="btn ink" id="gCheck">Check in to plan today's session</button>`}`;
  $("gymBody").querySelectorAll(".seg button").forEach(b => b.onclick = () => { CAL.view = b.dataset.v; renderGym(); });
  $("gymBody").querySelectorAll("[data-d]").forEach(b => b.onclick = () => { CAL.sel = +b.dataset.d; CAL.view = "day"; renderGym(); });
  const dv = $("dayview"); if (dv) { const f = eventsFor(CAL.sel)[0]; dv.scrollTop = Math.max(0, ((f ? f.s : 8) - 7 - 0.5) * 46); }
  $("gStart") && ($("gStart").onclick = startWorkout);
  $("gCheck") && ($("gCheck").onclick = openCheckin);
  $("cal") && ($("cal").onclick = () => {
    const d = new Date(now()), ymd = d.getFullYear() + pad2(d.getMonth() + 1) + pad2(d.getDate());
    const end = 18.5 + (pl.d.chosen.duration_min + 10) / 60;
    const ics = `BEGIN:VCALENDAR\r\nVERSION:2.0\r\nPRODID:-//Rythmic//EN\r\nBEGIN:VEVENT\r\nUID:${Date.now()}@rythmic\r\nDTSTAMP:${ymd}T120000\r\nDTSTART:${ymd}T183000\r\nDTEND:${ymd}T${hm(end).replace(":", "")}00\r\nSUMMARY:Rythmic: ${REGION[pl.d.chosen.region]}\r\nEND:VEVENT\r\nEND:VCALENDAR`;
    const a = document.createElement("a"); a.href = URL.createObjectURL(new Blob([ics], { type: "text/calendar" })); a.download = "rythmic-session.ics"; a.click();
    toast("Calendar event created");
  });
}

// ------------------------------------------------------------------ NUTRITION (general guidance, not dietary advice)
const MEALS = { Oats: [380, 14, 1.2], Wrap: [520, 28, 1.6], "Lentil and spinach bowl": [560, 26, 2.4], "Salmon and rice": [610, 38, 1.0], "Greek yoghurt and fruit": [250, 18, 0.4], "Veggie pasta": [590, 20, 1.8] };
function nutriState() {
  const d = dayIdx();
  if (!S.nutri || S.nutri.day !== d) S.nutri = { day: d, water: 5, meals: { Breakfast: "Oats", Lunch: "Wrap", Dinner: null }, streak: (S.nutri?.streak ?? 8) + 1 };
  return S.nutri;
}
function renderNutrition() {
  const N = nutriState(), cyc = cycleInfo(), pl = S.plan && S.plan.day === dayIdx() ? S.plan : null;
  const logged = Object.values(N.meals).filter(Boolean).map(m => MEALS[m]);
  const kcal = logged.reduce((s, m) => s + m[0], 0), protein = logged.reduce((s, m) => s + m[1], 0), iron = Math.min(100, Math.round(logged.reduce((s, m) => s + m[2], 0) / 14.8 * 100 * 2.2));
  const goal = pl ? 2100 : 1900;
  const C = 2 * Math.PI * 50, frac = Math.min(1, kcal / goal), split = [[.5, "#F2D9A8"], [.22, "#E8957C"], [.28, "#C9DAF2"]];
  let off = 0; const segs = split.map(([p, c]) => { const L = C * frac * p; const sv = `<circle cx="59" cy="59" r="50" fill="none" stroke="${c}" stroke-width="10" stroke-dasharray="${L} ${C}" stroke-dashoffset="${-off}" transform="rotate(-90 59 59)"/>`; off += L; return sv; }).join("");
  const [head, sub] = cyc && cyc.phase === "Luteal" ? ["Hungrier this week? That's normal.", "Your body needs a little more now"]
    : pl ? ["Training day: fuel up", "A protein-rich meal after your session helps recovery"] : ["Eat well, train well", "Steady meals keep your energy up"];
  const next = N.meals.Dinner ? null : (cyc && cyc.phase === "Period" ? "Lentil and spinach bowl" : pl ? "Salmon and rice" : "Lentil and spinach bowl");
  const tips = [["Craving sweets?", "Dark chocolate and almonds give you magnesium"], ["Low energy?", "Pair carbs with protein to keep it steady"], ["Training today?", "Have a snack 1–2 hours before"]];
  const tip = tips[dayIdx() % tips.length];
  $("nutritionBody").innerHTML = `
  <div class="nhero">
    <div class="row" style="justify-content:space-between;align-items:flex-start"><div><h1>Nutrition</h1><div class="sub" style="color:#B8B4AE;font-size:13px">${dateLine()}</div></div>
      <span class="pill dark"><i class="dot" style="background:var(--butter)"></i>${cyc ? cyc.phase : pl ? "Training day" : "Rest day"}</span></div>
    <div class="ringwrap"><div class="ring"><svg viewBox="0 0 118 118" width="118" height="118"><circle cx="59" cy="59" r="50" fill="none" stroke="#3A3A3A" stroke-width="10"/>${segs}</svg>
      <div class="c"><b style="font-size:24px">${fmt(kcal)}</b><span>of ${fmt(goal)} kcal</span></div></div>
      <div class="insight"><h3>${head}</h3><div class="sub" style="margin-top:6px;color:#B8B4AE;font-size:13px">${sub}</div>
      <div class="row" style="gap:10px;margin-top:10px;font-size:11px;color:#ddd"><span><i class="dot" style="background:#F2D9A8"></i> Carbs</span><span><i class="dot" style="background:#E8957C"></i> Protein</span><span><i class="dot" style="background:#C9DAF2"></i> Fat</span></div></div></div>
  </div>
  <div class="card"><div class="row" style="justify-content:space-between"><div class="eyebrow">Today's focus</div>${ib("water")}</div><div class="tiles">
    <button class="tile t-blue" id="water"><small>Water</small><b>${N.water} / 8</b></button>
    <div class="tile t-butter"><small>Protein</small><b>${protein}g</b></div>
    <div class="tile t-coral"><small>Iron</small><b>${iron}%</b></div></div>
</div>
  ${next ? `<div class="card today"><div><div class="eyebrow">Next meal</div><h2>${next}</h2><div class="muted">${MEALS[next][1]}g protein · 15 min${pl ? " · after your workout" : ""}</div></div><button class="play" id="addNext" aria-label="Log meal"><svg viewBox="0 0 24 24" style="fill:none;stroke:#1F1F1F;stroke-width:2.6;stroke-linecap:round"><path d="M12 5v14M5 12h14"/></svg></button></div>` : ""}
  <div class="grid3" style="grid-template-columns:1fr 1.6fr;margin-bottom:12px">
    <div class="stat"><b>${N.streak}</b> <span class="muted">days</span><small>logging streak</small></div>
    <div class="stat" style="background:var(--mint2)"><b class="h" style="font-size:15px">${tip[0]}</b><small style="color:var(--ink);font-size:12.5px">${tip[1]}</small></div></div>
  <div class="card"><div class="eyebrow">Meals today</div><div class="mealgrid">
    ${Object.entries(N.meals).map(([k, m]) => `<button class="meal ${m ? "" : "empty"}" data-meal="${k}"><small>${k}</small><b>${m ? esc(m.split(" ")[0]) + " ✓" : "Add"}</b></button>`).join("")}</div></div>
  <div class="muted" style="font-size:11px;text-align:center;margin-bottom:8px">General guidance, not medical or dietary advice.</div>`;
  $("water").onclick = () => { N.water = Math.min(12, N.water + 1); save(); renderNutrition(); };
  $("addNext") && ($("addNext").onclick = () => { N.meals.Dinner = next; save(); renderNutrition(); toast("Dinner logged"); });
  $("nutritionBody").querySelectorAll("[data-meal]").forEach(b => b.onclick = () => {
    const slot = b.dataset.meal;
    openSheet(`<h2 style="font-size:22px;margin-bottom:12px">Log ${slot.toLowerCase()}</h2><div class="chips">${Object.keys(MEALS).map(m => `<button class="chip ${N.meals[slot] === m ? "on" : ""}" data-m="${m}">${m}</button>`).join("")}</div>
      ${N.meals[slot] ? `<button class="btn ghost" id="clr" style="margin-top:14px">Remove</button>` : ""}`, sh => {
      sh.querySelectorAll("[data-m]").forEach(c => c.onclick = () => { N.meals[slot] = c.dataset.m; save(); closeSheet(); renderNutrition(); });
      sh.querySelector("#clr") && (sh.querySelector("#clr").onclick = () => { N.meals[slot] = null; save(); closeSheet(); renderNutrition(); });
    });
  });
}

// ------------------------------------------------------------------ settings
function openSettings() {
  const p = S.profile;
  openSheet(`<h2 style="font-size:22px;margin-bottom:12px">Settings</h2>
    <div class="card"><b>${esc(p.name)}</b><div class="muted">${({ strength: "Stronger lifts", hypertrophy: "Build muscle", general: "General fitness" })[p.goal]} · ${["New to lifting", "6 months – 2 years", "2+ years"][p.experience]} · ${p.equipment === "home" ? "home dumbbells" : "full gym"}</div></div>
    <div class="toggle"><div><b>Cycle data</b><p>${p.shareCycle ? "Shared. Used for context only, never to restrict training." : "Not shared. Plans adapt to how you feel each day."}</p></div><button class="sw ${p.shareCycle ? "on" : ""}" id="sCyc"></button></div>
    <div class="card"><b>AI coach</b><div class="muted" style="margin-top:4px">${API.llm ? `Language model <b>${esc(API.model)}</b> connected (runs on the team laptop, nothing goes to the cloud).` : API.ok ? "Server connected, but the ERO model isn't running in Ollama. Using the offline parser." : "Offline mode: planner and personal model run on this phone; replies use templates."}</div>
      <div class="muted" style="margin-top:6px">Personal model: ${S.twin.n_updates} updates · ${confidence()}% confident</div></div>
    <div class="sec-title">Demo controls</div>
    <div class="row" style="gap:8px;flex-wrap:wrap"><button class="btn ghost sm" id="sTom">Skip to tomorrow</button><button class="btn ghost sm" id="sEdit">Edit profile</button><button class="btn ghost sm" id="sReset" style="color:var(--coral4)">Reset demo</button></div>`, sh => {
    sh.querySelector("#sCyc").onclick = () => { if (!p.shareCycle && !p.periodStart) { closeSheet(); return showOnboard(); } p.shareCycle = !p.shareCycle; save(); openSettings(); renderToday(); };
    sh.querySelector("#sTom").onclick = () => { S.dayOffset += 1; save(); closeSheet(); go("today"); toast("It's tomorrow. Check in for a new plan"); };
    sh.querySelector("#sEdit").onclick = () => { closeSheet(); showOnboard(); };
    sh.querySelector("#sReset").onclick = () => { if (confirm("Reset everything, including your personal model?")) { try { localStorage.removeItem(KEY); } catch (e) {} S = null; closeSheet(); showOnboard(); } };
  });
}

// ------------------------------------------------------------------ ONBOARDING (Your goals)
function showOnboard() {
  const p = S ? { ...S.profile } : { name: "", goal: "strength", goalLabel: "get_stronger", experience: 1, lifeStage: "prefer_not_to_say", shareCycle: false, periodStart: "", cycleLen: 28, equipment: "gym", reminders: true };
  let step = 0; const N = 6;
  const opts = (key, list) => `<div class="opts">${list.map(([v, ic, l, sub, dis]) => `<button class="opt ${String(p[key]) === String(v) ? "on" : ""} ${dis ? "dis" : ""}" data-o="${key}" data-v="${v}" ${dis ? "disabled" : ""}>${ic ? `<span class="oic">${ic}</span>` : ""}<span class="ol">${l}${sub ? `<small>${sub}</small>` : ""}</span><i class="radio"></i></button>`).join("")}</div>`;
  const pages = [
    () => `<div class="tagpill">WELCOME</div><h1 class="oq">Hi, I'm your Rythmic coach. What should I call you?</h1>
      <input class="text-in" id="oName" value="${esc(p.name)}" placeholder="Your first name" autocomplete="given-name" style="height:54px;font-size:18px">
`,
    () => `<div class="tagpill">GOAL</div><h1 class="oq">Now for the fun part! What is your goal?</h1>
      ${opts("goalLabel", [["get_stronger", "", "Get stronger"], ["endurance", "", "Build endurance"], ["athletic", "", "Increase athletic performance"], ["lose_weight", "", "Lose weight"], ["balanced", "", "Balanced goals"]])}`,
    () => `<div class="tagpill">EXPERIENCE</div><h1 class="oq">How long have you been lifting?</h1>
      ${opts("experience", [[0, "", "I'm new to this"], [1, "", "6 months – 2 years"], [2, "", "2+ years"]])}`,
    () => `<div class="tagpill">TRAINING</div><h1 class="oq">Where will you train?</h1>
      ${opts("equipment", [["gym", "", "Full gym", "Machines, barbells, cables"], ["home", "", "At home", "Dumbbells and bodyweight"]])}`,
    () => `<div class="tagpill">YOUR CYCLE</div><h1 class="oq">Which best describes your cycle?</h1>
      ${opts("lifeStage", [["regular_cycle", "", "Regular cycle"], ["irregular_cycle", "", "Irregular / PCOS"], ["perimenopause", "", "Perimenopause"], ["postmenopause", "", "Postmenopause"], ["no_cycle", "", "No cycle"], ["prefer_not_to_say", "", "Prefer not to say"]])}
      <div class="toggle" style="margin-top:12px"><div><b>Share cycle data</b></div><button class="sw ${p.shareCycle ? "on" : ""}" id="oCyc"></button></div>
      ${p.shareCycle ? `<div class="card"><div class="field"><label>First day of your last period</label><input type="date" class="text-in" id="oPer" value="${esc(p.periodStart)}"></div>
        <div class="field" style="margin:0"><label>Usual cycle length</label><div class="row" style="gap:12px"><div class="stepper" style="${p.lenUnknown ? "opacity:.35;pointer-events:none" : ""}"><button data-c="-1">−</button><b>${p.cycleLen}d</b><button data-c="1">+</button></div><button class="chip ${p.lenUnknown ? "on" : ""}" id="oLenU">I don't know</button></div></div></div>` : ""}`,
    () => `<div class="tagpill">ALMOST THERE</div><h1 class="oq">Last thing, ${esc(p.name || "you")}!</h1>
      <div class="toggle"><div><b>Gentle reminders ${ib("reminders")}</b></div><button class="sw ${p.reminders ? "on" : ""}" id="oRem"></button></div>
      <div class="card row" style="background:var(--butter2);justify-content:space-between"><div><div class="eyebrow" style="color:#8a6420">Partner rewards</div><b class="h" style="font-size:15px">Stay consistent, unlock perks</b></div>${ib("rewards")}</div>
      <p class="muted" style="font-size:11px;text-align:center;margin-top:12px">Prototype by The Coalition · Imperial DE4-ERO. Not medical advice.</p>`,
  ];
  const draw = () => {
    $("onboardBody").innerHTML = `
    <div class="onbtop"><button id="oBack" style="visibility:${step || S ? "visible" : "hidden"}">${ICON.back}</button>
      <div class="osegs">${Array.from({ length: N }, (_, i) => `<i class="${i <= step ? "on" : ""}"></i>`).join("")}</div></div>
    <div class="fade">${pages[step]()}</div>
    <button class="btn ${step === N - 1 ? "coral" : "ink"}" id="${step === N - 1 ? "oGo" : "oNext"}" style="margin-top:22px">${step === N - 1 ? "Build my plan" : "Continue"}</button>`;
    const nm = $("oName"); if (nm) { nm.oninput = () => p.name = nm.value; nm.onkeydown = e => { if (e.key === "Enter") { step++; draw(); } }; }
    $("onboardBody").querySelectorAll("[data-o]").forEach(b => b.onclick = () => {
      const k = b.dataset.o, v = b.dataset.v; p[k] = isNaN(+v) ? v : +v;
      if (k === "goalLabel") p.goal = ({ get_stronger: "strength", athletic: "strength" })[v] || "general";
      draw();
    });
    $("oCyc") && ($("oCyc").onclick = () => { p.shareCycle = !p.shareCycle; if (p.shareCycle && !p.periodStart) { const d = new Date(Date.now() - 20 * DAY); p.periodStart = d.toISOString().slice(0, 10); } draw(); });
    $("oRem") && ($("oRem").onclick = () => { p.reminders = !p.reminders; draw(); });
    $("oPer") && ($("oPer").onchange = e => p.periodStart = e.target.value);
    $("oLenU") && ($("oLenU").onclick = () => { p.lenUnknown = !p.lenUnknown; draw(); });
    $("onboardBody").querySelectorAll("[data-c]").forEach(b => b.onclick = () => { p.cycleLen = clamp(p.cycleLen + +b.dataset.c, 21, 40); draw(); });
    $("oBack").onclick = () => { if (step) { step--; draw(); } else if (S) go("today"); };
    $("oNext") && ($("oNext").onclick = () => { step++; draw(); $("onboard").querySelector(".scroll").scrollTop = 0; });
    $("oGo") && ($("oGo").onclick = () => {
      p.name = (p.name || "").trim() || "Amira";
      if (S) S.profile = p; else S = fresh(p);
      save(); go("today");
    });
  };
  go("onboard"); draw();
}

// ------------------------------------------------------------------ desktop side panel
function renderSide() {
  const el = $("sideInfo"); if (!el) return;
  if (API.ok && API.lan) {
    el.innerHTML = `Scan with your phone (same Wi-Fi as this laptop):<br><div id="qr"></div><br>or open <code>${esc(API.lan)}</code><br><br>
      Language model: ${API.llm ? `<b style="color:#3FAF8F">${esc(API.model)} running</b>` : "<b>not running</b> (start Ollama)"}<br>
      <span style="font-size:12px">On iPhone: Share → Add to Home Screen. On Android: menu → Install app.</span>`;
    const draw = () => { try { new QRCode($("qr"), { text: API.lan, width: 170, height: 170 }); } catch (e) {} };
    if (window.QRCode) draw(); else { const s = document.createElement("script"); s.src = "https://cdnjs.cloudflare.com/ajax/libs/qrcodejs/1.0.0/qrcode.min.js"; s.onload = draw; s.onerror = () => $("qr").remove(); document.head.appendChild(s); }
  } else {
    el.innerHTML = `Planner and personal model run in this page. Open it on a phone, or run <code>START_APP.bat</code> on the team laptop to add the trained ERO language model.`;
  }
}

// ------------------------------------------------------------------ boot
if (!S) showOnboard(); else go("today");
checkServer();
setInterval(checkServer, 30000);
document.addEventListener("visibilitychange", () => { if (!document.hidden && S && current === "today") renderToday(); });
})();
