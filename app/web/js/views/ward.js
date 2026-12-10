import { html, $, $$, gl, makeMap, setRaster, wardsGeo, getJSON, fetchJSON, fmt, chart, COL, popup, popRow } from "../core.js";
import { bbox } from "./vulnerability.js";

const SVG = {
  tree: '<svg viewBox="0 0 24 24" width="18" height="18" fill="#c6f43a"><path d="M12 2a6 6 0 0 0-5.6 8.2A4.5 4.5 0 0 0 8 19h3v3h2v-3h3a4.5 4.5 0 0 0 1.6-8.8A6 6 0 0 0 12 2z"/></svg>',
  roof: '<svg viewBox="0 0 24 24" width="18" height="18" fill="#ffffff"><path d="M12 3 2 11h3v10h5v-6h4v6h5V11h3z"/></svg>',
  drop: '<svg viewBox="0 0 24 24" width="18" height="18" fill="#ff5fd2"><path d="M12 2s-7 7.6-7 12.5A7 7 0 0 0 19 14.5C19 9.6 12 2 12 2z"/></svg>',
};
const DIMS = [["dim_night_exposure", "Night heat"], ["dim_day_exposure", "Day heat"], ["dim_population_sensitivity", "People at risk"], ["dim_lack_of_adaptive_capacity", "Lack of coping options"]];
const LC = [["share_built-up", "Buildings & paving", "#e3344d"], ["share_tree", "Trees", "#3ccf6e"], ["share_low", "Grass & crops", "#a6d96a"], ["share_bare", "Bare ground", "#d9b365"], ["share_water", "Water", "#4ea1ff"]];
const CLS = { "Very high": "#e3344d", "High": "#f4743b", "Moderate": "#fbb61a", "Low": "#2ec4b6", "Very low": "#4ea1ff" };
const FACT = { trees: "Tree cover & greenery", water: "Distance to lakes & water", parks: "Distance to parks", buildings: "Building height, mass & shade",
  paving: "Amount of paving & concrete", reflectivity: "Surface colour (reflectivity)", terrain: "Elevation & terrain" };
const T = {
  trees: { name: "Plant trees", color: "#c6f43a", icon: SVG.tree, levels: { 0.1: "+10 % tree cover", 0.2: "+20 % tree cover", 0.3: "+30 % tree cover" },
    note: "only on open grassy ground — never on buildings, roads, footpaths, water, playgrounds or farmland" },
  cool_roofs: { name: "Cool roofs", color: "#ffffff", icon: SVG.roof, levels: { 0.25: "25 % of roofs", 0.5: "50 % of roofs", 1: "all suitable roofs" },
    note: "reflective coating on existing building roofs — mainly cools nights" },
  lakes: { name: "Restore lakes", color: "#ff5fd2", icon: SVG.drop, levels: { 0.5: "restore half", 1: "restore fully" },
    note: "reclaim old lake bed that is now empty land (≥ 0.25 ha) + a tree belt" },
};
const median = (a) => { const s = [...a].sort((x, y) => x - y); return s[Math.floor(s.length / 2)]; };
const km = (a, b) => { const dx = (a[0] - b[0]) * 108.6, dy = (a[1] - b[1]) * 110.6; return Math.hypot(dx, dy); };
const lakhs = (v) => v >= 100 ? `₹${fmt(v / 100, 2)} crore` : v >= 1 ? `₹${fmt(v, 1)} lakh` : `₹${Math.round(v * 1e5).toLocaleString("en-IN")}`;
const dT = (v, d = 2) => (v < -0.0005 ? "−" : v > 0.0005 ? "+" : "") + fmt(Math.abs(v), d) + " °C";

export async function render(el, qs) {
  const [geo, bg] = await Promise.all([wardsGeo(), getJSON("/data/bluegreen.geojson")]);
  const F = geo.features, names = F.map((f) => f.properties.ward_name).sort();
  const pick = qs.get("w") && F.find((f) => f.properties.ward_name === qs.get("w")) ? qs.get("w") : F.find((f) => f.properties.hvi_rank === 1).properties.ward_name;
  html(el, `<div class="page">
    <div class="card" style="display:flex;gap:16px;align-items:center;flex-wrap:wrap;margin-bottom:18px">
      <input type="search" id="q" list="wl" placeholder="Search a ward by name…" style="max-width:420px">
      <datalist id="wl">${names.map((n) => `<option value="${n}">`).join("")}</datalist>
      <div class="chips"><a class="chip" href="#ov">Overview</a><a class="chip" href="#now">What cools it now</a><a class="chip" href="#improve">Improve this ward</a></div>
      <button class="btn" id="dl" style="margin-left:auto">⬇ Download report (CSV)</button>
    </div>
    <div id="body"></div></div>`);
  $$(".chips a.chip", el).forEach((a) => a.onclick = (e) => { e.preventDefault(); $(a.getAttribute("href"))?.scrollIntoView({ behavior: "smooth" }); });
  let map, charts = [];
  const show = async (name) => {
    const f = F.find((x) => x.properties.ward_name === name); if (!f) return;
    const p = f.properties, wid = p.wid;
    history.replaceState(null, "", `#/ward?w=${encodeURIComponent(name)}`);
    let simErr = null;
    const [info, cap] = await Promise.all([getJSON(`/api/ward/${wid}`), fetchJSON(`/api/ward/${wid}/capacity`).catch((e) => {
      simErr = e.message;   // simulator down: show the reason, never invented numbers
      return { max_trees: 0, max_roof_m2: 0, max_lake_ha: 0, open_ground_ha: 0, roof_total_m2: 0, cost_per_tree: 0, cost_per_roof_m2: 0, cost_per_lake_ha: 0 };
    })]);
    const E = info.effects || {}, ctx = E.context || {};
    const [[x0, y0], [x1, y1]] = bbox(f), cen = [(x0 + x1) / 2, (y0 + y1) / 2];
    const near = bg.features.filter((g) => { const [[a, b], [c, d]] = bbox(g); return c > x0 - 0.01 && a < x1 + 0.01 && d > y0 - 0.01 && b < y1 + 0.01; })
      .map((g) => { const [[a, b], [c, d]] = bbox(g); return { g, dist: Math.max(0, km([(a + c) / 2, (b + d) / 2], cen) - Math.sqrt(g.properties.area_ha / 100) / 2) }; })
      .filter((x) => x.g.properties.day_cooling_intensity_k > 0.2)
      .sort((a, b) => (a.g.properties.kind === "lake" ? 0 : 1) - (b.g.properties.kind === "lake" ? 0 : 1) || a.dist - b.dist).slice(0, 7);
    const opts = {}; (info.options || []).forEach((o) => { (opts[o.type] ||= {})[o.level] = o; });

    charts.forEach((c) => c.destroy()); charts = [];
    $("#body").innerHTML = gl(`
      <section id="ov">
      <div class="card" style="margin-bottom:18px;display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:12px">
        <div><h1 style="font-size:28px">${p.ward_name}</h1><div class="muted">${p.Corporation} corporation · ${p.Assembly || ""} · ${fmt(p.area_km2, 1)} km²</div></div>
        <div style="display:flex;gap:10px;align-items:center"><span class="badge" style="background:${CLS[p.hvi_class] || "#555"};color:#1a1423">${p.hvi_class} vulnerability</span>
          <div class="stat" style="padding:10px 16px"><div class="v" style="font-size:24px">#${p.hvi_rank}</div><div class="l" style="margin:0">of 369 (1 = most vulnerable)</div></div></div>
      </div>
      <div class="grid g4">
        <div class="stat"><div class="v c-ember">${fmt(p.day_lst_mean, 1)} °C</div><div class="l">daytime surface temperature (Land Surface Temperature, LST)</div></div>
        <div class="stat"><div class="v c-violet">${fmt(p.night_lst_mean, 1)} °C</div><div class="l">night-time surface temperature</div></div>
        <div class="stat"><div class="v c-amber">${Math.round(p.pop2025).toLocaleString("en-IN")}</div><div class="l">people (2025) · ${Math.round(p.pop_density).toLocaleString("en-IN")} per km²</div></div>
        <div class="stat"><div class="v c-teal">${fmt(p.canopy_cover * 100, 0)} %</div><div class="l">tree canopy cover</div></div>
      </div>
      <div class="card" style="margin-top:18px;padding:0;overflow:hidden;position:relative;height:680px"><div id="wm" style="position:absolute;inset:0"></div>
        <div class="float" style="top:14px;left:14px;padding:12px;width:270px">
          <div class="field" style="margin-bottom:10px"><label>Heat layer</label><div class="seg" id="hl"><button data-k="lst_day_10m" class="on">☀ Day</button><button data-k="lst_night_10m">☾ Night</button><button data-k="">Off</button></div></div>
          <div class="field" style="margin-bottom:8px"><label>Heat opacity <output id="hov">55 %</output></label><input type="range" id="ho" min="0" max="100" value="55"></div>
          <label class="toggle"><input type="checkbox" id="tbg" checked> <span>Existing lakes &amp; parks</span></label>
          <label class="toggle"><input type="checkbox" id="tst" checked> <span>Where improvements are possible <span class="faint" id="stc"></span></span></label>
          <div id="effBox" style="display:none;margin-top:8px"><div class="field" style="margin:0"><label>Predicted cooling from your plan</label>
            <div class="seg" id="ef"><button data-v="d" class="on">☀ Day</button><button data-v="n">☾ Night</button><button data-v="off">Off</button></div></div></div>
          <button class="btn" id="zw" style="margin-top:8px;width:100%;justify-content:center">Zoom to ward</button>
        </div>
        <div class="float" id="hleg" style="bottom:38px;left:14px;padding:10px 14px;width:270px"></div>
        <div class="float maplegend" style="top:14px;right:14px;padding:12px 14px;width:262px;max-height:calc(100% - 28px);overflow-y:auto">
          <div id="lgChange"></div>
          <div class="lg-h">Already there</div>
          <div class="lg-r"><i class="sw" style="background:none;border:2.5px solid #3b82f6"></i>Existing lake (outline)</div>
          <div class="lg-r"><i class="sw" style="background:none;border:2.5px solid #22c55e"></i>Existing park / green space (outline)</div>
          <div class="lg-h" id="lgPossH">Possible places <span class="faint">(where it could go)</span></div>
          <div class="lg-r"><i class="sw" style="background:repeating-linear-gradient(45deg,#c6f43a 0 2px,transparent 2px 6px);border:1.5px solid #c6f43a"></i>Open ground for planting trees</div>
          <div class="lg-r"><i class="sw" style="background:repeating-linear-gradient(-45deg,#ffffff 0 2px,transparent 2px 6px);border:1.5px solid #ffffff"></i>Roofs for cool (white) coating</div>
          <div class="lg-r"><i class="sw" style="background:radial-gradient(#ff5fd2 1.4px,transparent 1.6px) 0 0/6px 6px;border:1.5px solid #ff5fd2"></i>Old lake bed to restore</div>
          <div class="lg-r" style="margin-top:6px"><i class="sw" style="background:none;border:2px dashed #fff"></i>Ward boundary</div>
        </div>
        <div class="float" id="chg" style="display:none;bottom:38px;left:50%;transform:translateX(-50%);padding:9px 16px;font-size:13.5px;white-space:nowrap"></div>
      </div>
      </section>

      <section id="now">
      <div class="section-title"><h2>What cools — and heats — this ward right now</h2>
        <div class="seg" id="en"><button data-v="lst_day" class="on">☀ Day</button><button data-v="lst_night">☾ Night</button></div></div>
      <div class="grid g-side">
        <div class="card"><p class="lead" style="margin-bottom:6px">Effect of each factor on this ward's temperature, compared with a typical place in Bengaluru.
          <span style="color:#4ea1ff">Blue = cooling</span>, <span style="color:#e3344d">red = warming</span>. (From the heat model's SHAP explanation.)</p>
          <div class="chart-box"><canvas id="eff"></canvas></div><div class="note" id="effTxt" style="margin-top:10px"></div></div>
        <div class="card"><h3>Lakes &amp; parks nearby</h3><p class="lead">Measured cooling of the land around each one (daytime satellite data)</p>
          <div class="list-rows" id="near">${near.length ? near.map((x, i) => { const q = x.g.properties; return `<a href="javascript:void 0" data-i="${i}">
            <span>${q.kind === "lake" ? SVG.drop : SVG.tree}</span><span class="grow">${q.name || (q.kind === "lake" ? "Unnamed lake" : "Unnamed park")}
            <small>${fmt(q.area_ha, 1)} ha · ${x.dist < 0.05 ? "inside / next to the ward" : fmt(x.dist, 1) + " km away"}</small></span>
            <span style="text-align:right"><b class="c-teal">−${fmt(q.day_cooling_intensity_k, 1)} °C</b><small>reaches ~${fmt(q.day_cooling_distance_m, 0)} m</small></span></a>`; }).join("")
            : `<div class="note">No lake or park with a measurable cooling effect within ~1 km. This ward depends on street trees — see "Improve this ward".</div>`}</div>
          <p class="small faint" style="margin:10px 0 0">City-wide: lakes cool their surroundings by ~4.6 °C (up to ~400 m), parks by ~0.6 °C (up to ~300 m).</p></div>
      </div>
      </section>

      <section id="improve">
      <div class="section-title"><h2>Improve this ward</h2><span class="small muted">decide how much you can do — see exactly what changes, day and night</span></div>
      <div class="card">
        <div class="seg" id="mode" style="margin-bottom:6px"><button data-m="amount" class="on">I choose the amounts</button><button data-m="budget">I have a budget — find the best mix</button></div>
        <div id="amountBox">${Object.entries(T).map(([k, t]) => {
          const mx = k === "trees" ? cap.max_trees : k === "cool_roofs" ? cap.max_roof_m2 : cap.max_lake_ha;
          const unit = k === "trees" ? "trees" : k === "cool_roofs" ? "m² of roof" : "ha of lake bed";
          const step = k === "trees" ? 1 : k === "cool_roofs" ? 10 : 0.01;
          return `<div class="amt" style="padding:14px 0;border-bottom:1px solid var(--line)">
            <div style="display:flex;justify-content:space-between;gap:12px;flex-wrap:wrap;align-items:baseline">
              <div><b style="font-size:15.5px;display:inline-flex;gap:7px;align-items:center">${t.icon} ${t.name}</b><div class="small muted">${t.note}</div></div>
              ${mx > 0 ? `<span class="small faint">up to ${k === "lakes" ? fmt(mx, 2) : Math.floor(mx).toLocaleString("en-IN")} ${unit} fit in this ward</span>` : ""}</div>
            ${mx > 0 ? `<div style="display:grid;grid-template-columns:1fr 150px;gap:14px;align-items:center;margin-top:10px">
                <input type="range" class="amt-r" data-k="${k}" min="0" max="${mx}" step="${step}" value="0">
                <div style="display:flex;align-items:center;gap:6px"><input type="number" class="amt-n" data-k="${k}" min="0" max="${mx}" step="${step}" value="0" style="width:100%;background:var(--panel2);border:1px solid var(--line2);color:var(--text);border-radius:8px;padding:7px 9px;font-family:inherit"><span class="small muted" style="white-space:nowrap">${k === "trees" ? "trees" : k === "cool_roofs" ? "m²" : "ha"}</span></div></div>
              <div style="display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;margin-top:6px">
                <div class="chips">${[["None", 0], ["¼", 0.25], ["½", 0.5], ["Maximum", 1]].map(([n, f]) => `<button class="chip pre" data-k="${k}" data-f="${f}">${n}</button>`).join("")}</div>
                <span class="small" id="d_${k}"></span></div>`
              : `<p class="small faint" style="margin:8px 0 0">${k === "lakes" ? "Not possible in this ward: no former lake bed here is still open land (it is now built over, paved or a road)." : "No suitable places in this ward."}</p>`}
          </div>`; }).join("")}</div>
        <div id="budgetBox" style="display:none;padding-top:12px">
          <div style="display:flex;gap:14px;align-items:end;flex-wrap:wrap">
            <div class="field" style="margin:0;flex:1;min-width:240px"><label>Budget <output id="bv">₹1 crore</output></label><input type="range" id="bud" min="5" max="1000" step="5" value="100"></div>
            <button class="btn primary" id="opt">Find the best mix</button></div>
          <p class="small faint" style="margin:10px 0 0">The optimiser (Integer Linear Programming, ILP) chooses how many trees, how much roof and which sites give this ward the most cooling for the money (nights weighted 60 %, days 40 %). The amounts it picks appear in "I choose the amounts", so you can adjust them.</p>
        </div>
      </div>
      <div id="impact" style="margin-top:18px"></div>
      </section>

      <div class="section-title"><h2>People and vulnerability</h2></div>
      <div class="grid g3">
        <div class="card"><h3>Vulnerability profile</h3><p class="lead">vs city median (0 = best, 1 = worst)</p><div class="chart-box"><canvas id="rad"></canvas></div></div>
        <div class="card"><h3>What covers the ground</h3><p class="lead">share of the ward's area</p><div class="chart-box"><canvas id="lc"></canvas></div></div>
        <div class="card"><h3>Living with heat</h3><div class="kv" style="margin-top:10px">
          <span>Area in the city's hottest 10 % (night)</span><span>${fmt(p.night_hot_decile_share * 100, 0)} %</span>
          <span>People in those hottest areas</span><span>${Math.round(p.heat_exposed_pop || 0).toLocaleString("en-IN")}</span>
          <span>Residents ≤ 300 m walk from a park/lake</span><span>${fmt(p.park_access_share * 100, 0)} %</span>
          <span>Nearest hospital</span><span>${fmt(p.dist_health_m / 1000, 1)} km</span>
          <span>Aged 65+</span><span>${fmt(p.age65plus * 100, 1)} %</span><span>Under 5</span><span>${fmt(p.under5 * 100, 1)} %</span></div></div>
      </div>`);

    // ------------------------------------------------ map
    map?.remove();
    map = await makeMap($("#wm"), { bounds: bbox(f), padding: { top: 40, bottom: 40, left: 300, right: 290 }, maxZoom: 16, base: "satellite", switcher: true });
    let heat = "lst_day_10m", hop = 0.55, userHop = false, effMode = "d", lastSim = null;
    const setHeat = async () => {
      setRaster(map, heat, hop);
      const L = (await getJSON("/data/layers.json"))[heat];
      $("#hleg").style.display = heat ? "" : "none";
      if (L) $("#hleg").innerHTML = `<div class="legend"><b>${heat.includes("day") ? "Day" : "Night"} surface temperature</b><div class="bar" style="background:linear-gradient(90deg,${L.colors.join(",")})"></div><div class="ends"><span>${fmt(L.vmin, 0)} °C</span><span>${fmt(L.vmax, 0)} °C</span></div></div>`;
      ["bg-fill", "bg-line", "eff", "eff-line", "w-line", "cand", "cand-line", "sites-halo", "sites", "sites-line"].forEach((id) => map.getLayer(id) && map.moveLayer(id));
    };
    map.addSource("bg", { type: "geojson", data: bg });
    map.addLayer({ id: "bg-fill", type: "fill", source: "bg", paint: { "fill-color": "#000", "fill-opacity": 0.01 } });   // invisible, keeps lakes/parks clickable
    map.addLayer({ id: "bg-line", type: "line", source: "bg", paint: { "line-color": ["match", ["get", "kind"], "lake", "#3b82f6", "#22c55e"], "line-width": 2.5 } });
    map.addSource("w", { type: "geojson", data: f });
    map.addLayer({ id: "w-line", type: "line", source: "w", paint: { "line-color": "#ffffff", "line-width": 3, "line-dasharray": [2, 1] } });
    const COLOR = ["match", ["get", "type"], "trees", T.trees.color, "cool_roofs", T.cool_roofs.color, T.lakes.color];
    const feas = await getJSON(`/api/ward/${wid}/feasible`);
    map.addSource("cand", { type: "geojson", data: feas });
    const pat = (name, color, kind) => {          // small repeating pattern images: hatch / dots
      const n = 12, c = document.createElement("canvas"); c.width = c.height = n; const g = c.getContext("2d");
      g.strokeStyle = g.fillStyle = color; g.lineWidth = 2.2;
      if (kind === "dots") { g.beginPath(); g.arc(n / 2, n / 2, 2.2, 0, 7); g.fill(); }
      else { g.beginPath(); const d = kind === "hatch" ? 1 : -1;
        for (let k = -n; k <= 2 * n; k += 6) { g.moveTo(k, d > 0 ? n : 0); g.lineTo(k + n, d > 0 ? 0 : n); } g.stroke(); }
      if (!map.hasImage(name)) map.addImage(name, g.getImageData(0, 0, n, n));
    };
    pat("p-trees", T.trees.color, "hatch"); pat("p-roofs", T.cool_roofs.color, "hatch2"); pat("p-lakes", T.lakes.color, "dots");
    map.addLayer({ id: "cand", type: "fill", source: "cand", paint: { "fill-pattern": ["match", ["get", "type"], "trees", "p-trees", "cool_roofs", "p-roofs", "p-lakes"], "fill-opacity": 0.85 } });
    map.addLayer({ id: "cand-line", type: "line", source: "cand", paint: { "line-color": COLOR, "line-width": 1, "line-opacity": 0.9 } });
    map.addSource("eff", { type: "geojson", data: { type: "FeatureCollection", features: [] } });
    const EFF = (prop) => ["interpolate", ["linear"], ["get", prop], -1.0, "#164e63", -0.5, "#0891b2", -0.2, "#22d3ee", -0.05, "#a5f3fc", 0, "rgba(255,255,255,0)"];
    map.addLayer({ id: "eff", type: "fill", source: "eff", paint: { "fill-color": EFF("d"), "fill-opacity": ["case", ["<", ["get", "d"], -0.005], 0.75, 0] } });
    map.addLayer({ id: "eff-line", type: "line", source: "eff", paint: { "line-color": "#67e8f9", "line-width": 0.6, "line-opacity": ["case", ["<", ["get", "d"], -0.005], 0.8, 0] } });
    map.addSource("sites", { type: "geojson", data: { type: "FeatureCollection", features: [] } });
    map.addLayer({ id: "sites", type: "fill", source: "sites", paint: { "fill-color": COLOR, "fill-opacity": 0.85 } });
    map.addLayer({ id: "sites-halo", type: "line", source: "sites", paint: { "line-color": "#000000", "line-width": 4.5, "line-opacity": 0.6 } });
    map.addLayer({ id: "sites-line", type: "line", source: "sites", paint: { "line-color": ["match", ["get", "type"], "trees", "#4d7c0f", "cool_roofs", "#f97316", "#9d174d"], "line-width": 2.2 } });
    await setHeat();
    map.on("click", "bg-fill", (e) => {
      const q = e.features[0].properties;
      popup(map, e.lngLat, `<div class="pop"><b>${q.name || (q.kind === "lake" ? "Lake" : "Park")}</b><div class="small muted" style="margin-bottom:6px">${q.kind} · ${fmt(q.area_ha, 1)} ha</div>
        ${popRow("Cools surroundings (day)", "−" + fmt(q.day_cooling_intensity_k, 1) + " °C")}${popRow("Cooling reaches", "~" + fmt(q.day_cooling_distance_m, 0) + " m")}
        ${popRow("Night effect", dT(-q.night_cooling_intensity_k, 1))}</div>`);
    });
    map.on("mouseenter", "bg-fill", () => map.getCanvas().style.cursor = "pointer");
    map.on("mouseleave", "bg-fill", () => map.getCanvas().style.cursor = "");
    $$("#hl button").forEach((b) => b.onclick = () => { $$("#hl button").forEach((x) => x.classList.toggle("on", x === b)); heat = b.dataset.k; setHeat(); });
    $("#ho").oninput = (e) => { userHop = true; hop = e.target.value / 100; $("#hov").textContent = e.target.value + " %"; map.getLayer("data") && map.setPaintProperty("data", "raster-opacity", hop); };
    $("#tbg").onchange = (e) => ["bg-fill", "bg-line"].forEach((id) => map.setLayoutProperty(id, "visibility", e.target.checked ? "visible" : "none"));
    $("#tst").onchange = (e) => ["cand", "cand-line", "sites-halo", "sites", "sites-line"].forEach((id) => map.setLayoutProperty(id, "visibility", e.target.checked ? "visible" : "none"));
    const fitWard = () => map.fitBounds(bbox(f), { padding: { top: 40, bottom: 40, left: 300, right: 290 }, maxZoom: 16, duration: 0 });
    $$("#ef button").forEach((b) => b.onclick = () => {
      $$("#ef button").forEach((x) => x.classList.toggle("on", x === b));
      const v = b.dataset.v, vis = v === "off" ? "none" : "visible";
      ["eff", "eff-line"].forEach((id) => map.setLayoutProperty(id, "visibility", vis));
      if (v !== "off") {
        map.setPaintProperty("eff", "fill-color", EFF(v));
        map.setPaintProperty("eff", "fill-opacity", ["case", ["<", ["get", v], -0.005], 0.75, 0]);
        map.setPaintProperty("eff-line", "line-opacity", ["case", ["<", ["get", v], -0.005], 0.8, 0]); effMode = v; legendChange();
      }
    });
    $("#zw").onclick = () => map.fitBounds(bbox(f), { padding: { top: 40, bottom: 40, left: 300, right: 290 }, maxZoom: 16 });
    requestAnimationFrame(() => { map.resize(); fitWard(); });
    map.once("idle", () => { map.resize(); fitWard(); });
    $$("#near a").forEach((a) => a.onclick = () => { const g = near[+a.dataset.i].g; map.fitBounds(bbox(g), { padding: { top: 80, bottom: 80, left: 330, right: 300 }, maxZoom: 16.5 });
      $("#ov").scrollIntoView({ behavior: "smooth" }); });

    // ------------------------------------------------ current effects
    const effChart = (t) => {
      const e = E[t] || {}, ks = Object.keys(FACT).filter((k) => e[k] !== undefined).sort((a, b) => e[a] - e[b]);
      charts.find((c) => c.canvas.id === "eff")?.destroy(); charts = charts.filter((c) => c.canvas.id !== "eff");
      charts.push(chart($("#eff"), { type: "bar", data: { labels: ks.map((k) => FACT[k]), datasets: [{ data: ks.map((k) => e[k]), backgroundColor: ks.map((k) => e[k] < 0 ? "#4ea1ff" : "#e3344d"), borderRadius: 5 }] },
        options: { indexAxis: "y", plugins: { legend: { display: false }, tooltip: { callbacks: { label: (c) => " " + dT(c.raw) } } },
          scales: { x: { grid: { color: COL.line }, title: { display: true, text: "°C compared with a typical place" } }, y: { grid: { display: false }, ticks: { color: COL.text } } } } }));
      const cool = ks.filter((k) => e[k] < -0.05).map((k) => `<b>${FACT[k].toLowerCase()}</b> (${dT(e[k], 1)})`);
      const warm = [...ks].reverse().filter((k) => e[k] > 0.05).map((k) => `<b>${FACT[k].toLowerCase()}</b> (${dT(e[k], 1)})`);
      $("#effTxt").innerHTML = `Compared with a typical place, ${t === "lst_day" ? "by day" : "at night"} ${cool.length ? "this ward is kept cooler by its " + cool.slice(0, 2).join(" and ") : "nothing makes this ward noticeably cooler"}${warm.length ? ", while its " + warm.slice(0, 2).join(" and ") + " make it warmer" : ""}.
        ${ctx.dist_water ? ` The nearest lake or water body is about ${fmt(ctx.dist_water / 1000, 1)} km away; the nearest park about ${fmt(ctx.dist_park / 1000, 1)} km.` : ""}`;
    };
    $$("#en button").forEach((b) => b.onclick = () => { $$("#en button").forEach((x) => x.classList.toggle("on", x === b)); effChart(b.dataset.v); });
    effChart("lst_day");

    // ------------------------------------------------ improve: amounts -> simulation -> impact
    const A = feas.area_ha || {};
    const possible = () => `(${["trees", "cool_roofs", "lakes"].filter((k) => A[k] > 0).map((k) => `${fmt(A[k], 1)} ha ${k === "trees" ? "open ground" : k === "cool_roofs" ? "roofs" : "lake land"}`).join(" · ") || "none"})`;
    let showToken = 0;
    const showSites = async (units) => {
      const tok = ++showToken;
      map.setPaintProperty("cand", "fill-opacity", units.length ? 0.12 : 0.85); map.setPaintProperty("cand-line", "line-opacity", units.length ? 0.15 : 0.9);
      $("#stc").textContent = units.length ? `(${units.length} sites chosen)` : possible();
      const fc = units.length ? await (await fetch("/api/sites", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ units }) })).json()
        : { type: "FeatureCollection", features: [] };
      if (tok === showToken) map.getSource("sites").setData(fc);
    };
    const amt = { trees: 0, cool_roofs: 0, lakes: 0 };
    const maxOf = { trees: cap.max_trees, cool_roofs: cap.max_roof_m2, lakes: cap.max_lake_ha };
    const costOf = { trees: (v) => v * cap.cost_per_tree / 1e5, cool_roofs: (v) => v * cap.cost_per_roof_m2 / 1e5, lakes: (v) => v * cap.cost_per_lake_ha / 1e5 };
    const describe = (k, v) => !v ? "" : k === "trees" ? `≈ ${fmt(v * 30 / 1e4, 2)} ha of new tree canopy · ${lakhs(costOf.trees(v))}`
      : k === "cool_roofs" ? `${(() => { const q = 100 * v / Math.max(cap.max_roof_m2, 1); return q < 1 ? "< 1" : "≈ " + fmt(q, 0); })()} % of this ward's suitable roofs · ${lakhs(costOf.cool_roofs(v))}`
      : `${lakhs(costOf.lakes(v))}`;
    const setAmt = (k, v, fromUser = true, typingIn = null) => {
      v = Math.max(0, Math.min(maxOf[k], +v || 0)); v = k === "trees" ? Math.round(v) : k === "cool_roofs" ? Math.round(v / 10) * 10 : Math.round(v * 100) / 100; amt[k] = v;
      // never rewrite the box the user is typing in (that turned "1000" into "0000"); it is tidied on blur / Enter
      el.querySelectorAll(`.amt-r[data-k=${k}], .amt-n[data-k=${k}]`).forEach((x) => { if (x !== typingIn && +x.value !== v) x.value = v; });
      const d = $(`#d_${k}`); if (d) d.innerHTML = describe(k, v);
      if (fromUser) schedule();
    };
    const legendChange = () => {
      const r = lastSim;
      $("#lgPossH").innerHTML = r && !r.empty ? 'Possible places <span class="faint">(faded)</span>' : 'Possible places <span class="faint">(where it could go)</span>';
      if (!r || r.empty) { $("#lgChange").innerHTML = ""; $("#chg").style.display = "none"; return; }
      const a = r.amounts, mx = effMode === "n" ? r.local.max_night : r.local.max_day, when = effMode === "n" ? "night" : "day";
      const lim = Math.min(-0.1, mx);
      const items = [a.trees ? `<div class="lg-r"><i class="sw" style="background:#c6f43a;border:2px solid #4d7c0f"></i><b>${a.trees.toLocaleString("en-IN")} trees to plant</b></div>` : "",
        a.roof_m2 ? `<div class="lg-r"><i class="sw" style="background:#ffffff;border:2px solid #f97316"></i><b>${a.roof_m2.toLocaleString("en-IN")} m² of roof to coat</b></div>` : "",
        a.lake_ha ? `<div class="lg-r"><i class="sw" style="background:#ff5fd2;border:2px solid #9d174d"></i><b>${fmt(a.lake_ha, 2)} ha of lake to restore</b></div>` : ""].join("");
      $("#lgChange").innerHTML = `<div class="lg-h" style="color:#fbb61a">Your change <span class="faint">(solid shapes)</span></div>${items}
        ${effMode === "off" ? "" : `<div class="lg-h" style="color:#22d3ee">Where it gets cooler — ${when} <span class="faint">(100 m squares)</span></div>
        <div class="lg-r"><i class="sw" style="width:100%;height:12px;background:linear-gradient(90deg,#a5f3fc,#22d3ee,#0891b2,#164e63)"></i></div>
        <div class="lg-r small" style="justify-content:space-between;margin-top:-2px"><span>−0.05 °C</span><span>−0.5 °C</span><span>${dT(Math.min(mx, -1), 1)}</span></div>
        <div class="small faint" style="margin:2px 0 4px">Strongest: <b style="color:#22d3ee">${dT(mx)}</b> · ${fmt(r.area_ha[effMode === "n" ? "night" : "day"]["0.1"], 0)} ha cooler by ≥ 0.1 °C · click a square for its value</div>`}
        <div style="border-bottom:1px solid var(--line);margin:8px 0 2px"></div>`;
      $("#chg").style.display = "";
      $("#chg").innerHTML = `<b style="color:#fbb61a">Your change</b> → day <b style="color:#22d3ee">${dT(r.local.max_day)}</b> · night <b style="color:#22d3ee">${dT(r.local.max_night)}</b> at best · ward average ${dT(r.ward.dT_day)} / ${dT(r.ward.dT_night)}`;
    };
    map.on("click", "eff", (e) => {
      const q = e.features[0].properties; if (q.d > -0.005 && q.n > -0.005) return;
      popup(map, e.lngLat, `<div class="pop"><b>This 100 m square</b>${popRow("Day temperature change", dT(q.d))}${popRow("Night temperature change", dT(q.n))}
        <div class="small muted" style="margin-top:6px">${q.in ? "inside the ward" : "neighbouring area (spill-over)"}</div></div>`);
    });
    let timer = null, runToken = 0;
    const schedule = () => { clearTimeout(timer); timer = setTimeout(simulate, 350); };
    const simulate = async (pre = null) => {
      const tok = ++runToken;
      let r = pre;
      if (!r) {
        try { r = await fetchJSON(`/api/ward/${wid}/simulate`, { n_trees: amt.trees, roof_m2: amt.cool_roofs, lake_ha: amt.lakes }); }
        catch (e) { if (tok === runToken) renderImpact({ error: e.message }); return; }
      }
      if (tok !== runToken) return;
      const wasEmpty = !lastSim || lastSim.empty; lastSim = r;
      renderImpact(r);
      map.getSource("eff").setData(r.cells || { type: "FeatureCollection", features: [] });
      if (!userHop) {   // fade the background heat map while a change is shown, so the change stands out
        hop = r.empty ? 0.55 : 0.25; $("#ho").value = hop * 100; $("#hov").textContent = Math.round(hop * 100) + " %";
        map.getLayer("data") && map.setPaintProperty("data", "raster-opacity", hop);
      }
      legendChange();
      if (!r.empty && (wasEmpty || pre)) {   // bring the change into view
        const fc = r.cells.features; let x0 = 180, y0 = 90, x1 = -180, y1 = -90;
        fc.forEach((q) => q.geometry.coordinates[0].forEach(([x, y]) => { x0 = Math.min(x0, x); y0 = Math.min(y0, y); x1 = Math.max(x1, x); y1 = Math.max(y1, y); }));
        const [[a0, b0], [a1, b1]] = bbox(f);
        map.fitBounds([[Math.min(x0, a0), Math.min(y0, b0)], [Math.max(x1, a1), Math.max(y1, b1)]], { padding: { top: 40, bottom: 70, left: 300, right: 290 }, maxZoom: 16 });
      }
      $("#effBox").style.display = r.empty ? "none" : "";
      showSites(r.units || []);
    };
    const arrow = (b, d) => `${fmt(b, 2)} °C → <b>${fmt(b + d, 2)} °C</b>`;
    const renderImpact = (r) => {
      if (r.error) { $("#impact").innerHTML = `<div class="note" style="border-color:var(--ember)"><b>The simulator could not run.</b> ${String(r.error).replace(/</g, "&lt;")}</div>`; return; }
      if (r.empty) { $("#impact").innerHTML = `<div class="note">Move a slider (or press a preset) above to see what would change in this ward — day and night temperatures, the area that gets cooler, who benefits, and the cost.</div>`; return; }
      const W = r.ward, P = r.people, Ar = r.area_ha, X = r.extras;
      const parts = [r.amounts.trees ? `${r.amounts.trees.toLocaleString("en-IN")} trees` : "", r.amounts.roof_m2 ? `${r.amounts.roof_m2.toLocaleString("en-IN")} m² of cool roof` : "", r.amounts.lake_ha ? `${fmt(r.amounts.lake_ha, 2)} ha of lake restored` : ""].filter(Boolean).join(" + ");
      $("#impact").innerHTML = gl(`
        <div class="card" style="border-color:var(--ember)"><div style="display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap"><h2>What happens if you do this</h2><button class="btn" id="seeMap">See it on the map ↑</button></div>
          <p class="lead" style="margin-bottom:14px">${parts} in ${p.ward_name} — total cost <b class="c-amber">${lakhs(r.cost_lakh)}</b></p>
          <div class="grid g4">
            <div class="stat"><div class="l" style="margin:0 0 4px">Ward average — day</div><div class="v c-ember" style="font-size:26px">${dT(W.dT_day)}</div><div class="l">${arrow(W.day_before, W.dT_day)}</div></div>
            <div class="stat"><div class="l" style="margin:0 0 4px">Ward average — night</div><div class="v c-violet" style="font-size:26px">${dT(W.dT_night)}</div><div class="l">${arrow(W.night_before, W.dT_night)}</div></div>
            <div class="stat"><div class="l" style="margin:0 0 4px">Strongest local cooling — day</div><div class="v c-teal" style="font-size:26px">${dT(r.local.max_day)}</div><div class="l">at the new trees / roofs themselves</div></div>
            <div class="stat"><div class="l" style="margin:0 0 4px">Strongest local cooling — night</div><div class="v c-blue" style="font-size:26px">${dT(r.local.max_night)}</div><div class="l">at the new trees / roofs themselves</div></div>
          </div>
          <div class="grid g3" style="margin-top:16px">
            <div class="card" style="background:var(--panel2)"><h3>Area that gets cooler</h3>
              <table class="t" style="margin-top:8px"><thead><tr><th>Cooler by at least</th><th>Day</th><th>Night</th></tr></thead><tbody>
                ${["0.1", "0.5", "1.0"].map((k) => `<tr><td>${k} °C</td><td>${fmt(Ar.day[k], 0)} ha</td><td>${fmt(Ar.night[k], 0)} ha</td></tr>`).join("")}</tbody></table>
              <p class="small muted" style="margin:10px 0 0">${fmt(Ar.in_ward, 0)} ha inside the ward${Ar.outside_ward ? ` and ${fmt(Ar.outside_ward, 0)} ha in neighbouring areas (cooling spills over)` : ""}. Blue squares on the map show where.</p></div>
            <div class="card" style="background:var(--panel2)"><h3>Who benefits</h3><div class="kv" style="margin-top:8px">
              <span>People living where it gets ≥ 0.1 °C cooler</span><span>${P.benefit.toLocaleString("en-IN")}</span>
              <span>… of whom children under 5</span><span>${P.children_u5.toLocaleString("en-IN")}</span>
              <span>… of whom aged 65+</span><span>${P.elderly_65.toLocaleString("en-IN")}</span>
              <span>People in the city's hottest night areas (this ward)</span><span>${P.hot_night_before.toLocaleString("en-IN")} → ${P.hot_night_after.toLocaleString("en-IN")}</span></div></div>
            <div class="card" style="background:var(--panel2)"><h3>Nearby wards that also cool</h3>
              ${r.neighbours.length ? `<div class="list-rows" style="margin-top:6px">${r.neighbours.slice(0, 5).map((n) => `<a href="#/ward?w=${encodeURIComponent(n.ward)}"><span class="grow">${n.ward}<small>${fmt(n.cooled_ha, 0)} ha cooler</small></span><span class="small">day ${dT(n.dT_day, 2)}<br>night ${dT(n.dT_night, 2)}</span></a>`).join("")}</div>`
                : `<p class="small muted" style="margin-top:8px">The effect stays inside this ward.</p>`}
              <h3 style="margin-top:14px">Other benefits (indicative)</h3><div class="kv" style="margin-top:6px">
              ${X.co2_t_per_yr ? `<span>CO₂ absorbed by the trees</span><span>${fmt(X.co2_t_per_yr, 1)} t / year</span>` : ""}
              ${X.ac_kwh_per_yr ? `<span>A/C electricity saved, if the top floors are air-conditioned</span><span>${fmt(X.ac_kwh_per_yr / 1000, 0)} MWh / year</span>` : ""}
              ${!X.co2_t_per_yr && !X.ac_kwh_per_yr ? "<span>—</span><span></span>" : ""}</div></div>
          </div>
          <p class="small faint" style="margin:14px 0 0">How this is computed: your amounts are placed on this ward's feasible sites (best-cooling places first), the land-surface features are changed
            (tree cover, paving, greenness, roof reflectivity, water, and the surrounding 300–500 m), and the trained day and night heat models are re-run for every 100 m cell within 600 m.
            These are model estimates of surface temperature (Land Surface Temperature, LST), not air temperature; the models were checked against real land-cover changes (r = 0.73).</p>
        </div>`);
    };
    $("#impact").addEventListener("click", (e) => { if (e.target.id === "seeMap") $("#wm").scrollIntoView({ behavior: "smooth", block: "center" }); });
    el.querySelectorAll(".amt-r").forEach((x) => x.oninput = () => setAmt(x.dataset.k, x.value));
    el.querySelectorAll(".amt-n").forEach((x) => {
      x.oninput = () => setAmt(x.dataset.k, x.value, true, x);                       // live: slider + estimate follow
      x.onchange = () => setAmt(x.dataset.k, x.value, false);                         // blur / Enter: tidy the number
      x.onkeydown = (e) => { if (e.key === "Enter") x.blur(); };
    });
    el.querySelectorAll(".pre").forEach((b) => b.onclick = () => setAmt(b.dataset.k, maxOf[b.dataset.k] * +b.dataset.f));
    $$("#mode button").forEach((b) => b.onclick = () => {
      $$("#mode button").forEach((x) => x.classList.toggle("on", x === b));
      $("#amountBox").style.display = b.dataset.m === "amount" ? "" : "none"; $("#budgetBox").style.display = b.dataset.m === "budget" ? "" : "none";
    });
    $("#bud").oninput = (e) => $("#bv").textContent = lakhs(+e.target.value);
    $("#opt").onclick = async () => {
      $("#opt").disabled = true; $("#opt").textContent = "Optimising…";
      let r;
      try { r = await fetchJSON(`/api/ward/${wid}/plan`, { budget_lakh: +$("#bud").value }); }
      catch (e) { renderImpact({ error: e.message }); $("#opt").disabled = false; $("#opt").textContent = "Find the best mix"; return; }
      const a = r.sim?.amounts || {};
      setAmt("trees", a.trees || 0, false); setAmt("cool_roofs", a.roof_m2 || 0, false); setAmt("lakes", a.lake_ha || 0, false);
      if (r.sim) await simulate(r.sim);
      $("#opt").disabled = false; $("#opt").textContent = "Find the best mix";
      $("#impact").scrollIntoView({ behavior: "smooth", block: "start" });
    };
    renderImpact(simErr ? { error: simErr } : { empty: true });

    // ------------------------------------------------ people charts
    charts.push(chart($("#rad"), { type: "radar", data: { labels: DIMS.map((d) => d[1]), datasets: [
      { label: p.ward_name, data: DIMS.map((d) => p[d[0]]), borderColor: COL.ember, backgroundColor: "rgba(244,116,59,.25)", pointBackgroundColor: COL.ember },
      { label: "City median", data: DIMS.map((d) => median(F.map((x) => x.properties[d[0]]))), borderColor: COL.muted, backgroundColor: "rgba(165,157,182,.08)", borderDash: [5, 4], pointRadius: 0 }] },
      options: { scales: { r: { min: 0, max: 1, grid: { color: COL.line }, angleLines: { color: COL.line }, pointLabels: { color: COL.text, font: { size: 12 } }, ticks: { display: false } } }, plugins: { legend: { position: "bottom" } } } }));
    charts.push(chart($("#lc"), { type: "bar", data: { labels: LC.map((l) => l[1]), datasets: [{ data: LC.map((l) => (p[l[0]] || 0) * 100), backgroundColor: LC.map((l) => l[2]), borderRadius: 6 }] },
      options: { indexAxis: "y", plugins: { legend: { display: false }, tooltip: { callbacks: { label: (c) => ` ${fmt(c.raw, 1)} %` } } }, scales: { x: { max: 100, grid: { color: COL.line } }, y: { grid: { display: false }, ticks: { color: COL.text } } } } }));
    $("#dl").onclick = () => {
      const rows = Object.entries(p).map(([k, v]) => `"${k}","${String(v).replace(/"/g, '""')}"`);
      const a = document.createElement("a"); a.href = URL.createObjectURL(new Blob(["indicator,value\n" + rows.join("\n")], { type: "text/csv" }));
      a.download = `ward_report_${p.ward_name.replace(/\W+/g, "_")}.csv`; a.click();
    };
  };
  $("#q").addEventListener("change", (e) => show(e.target.value));
  $("#q").addEventListener("keydown", (e) => { if (e.key === "Enter") { const m = names.find((n) => n.toLowerCase().includes(e.target.value.toLowerCase())); if (m) { e.target.value = m; show(m); } } });
  $("#q").value = pick;
  await show(pick);
  return () => { charts.forEach((c) => c.destroy()); map?.remove(); };
}
