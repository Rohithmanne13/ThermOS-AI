import { html, $, $$, gl, table, jtable, getJSON, fmt, chart, hbar, COL } from "../core.js";

const TABS = [["lst", "Temperature retrieval"], ["sr", "10 m maps"], ["lulc", "Land cover"], ["drv", "Heat-cause models"], ["lcz", "Climate zones"], ["all", "All result tables"]];
const SRN = { day_swinir: "Guided SwinIR (ours)", day_resnet_ensemble: "Guided ResNet (ours)", day_resnet_no3d: "Ours without 3-D data", rf: "Random forest",
  tsharp: "TsHARP (classic)", atprk: "ATPRK (classic)", bicubic: "Bicubic interpolation", distrad: "DisTrad (classic)" };

export async function render(el) {
  html(el, `<div class="page"><p class="muted" style="margin:0 0 16px;max-width:820px">There was no field campaign, so every result was checked against
    independent satellites, official products and physical common sense. Here is how well each step holds up.</p>
    <div class="tabs" id="tabs">${TABS.map(([k, n], i) => `<button data-k="${k}" class="${i ? "" : "on"}">${n}</button>`).join("")}</div><div id="tab"></div></div>`);
  let charts = [];
  const clear = () => { charts.forEach((c) => c.destroy()); charts = []; };
  const T = {
    async lst() {
      const [m, v] = await Promise.all([table("lst_method_comparison.csv"), jtable("lst_validation_summary.json")]);
      const nm = (s) => s.startsWith("single") ? "Our method (single-channel)" : s.startsWith("split") ? "Split-window" : "Mono-window";
      const d = m.sort((a, b) => a.mean_rmse_k - b.mean_rmse_k);
      $("#tab").innerHTML = gl(`<div class="grid g-side"><div class="card"><h2>Error against the official United States Geological Survey (USGS) product</h2>
        <p class="lead">Root Mean Square Error (RMSE) in °C over 116 Landsat scenes — lower is better</p><div class="chart-box"><canvas id="c1"></canvas></div></div>
        <div class="grid" style="align-content:start">
          <div class="stat"><div class="v c-teal">+${fmt(v.lake_check?.median_water_minus_air_k, 1)} °C</div><div class="l">lake water vs air temperature — water's known physics checks out</div></div>
          <div class="stat"><div class="v c-violet">r = ${fmt(v.vs_modis_terra?.median_r, 2)}</div><div class="l">pattern match with NASA's MODIS satellite on the same days</div></div>
          <div class="stat"><div class="v c-amber">r = ${fmt(v.vs_ecostress?.median_r_dt5h, 2)}</div><div class="l">pattern match with ECOSTRESS (a few hours apart)</div></div></div></div>
        <p class="note" style="margin-top:16px">MODIS reads about ${fmt(v.vs_modis_terra?.median_bias_k, 1)} °C cooler than Landsat, but the official product shows the same gap — it is a known difference between the sensors, not an error in our method.</p>`);
      charts.push(chart($("#c1"), hbar(d.map((r) => nm(r.method)), d.map((r) => r.mean_rmse_k), d.map((r) => r.method.startsWith("single") ? COL.ember : COL.grey), { unit: " °C" })));
    },
    async sr() {
      const b = (await table("sr_day_benchmark.csv")).filter((r) => r.holdout === "spatial" && SRN[r.method]).sort((a, c) => a.rmse - c.rmse);
      const n = (await table("sr_night_benchmark.csv")).filter((r) => r.holdout === "spatial");
      const ours = n.find((r) => r.method === "night_resnet"), bic = n.find((r) => r.method === "bicubic");
      $("#tab").innerHTML = gl(`<div class="grid g-side"><div class="card"><h2>Sharpening to 10 m: our method vs alternatives</h2>
        <p class="lead">Error on areas the model never saw during training (RMSE, °C) — lower is better</p><div class="chart-box tall"><canvas id="c1"></canvas></div></div>
        <div class="grid" style="align-content:start">
          <div class="stat"><div class="v c-ember">${fmt(b[0].rmse, 2)} °C</div><div class="l">typical daytime error — half that of simple interpolation (${fmt(b.find((r) => r.method === "bicubic").rmse, 2)} °C)</div></div>
          <div class="stat"><div class="v c-violet">${fmt(ours?.rmse, 2)} °C</div><div class="l">night error (interpolation: ${fmt(bic?.rmse, 2)} °C) — night heat is smooth, so the gain is smaller</div></div>
          <div class="note">How it learns without 10 m "truth": the model learns to go from 1 km to 100 m on real Landsat data, then applies the same step from 100 m to 10 m. A physics rule makes sure the sharp map always averages back to what the satellite saw.</div></div></div>
        <div class="card" style="margin-top:18px"><h3>One test area, compared</h3><p class="lead">Coarse input → each method → the real satellite image</p><img class="figure" src="/fig/fig06_sr_examples.png" alt="Super-resolution examples"></div>`);
      charts.push(chart($("#c1"), hbar(b.map((r) => SRN[r.method]), b.map((r) => r.rmse), b.map((r) => r.method.startsWith("day_") ? COL.ember : COL.grey), { unit: " °C" })));
    },
    async lulc() {
      const [a, h, s] = await Promise.all([table("lulc_accuracy_summary.csv"), table("lulc_accuracy_human_validation.csv"), jtable("lulc_summary.json")]);
      const order = ["SVM", "HBC", "MLC", "UNET", "RF"], NM = { SVM: "Support Vector Machine (SVM)", HBC: "Hybrid Bayesian", MLC: "Maximum likelihood", UNET: "U-Net (deep learning)", RF: "Random forest" };
      const vv = s.vhr_validation || {};
      $("#tab").innerHTML = gl(`<div class="grid g-side"><div class="card"><h2>Land Use / Land Cover (LULC) accuracy</h2>
        <p class="lead">Overall Accuracy (OA) of five classifiers on two kinds of test points</p><div class="chart-box tall"><canvas id="c1"></canvas></div></div>
        <div class="grid" style="align-content:start">
          <div class="stat"><div class="v c-ember">${fmt(vv.all?.oa * 100, 1)} %</div><div class="l">on 545 independent points checked against sharp satellite photos (best map)</div></div>
          <div class="stat"><div class="v c-teal">${fmt(vv.confident_only?.oa * 100, 1)} %</div><div class="l">on the ${vv.confident_only?.n} points where the photo is unambiguous</div></div>
          <div class="note">The main mix-up is grass vs trees and scrub. The heat analyses use a separate tree-height dataset, so they are not affected. The independent points were interpreted with AI assistance (disclosed); you can re-check them on the <a href="#/label">Help validate</a> page.</div></div></div>`);
      charts.push(chart($("#c1"), { type: "bar", data: { labels: order.map((k) => NM[k]), datasets: [
        { label: "Test points from map agreement (optimistic)", data: order.map((k) => (a.find((r) => r.model === k)?.oa || 0) * 100), backgroundColor: COL.grey, borderRadius: 5 },
        { label: "Independent photo-checked points", data: order.map((k) => (h.find((r) => r.model === k)?.oa || 0) * 100), backgroundColor: COL.ember, borderRadius: 5 }] },
        options: { indexAxis: "y", plugins: { legend: { position: "bottom" } }, scales: { x: { min: 0, max: 100, grid: { color: COL.line }, title: { display: true, text: "Overall Accuracy (%)" } }, y: { grid: { display: false }, ticks: { color: COL.text } } } } }));
    },
    async drv() {
      const c = await table("drivers_model_comparison_100m.csv");
      const models = ["OLS", "RF", "XGBoost"], NM = { OLS: "Linear regression (OLS)", RF: "Random forest", XGBoost: "XGBoost" };
      const val = (t, m, cv) => (c.find((r) => r.target === t && r.model === m && String(r.cv).startsWith(cv))?.r2 || 0) * 100;
      $("#tab").innerHTML = gl(`<div class="card"><h2>How well the models explain surface temperature</h2>
        <p class="lead">Share of the pattern explained (R², %) when tested on whole areas the model never saw (spatial blocks, 4 km)</p><div class="chart-box tall"><canvas id="c1"></canvas></div>
        <p class="note">Testing on unseen <b>areas</b> (not random pixels) avoids over-optimistic scores, because neighbouring pixels are very similar. Night patterns are harder to predict from land features alone.</p></div>`);
      charts.push(chart($("#c1"), { type: "bar", data: { labels: models.map((m) => NM[m]), datasets: [
        { label: "Day", data: models.map((m) => val("lst_day", m, "spatial")), backgroundColor: COL.ember, borderRadius: 5 },
        { label: "Night", data: models.map((m) => val("lst_night", m, "spatial")), backgroundColor: COL.violet, borderRadius: 5 }] },
        options: { plugins: { legend: { position: "bottom" } }, scales: { y: { min: 0, max: 100, grid: { color: COL.line }, title: { display: true, text: "R² (%)" } }, x: { grid: { display: false }, ticks: { color: COL.text } } } } }));
    },
    async lcz() {
      const txt = await (await fetch("/data/tables/lcz_cnn_ablation.csv")).text();
      const L = txt.trim().split(/\r?\n/).map((l) => l.split(","));
      const heads = L[0].slice(1).filter((_, i) => i % 2 === 0), oa = L.find((r) => r[0] === "oa").slice(1).filter((_, i) => i % 2 === 0).map(Number);
      const NM = (s) => s.includes("ssl4eo") ? "Foundation model (SSL4EO)" : s.includes("3d") ? "ImageNet start + 3-D data" : s.includes("imagenet") ? "ImageNet start" : "Trained from scratch";
      $("#tab").innerHTML = gl(`<div class="grid g-side"><div class="card"><h2>Local Climate Zone (LCZ) mapping</h2>
        <p class="lead">Overall Accuracy (OA, %) of four deep-learning (CNN) variants, averaged over 5 test folds</p><div class="chart-box"><canvas id="c1"></canvas></div></div>
        <div class="grid" style="align-content:start"><div class="stat"><div class="v c-ember">${fmt(Math.max(...oa) * 100, 0)} %</div><div class="l">best: a model pre-trained on millions of satellite images (foundation model)</div></div>
        <div class="stat"><div class="v c-teal">+5 pts</div><div class="l">adding Sentinel-1 radar data to the random-forest map (88 → 93 %)</div></div></div></div>`);
      charts.push(chart($("#c1"), hbar(heads.map(NM), oa.map((x) => x * 100), heads.map((h) => h.includes("ssl4eo") ? COL.ember : COL.grey), { unit: " %", max: 100 })));
    },
    async all() {
      const t = await getJSON("/api/tables");
      $("#tab").innerHTML = gl(`<div class="card"><h2>All ${t.length} result tables</h2><p class="lead">Every number on this site comes from these files (CSV / JSON)</p>
        <div class="grid g3" style="gap:6px 18px">${t.map((n) => `<a href="/data/tables/${n}" download>${n}</a>`).join("")}</div></div>`);
    },
  };
  const show = async (k) => { clear(); $("#tab").innerHTML = `<div class="loading"><div class="spinner"></div></div>`; await T[k](); };
  $$("#tabs button").forEach((b) => b.onclick = () => { $$("#tabs button").forEach((x) => x.classList.toggle("on", x === b)); show(b.dataset.k); });
  await show("lst");
  return clear;
}
