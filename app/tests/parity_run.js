const fs = require("fs"), path = require("path");
globalThis.ENGINE_DATA = JSON.parse(fs.readFileSync(path.join(__dirname, "../src/engine_data.json")));
const E = require("../src/engine.js");
const inp = JSON.parse(fs.readFileSync(0, "utf8"));
const scen = inp.scen.map(s => {
  const p = { ...s.p, restrictions: [] }, h = E.newHistory(), tw = E.newTwin(), out = [];
  for (const st of s.steps) {
    const d = E.choose(p, st.c, h, tw);
    if (!d) { out.push(null); continue; }
    out.push({ cid: d.chosen.candidate_id, dur: d.chosen.duration_min, n: d.candidates_considered, t: d.target_rpe, mu: d.predicted_rpe, sd: d.predicted_sd });
    E.observe(p, st.c, d.chosen, h, tw, st.rpe); E.historyUpdate(h, st.c.date_index, st.rpe, d.chosen.duration_min);
  }
  return { out, m: tw.m };
});
console.log(JSON.stringify({ scen, parse: inp.texts.map(E.parseOffline) }));
