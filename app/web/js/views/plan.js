import { html, $, $$, gl, makeMap, table, fmt, chart, hbar, COL, popup, popRow } from "../core.js";

const TYPES = { trees: ["Trees to plant", "#c6f43a", "plant trees on open grassy ground"], cool_roofs: ["Roofs to coat (cool roof)", "#ffffff", "reflective white coating on existing roofs"], lakes: ["Lake area to restore", "#ff5fd2", "reclaim empty old lake bed + tree belt"] };
const PRETTY = { "ILP (equity 40%)": "Optimised (ours)", "ILP (no equity)": "Optimised, no equity rule", "Greedy benefit/cost": "Best value first",
  "Uniform per ward": "Same amount per ward", "Trees only (ILP)": "Trees only", "Cool Roofs only (ILP)": "Cool roofs only", "Lakes only (ILP)": "Lakes only",
  "Most-vulnerable-first": "Most vulnerable first", "Random": "Random sites", "Hottest-first": "Hottest places first" };

export async function render(el) {
  const s = { budget: 50, types: ["trees", "cool_roofs", "lakes"], equity: 40, roof: 100 };
  html(el, `<div class="page">
    <div class="card" style="margin-bottom:18px">
      <div class="grid g4" style="align-items:end">
        <div class="field" style="margin:0"><label>Budget (₹ crore)</label><div class="chips" id="bud">${[10, 25, 50, 100, 250].map((b) =>
          `<button class="chip ${b === s.budget ? "on" : ""}" data-v="${b}">₹${b} cr</button>`).join("")}</div></div>
        <div class="field" style="margin:0"><label>Interventions</label><div class="chips" id="typ">${Object.entries(TYPES).map(([k, v]) =>
          `<button class="chip on" data-v="${k}" title="${v[2]}"><span style="color:${v[1]}">●</span> ${v[0]}</button>`).join("")}</div></div>
        <div class="field" style="margin:0"><label>Equity: spend in neediest wards <output id="eqv">≥ 40 %</output></label><input type="range" id="eq" min="0" max="80" step="5" value="40"></div>
        <div class="field" style="margin:0"><label>Cool-roof cost <output id="rfv">100 %</output></label><input type="range" id="rf" min="50" max="150" step="10" value="100"></div>
      </div>
      <div style="display:flex;gap:12px;align-items:center;margin-top:16px"><button class="btn primary" id="run">Find the best plan</button>
        <span class="small muted" id="msg">The optimiser (Integer Linear Programming, ILP) picks the sites that give the most cooling to vulnerable people per rupee.</span></div>
    </div>
    <div class="grid g-side">
      <div class="card" style="padding:0;overflow:hidden;height:540px;position:relative"><div id="m" style="position:absolute;inset:0"></div>
        <div class="float maplegend" style="bottom:14px;left:14px;padding:10px 14px;width:250px"><div class="lg-h">Chosen sites</div>${Object.values(TYPES).map((v) =>
          `<div class="lg-r"><i class="sw" style="background:${v[1]};border-radius:50%;width:14px;border:2px solid #0d0a14"></i>${v[0]}</div>`).join("")}
          <div class="small faint" style="margin-top:6px">Zoom in to see the exact shapes (real open ground and roofs).</div></div></div>
      <div class="grid" style="align-content:start">
        <div class="grid g2"><div class="stat"><div class="v c-teal" id="k1">—</div><div class="l">sites selected</div></div>
          <div class="stat"><div class="v c-amber" id="k2">—</div><div class="l">spent (₹ crore)</div></div></div>
        <div class="stat"><div class="v c-ember" id="k3">—</div><div class="l">of the money goes to the most vulnerable fifth of wards</div></div>
        <div class="card"><h3>Budget split</h3><div class="chart-box short"><canvas id="mix"></canvas></div></div>
      </div>
    </div>
    <div class="section-title"><h2>Why optimise?</h2><span class="small muted">same ₹50 crore, different ways of choosing sites</span></div>
    <div class="grid g2">
      <div class="card"><h3>Cooling delivered to vulnerable people</h3><p class="lead">relative to the optimised plan (= 1.0)</p><div class="chart-box tall"><canvas id="strat"></canvas></div></div>
      <div class="card"><h3>More budget, more cooling — with diminishing returns</h3><p class="lead">vulnerability-weighted cooling vs budget</p><div class="chart-box tall"><canvas id="curve"></canvas></div></div>
    </div>
    <p class="small muted" style="margin-top:12px">Cooling is predicted by the heat models (Land Surface Temperature, LST). Sites are restricted to physically possible places (open grassy ground, existing roofs, empty old lake bed — never roads, buildings, footpaths, water or playgrounds). Local cooling reaches up to 4 °C by day where trees are planted;
      city-wide averages stay small. Trees mainly cool by day; cool roofs add more night cooling.</p>
  </div>`);

  const map = await makeMap($("#m"), { switcher: true, base: "satellite" });
  map.addSource("p", { type: "geojson", data: { type: "FeatureCollection", features: [] } });
  const COLOR = ["match", ["get", "type"], "trees", TYPES.trees[1], "cool_roofs", TYPES.cool_roofs[1], TYPES.lakes[1]];
  map.addSource("ps", { type: "geojson", data: { type: "FeatureCollection", features: [] } });
  map.addLayer({ id: "ps", type: "fill", source: "ps", minzoom: 13.5, paint: { "fill-color": COLOR, "fill-opacity": 0.6 } });
  map.addLayer({ id: "ps-line", type: "line", source: "ps", minzoom: 13.5, paint: { "line-color": ["match", ["get", "type"], "trees", "#4d7c0f", "cool_roofs", "#f97316", "#9d174d"], "line-width": 2 } });
  map.addLayer({ id: "p", type: "circle", source: "p", maxzoom: 13.5, paint: { "circle-color": ["match", ["get", "type"], "trees", TYPES.trees[1], "cool_roofs", TYPES.cool_roofs[1], TYPES.lakes[1]],
    "circle-radius": ["interpolate", ["linear"], ["zoom"], 10, 2.5, 14, 7], "circle-opacity": 0.9, "circle-stroke-color": "#0d0a14", "circle-stroke-width": 1 } });
  map.on("click", "p", (e) => {
    const p = e.features[0].properties;
    popup(map, e.lngLat, `<div class="pop"><b>${TYPES[p.type][0]}</b>${popRow("Cost", "₹" + fmt(p.cost / 1e5, 1) + " lakh")}${popRow("Intensity", p.type === "trees" ? `+${fmt(p.level * 100, 0)} % canopy` : `${fmt(p.level * 100, 0)} % of area`)}</div>`);
  });
  let mixCh;
  const run = async () => {
    $("#run").disabled = true; $("#msg").textContent = "Optimising… (a few seconds)";
    try {
      const r = await fetch("/simulate", { method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ budget_crore: s.budget, interventions: s.types, equity_share: s.equity / 100, cool_roof_cost_multiplier: s.roof / 100 }) });
      const j = await r.json();
      if (!r.ok) throw new Error(j.detail || "failed");
      map.getSource("p").setData({ type: "FeatureCollection", features: j.units.map((u) => ({ type: "Feature", geometry: { type: "Point", coordinates: [u.lon, u.lat] }, properties: u })) });
      fetch("/api/sites", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ units: j.units.map((u) => u.unit) }) })
        .then((x) => x.json()).then((fc) => map.getSource("ps").setData(fc));   // exact 10 m shapes, shown when zoomed in
      $("#k1").textContent = j.n_units.toLocaleString("en-IN"); $("#k2").textContent = fmt(j.spend_crore, 1); $("#k3").textContent = fmt(j.spend_share_very_high_hvi * 100, 0) + " %";
      const ks = Object.keys(j.mix);
      mixCh?.destroy();
      mixCh = chart($("#mix"), { type: "doughnut", data: { labels: ks.map((k) => TYPES[k][0]), datasets: [{ data: ks.map((k) => j.mix[k]), backgroundColor: ks.map((k) => TYPES[k][1]), borderColor: "#16121f", borderWidth: 3 }] },
        options: { cutout: "62%", plugins: { legend: { position: "right", labels: { color: COL.text } }, tooltip: { callbacks: { label: (c) => ` ₹${fmt(c.raw, 1)} crore` } } } } });
      $("#msg").innerHTML = gl(`Done — exact optimum found by ${j.method.startsWith("ILP") ? "Integer Linear Programming (ILP)" : "a fast approximation"}. Zoom in to see the exact places: open ground for trees, real roofs for cool roofs.`);
    } catch (e) { $("#msg").textContent = "Could not find a plan: " + e.message; }
    $("#run").disabled = false;
  };
  $$("#bud .chip").forEach((b) => b.onclick = () => { $$("#bud .chip").forEach((x) => x.classList.toggle("on", x === b)); s.budget = +b.dataset.v; run(); });
  $$("#typ .chip").forEach((b) => b.onclick = () => {
    b.classList.toggle("on"); s.types = $$("#typ .chip.on").map((x) => x.dataset.v);
    if (!s.types.length) { b.classList.add("on"); s.types = [b.dataset.v]; }
  });
  $("#eq").oninput = (e) => { s.equity = +e.target.value; $("#eqv").textContent = "≥ " + e.target.value + " %"; };
  $("#rf").oninput = (e) => { s.roof = +e.target.value; $("#rfv").textContent = e.target.value + " %"; };
  $("#run").onclick = run;

  const [sc, bc] = await Promise.all([table("plan_strategy_comparison.csv"), table("plan_budget_curve.csv")]);
  const best = Math.max(...sc.map((r) => r.benefit)), rows = sc.filter((r) => r.plan !== "ILP (no equity)").sort((a, b) => b.benefit - a.benefit);
  const c1 = chart($("#strat"), hbar(rows.map((r) => PRETTY[r.plan] || r.plan), rows.map((r) => r.benefit / best),
    rows.map((r) => r.plan.startsWith("ILP") ? COL.ember : COL.grey), { max: 1.1 }));
  const seen = new Set(), curve = bc.filter((r) => !seen.has(r.budget_crore) && seen.add(r.budget_crore));
  const c2 = chart($("#curve"), { type: "line", data: { labels: curve.map((r) => "₹" + r.budget_crore + " cr"),
    datasets: [{ data: curve.map((r) => r.benefit / best), borderColor: COL.amber, backgroundColor: "rgba(251,182,26,.15)", fill: true, tension: 0.3, pointRadius: 5, pointBackgroundColor: COL.amber }] },
    options: { plugins: { legend: { display: false } }, scales: { y: { beginAtZero: true, grid: { color: COL.line }, title: { display: true, text: "cooling (relative to ₹50 cr plan)" } }, x: { grid: { display: false } } } } });
  run();
  return () => { mixCh?.destroy(); c1.destroy(); c2.destroy(); map.remove(); };
}
