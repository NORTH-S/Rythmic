/* ERO coaching engine - JavaScript port of ero_coach (rules.py, model.py, planner.py, parser.py).
 * Runs on the phone, so the personal model (digital twin) never leaves the device.
 * Parity with the Python engine is checked by app/tests/parity.py.
 * Needs ENGINE_DATA = {library, slots, order, shared} (exported from the Python library + trained shared model).
 */
const Engine = (function () {
  const D = (typeof ENGINE_DATA !== "undefined") ? ENGINE_DATA : globalThis.ENGINE_DATA;
  const LIB = D.library, BY_ID = {}; LIB.forEach(e => BY_ID[e.id] = e);
  const SYMPTOMS = ["cramps", "joint_pain", "hot_flush", "bloating", "headache"];
  const WARMUP_MIN = 5;
  const TODAY_JOINT_TAGS = { joint_pain: ["knee_load", "back_load"] };

  // Python's round() is round-half-to-even; keep it identical.
  function roundHalfEven(x) {
    const f = Math.floor(x), d = x - f;
    if (Math.abs(d - 0.5) < 1e-9) return (f % 2 === 0) ? f : f + 1;
    return Math.round(x);
  }
  const sum = a => a.reduce((s, v) => s + v, 0);

  // ---------------- rules.py ----------------
  function allowedExercises(p, c) {
    const blocked = new Set(p.restrictions || []);
    for (const [sym, tags] of Object.entries(TODAY_JOINT_TAGS)) if (c.symptoms.includes(sym)) tags.forEach(t => blocked.add(t));
    const out = new Set();
    for (const e of LIB) {
      if (!e.reviewed || e.level > p.experience) continue;
      if (!p.equipment.includes(e.equipment)) continue;
      if (e.load_tags.some(t => blocked.has(t))) continue;
      out.add(e.id);
    }
    return out;
  }
  function pick(patterns, allowed, gentle, used) {
    for (const pat of patterns) {
      let order = D.order[pat].filter(x => allowed.has(x) && !used.includes(x));
      if (!order.length) order = D.order[pat].filter(x => allowed.has(x));
      if (order.length) return gentle ? order[0] : order[order.length - 1];
    }
    return null;
  }
  function targetRpe(p, c) {
    let t = ({ strength: 7.0, hypertrophy: 7.5, general: 6.5 })[p.goal] ?? 7.0;
    const reasons = [];
    if (c.sleep <= 2) { t -= 0.5; reasons.push("you slept poorly, so today's target effort is a little lower"); }
    if (c.energy <= 2) { t -= 0.5; reasons.push("your energy is low today"); }
    if (c.soreness >= 4) { t -= 0.5; reasons.push("you are still sore from recent training"); }
    const sym = c.symptoms.filter(s => ["cramps", "joint_pain", "hot_flush", "headache"].includes(s));
    if (sym.length) { t -= Math.min(1.0, 0.5 * sym.length); reasons.push("you reported " + sym.map(s => s.replace("_", " ")).join(", ")); }
    return [Math.max(5.0, t), reasons];
  }
  function generateCandidates(p, c) {
    const allowed = allowedExercises(p, c);
    const slots = D.slots[c.target_region];
    const maxInt = p.experience === 0 ? 0.7 : 0.85;
    const cands = [];
    for (const gentle of [false, true]) for (const sets of [2, 3, 4]) for (let inten of [0.6, 0.7, 0.8]) {
      inten = Math.min(inten, maxInt);
      let chosen = [];
      for (const s of slots) {
        const x = pick(s, allowed, gentle, chosen);
        if (x && !chosen.includes(x)) chosen.push(x);
      }
      const durOf = ch => WARMUP_MIN + sum(ch.map(x => sets * BY_ID[x].minutes_per_set));
      while (chosen.length > 2) {
        if (durOf(chosen) <= c.time_min) break;
        chosen = chosen.slice(0, -1);
      }
      const dur = durOf(chosen);
      if (dur > c.time_min || chosen.length < 2) continue;
      const reps = inten < 0.7 ? 10 : inten < 0.8 ? 8 : 6;
      const items = chosen.map(x => ({ exercise_id: x, sets, reps, rel_intensity: inten }));
      const load = ({ 0.6: "light", 0.7: "moderate" })[inten] || "heavy";
      const label = `${gentle ? "gentler exercise options" : "standard exercise options"}, ${sets} sets, ${load} load`;
      const cid = `${c.target_region}-${gentle ? "g" : "s"}${sets}-${Math.trunc(inten * 100)}`;
      if (cands.some(k => k.candidate_id === cid)) continue;
      cands.push({ candidate_id: cid, region: c.target_region, items, duration_min: roundHalfEven(dur), label, gentle });
    }
    return cands;
  }
  const hardSets = pl => sum(pl.items.map(i => i.sets));
  const meanIntensity = pl => sum(pl.items.map(i => i.sets * i.rel_intensity)) / (hardSets(pl) || 1);

  // ---------------- model.py ----------------
  function newHistory() { return { last_day: null, acute_load: 0, rpes: [] }; }
  function historyUpdate(h, day, rpe, dur, decay = 0.25) {
    if (h.last_day !== null) h.acute_load *= Math.exp(-decay * (day - h.last_day));
    h.acute_load += rpe * dur / 100.0; h.last_day = day; h.rpes.push(rpe);
  }
  const loadOn = (h, day, decay = 0.25) => h.last_day === null ? 0 : h.acute_load * Math.exp(-decay * (day - h.last_day));
  const daysSince = (h, day) => h.last_day === null ? 7 : Math.min(7, day - h.last_day);

  function sharedFeatures(p, c, pl, h) {
    const complexity = sum(pl.items.map(i => BY_ID[i.exercise_id].level)) / pl.items.length;
    const nSym = c.symptoms.filter(s => SYMPTOMS.includes(s)).length;
    return [meanIntensity(pl), hardSets(pl), pl.duration_min / 60, complexity,
      3 - c.sleep, 3 - c.energy, c.soreness - 2, nSym,
      daysSince(h, c.date_index), loadOn(h, c.date_index), p.experience,
      pl.region === "lower" ? 1 : 0, pl.region === "upper" ? 1 : 0];
  }
  function personalFeatures(c, h) {
    const nSym = c.symptoms.filter(s => SYMPTOMS.includes(s)).length;
    return [1.0, 3 - c.sleep, nSym, loadOn(h, c.date_index) - 2.0];
  }
  const S = D.shared;
  function sharedPredict(x) { let y = S.b0; for (let i = 0; i < x.length; i++) y += (x[i] - S.mu[i]) / S.sd[i] * S.w[i]; return y; }

  // Personal state: 4-dim Kalman filter on residuals (the digital twin)
  const PRIOR = [0.8, 0.15, 0.15, 0.05], DRIFT = [0.01, 0.001, 0.001, 0.0005];
  function newTwin() { return { m: [0, 0, 0, 0], P: PRIOR.map((v, i) => PRIOR.map((_, j) => i === j ? v : 0)), n_updates: 0 }; }
  const addQ = P => P.map((r, i) => r.map((v, j) => v + (i === j ? DRIFT[i] : 0)));
  const matVec = (M, v) => M.map(r => sum(r.map((x, j) => x * v[j])));
  const dot = (a, b) => sum(a.map((x, i) => x * b[i]));
  function twinPredict(t, z) { const P = addQ(t.P); return [dot(z, t.m), dot(z, matVec(P, z)) + S.resid_var]; }
  function twinUpdate(t, z, resid) {
    const P = addQ(t.P), Pz = matVec(P, z), s = dot(z, Pz) + S.resid_var;
    const k = Pz.map(v => v / s), innov = resid - dot(z, t.m);
    t.m = t.m.map((v, i) => v + k[i] * innov);
    // P - outer(k, z) @ P  ==  P - k (z^T P) ; z^T P = Pz^T because P symmetric
    const zP = z.map((_, j) => sum(z.map((zi, i) => zi * P[i][j])));
    t.P = P.map((r, i) => r.map((v, j) => v - k[i] * zP[j]));
    t.n_updates += 1;
  }
  function predict(p, c, pl, h, twin) {
    const base = sharedPredict(sharedFeatures(p, c, pl, h));
    const [adj, v] = twinPredict(twin, personalFeatures(c, h));
    return [base + adj, Math.sqrt(v)];
  }
  function observe(p, c, pl, h, twin, rpe) {
    const base = sharedPredict(sharedFeatures(p, c, pl, h));
    twinUpdate(twin, personalFeatures(c, h), rpe - base);
  }
  function twinSummary(t) {
    const names = ["overall_offset", "sleep_sensitivity", "symptom_sensitivity", "load_sensitivity"];
    const o = {}; names.forEach((n, i) => o[n] = [t.m[i], Math.sqrt(t.P[i][i])]); return o;
  }

  // ---------------- planner.py ----------------
  function choose(p, c, h, twin, caution = 0.5) {
    const [t, reasons] = targetRpe(p, c);
    const cands = generateCandidates(p, c);
    if (!cands.length) return null;
    const scored = cands.map(cd => {
      const [mu, sd] = predict(p, c, cd, h, twin);
      const cautious = mu + caution * sd, over = Math.max(0, cautious - t);
      return { score: Math.abs(cautious - t) + 0.5 * over - 0.01 * hardSets(cd), cd, mu, sd };
    });
    scored.sort((a, b) => a.score - b.score);
    const b = scored[0];
    return { date_index: c.date_index, checkin: c, candidates_considered: cands.length, chosen: b.cd, target_rpe: t,
      predicted_rpe: Math.round(b.mu * 100) / 100, predicted_sd: Math.round(b.sd * 100) / 100, reasons,
      model_version: "shared-ridge+kalman/v0.1" };
  }

  // what the trained LLM receives (llm_client.plan_context)
  function planContext(d, lastFb) {
    const c = d.checkin;
    return { region: d.chosen.region, duration_min: d.chosen.duration_min,
      exercises: d.chosen.items.map(i => ({ name: BY_ID[i.exercise_id].name, sets: i.sets, reps: i.reps })),
      target_rpe: d.target_rpe, reasons: d.reasons, sleep: c.sleep, energy: c.energy, symptoms: [...c.symptoms],
      last_feedback: lastFb ? { predicted: Math.round(lastFb[0]), reported: Math.round(lastFb[1]) } : null };
  }

  // template explanation (used when the local model is not reachable)
  function explain(d, lastFb) {
    const why = [...d.reasons];
    if (lastFb) {
      const [pred, got] = lastFb;
      if (got - pred >= 1) why.push(`last session felt harder than I expected (${Math.round(got)}/10 vs ~${Math.round(pred)}), so I've adjusted for days like this`);
      else if (pred - got >= 1) why.push(`last session felt easier than I expected (${Math.round(got)}/10 vs ~${Math.round(pred)}), so there's room to progress`);
    }
    const r = { lower: "lower body", upper: "upper body", full: "full body" }[d.chosen.region];
    let s = `Here's your ${r} session, about ${d.chosen.duration_min} min.`;
    if (why.length) s += " I set it up this way because " + why.join("; ") + ".";
    s += ` It should feel like about ${Math.round(d.predicted_rpe)}/10 for you. Rate it 0-10 afterwards so I keep learning.`;
    return s;
  }

  // ---------------- parser.py (offline) ----------------
  const REGION_WORDS = { lower: /\b(legs?|lower|glutes?|squats?|hamstrings?|quads?)\b/, upper: /\b(upper|arms?|back|chest|shoulders?|push|pull)\b/, full: /\b(full[- ]?body|everything|whole body)\b/ };
  const SYMPTOM_WORDS = { cramps: /\b(cramps?|period pain|on my period)\b/, joint_pain: /\b(knees?|joints?|hips?) (hurt|ache|aching|sore|pain)|joint pain|achy joints|joints ache/,
    hot_flush: /\b(hot flush(es)?|hot flash(es)?|night sweats?)\b/, bloating: /\bbloat(ed|ing)?\b/, headache: /\bheadache|migraine\b/ };
  const RED_FLAGS = /chest pain|faint|dizz(y|iness) .*exercise|pregnan|can't breathe|sharp pain/;
  function parseOffline(text) {
    const t = text.toLowerCase();
    let m = t.match(/(\d{2,3})\s*(min|minutes|mins)\b/), time = m ? parseInt(m[1]) : null;
    if (time === null) {
      let m2;
      if (/\b(an|one|1)\s*(hour|hr)\b/.test(t)) time = 60;
      else if (/half an hour/.test(t)) time = 30;
      else if ((m2 = t.match(/(\d(?:\.5)?)\s*(hours?|hrs?)\b/))) time = Math.trunc(parseFloat(m2[1]) * 60);
    }
    const region = ["full", "lower", "upper"].find(r => REGION_WORDS[r].test(t)) || null;
    const sleep = /slept (poorly|badly|bad)|bad sleep|didn'?t sleep|no sleep|night sweats/.test(t) ? 2 : /slept (well|great)|good sleep/.test(t) ? 4 : 3;
    const energy = /tired|exhausted|shattered|low energy|drained/.test(t) ? 2 : /energ(etic|y is high)|feel(ing)? (great|strong)/.test(t) ? 4 : 3;
    const soreness = /(very|really) sore|doms/.test(t) ? 4 : t.includes("sore") ? 3 : 2;
    const symptoms = Object.keys(SYMPTOM_WORDS).filter(s => SYMPTOM_WORDS[s].test(t));
    return { time_min: Math.max(10, Math.min(120, time || 45)), target_region: region || "full", sleep, energy, soreness, symptoms,
      needs_clarification: time === null && region === null, refuse: RED_FLAGS.test(t) };
  }

  return { BY_ID, LIB, allowedExercises, targetRpe, generateCandidates, choose, predict, observe, newHistory, historyUpdate, newTwin,
    twinSummary, planContext, explain, parseOffline, hardSets, meanIntensity, loadOn };
})();
if (typeof module !== "undefined") module.exports = Engine;
