import { html, $, $$, gl, table, fmt, chart, hbar, COL, makeMap, setRaster, legendHTML } from "../core.js";

const MEANING = {
  "NDVI": (b) => `Greenness (NDVI) above <b>${fmt(b, 2)}</b> starts to cool the surface noticeably.`,
  "Imperviousness": (b) => `Once more than <b>${fmt(b * 100, 0)} %</b> of the ground is paved or built, heating changes pace.`,
  "Sky view factor": (b) => `Openness to the sky (SVF) changes its effect at <b>${fmt(b, 2)}</b>.`,
  "Water fraction (500 m)": (b) => `Even <b>${fmt(b * 100, 1)} %</b> water within 500 m already makes a difference.`,
  "Building volume density": (b) => `Building mass beyond <b>${fmt(b, 1)} m³/m²</b> changes how much heat is stored.`,
};

export async function render(el) {
  let tgt = "lst_day";
  html(el, `<div class="page">
    <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:18px;flex-wrap:wrap;gap:12px">
      <p class="muted" style="margin:0;max-width:760px">A machine-learning model (XGBoost) learned how temperature depends on each factor; SHAP then measures how
        much each factor pushes temperature up or down. Models were trained only on <b>observed</b> satellite temperatures.</p>
      <div class="seg" id="t"><button data-v="lst_day" class="on">☀ Day</button><button data-v="lst_night">☾ Night</button></div>
    </div>
    <div class="grid g-side">
      <div class="card"><h2>What matters most</h2><p class="lead">Average effect on surface temperature (°C) — longer bar, bigger influence</p>
        <div class="chart-box tall"><canvas id="imp"></canvas></div></div>
      <div class="grid" style="align-content:start">
        <div class="stat"><div class="dot bg-violet"></div><div class="v c-violet" id="r2x">—</div><div class="l" id="r2xl"></div></div>
        <div class="stat"><div class="dot bg-teal"></div><div class="v c-teal" id="r2m">—</div><div class="l" id="r2ml"></div></div>
        <div class="note" id="story"></div>
      </div>
    </div>
    <div class="section-title"><h2>Tipping points</h2><span class="small muted">where a factor's effect changes sharply</span></div>
    <div class="grid g3" id="thr"></div>
    <div class="section-title"><h2>Main cause of heat, place by place</h2></div>
    <div class="grid g-side">
      <div class="card" style="padding:0;overflow:hidden;height:460px;position:relative"><div id="dm" style="position:absolute;inset:0"></div></div>
      <div class="card" id="dleg"></div>
    </div>
  </div>`);
  const [imp, thr, cmp, gw] = await Promise.all([table("shap_global_importance.csv"), table("shap_thresholds.csv"),
    table("drivers_model_comparison_100m.csv"), table("drivers_ols_gwr_mgwr.csv")]);
  const map = await makeMap($("#dm"));
  let ch;
  const draw = async () => {
    const d = imp.filter((r) => r.target === tgt).sort((a, b) => b.mean_abs_shap - a.mean_abs_shap).slice(0, 10);
    ch?.destroy();
    ch = chart($("#imp"), hbar(d.map((r) => r.label), d.map((r) => r.mean_abs_shap),
      d.map((_, i) => i < 3 ? (tgt === "lst_day" ? COL.ember : COL.violet) : COL.grey), { unit: " °C", xTitle: "mean |SHAP| (°C)" }));
    const x = cmp.find((r) => r.target === tgt && r.model === "XGBoost" && String(r.cv).startsWith("spatial"));
    const o = gw.find((r) => r.target === tgt && r.unit === "wards" && r.model === "OLS"), m = gw.find((r) => r.target === tgt && r.unit === "wards" && r.model === "MGWR");
    $("#r2x").textContent = x ? fmt(x.r2 * 100, 0) + " %" : "—";
    $("#r2xl").innerHTML = gl(`of the ${tgt === "lst_day" ? "day" : "night"}-time temperature pattern explained by the model (R², tested on areas it never saw)`);
    $("#r2m").textContent = m ? `${fmt(o.r2, 2)} → ${fmt(m.r2, 2)}` : "—";
    $("#r2ml").innerHTML = gl("ward-level R²: one city-wide rule (OLS) vs rules that vary by place (MGWR) — effects differ across the city");
    $("#story").innerHTML = gl(tgt === "lst_day"
      ? "<b>By day</b>, built-up surfaces (NDBI, paving) heat up and tree canopy within 300 m cools. The biggest lever is greening."
      : "<b>At night</b>, the mass of buildings, low ground (cool air drains away from it less) and dark surfaces keep areas warm. Cool roofs and openness help.");
    const t = thr.filter((r) => r.target === tgt && r.breakpoint !== null).slice(0, 6);
    $("#thr").innerHTML = gl(t.map((r) => `<div class="card"><div class="small muted" style="margin-bottom:6px">${r.feature}</div>
      <div style="font-size:26px;font-weight:800" class="c-amber">${fmt(r.breakpoint, r.breakpoint < 1 ? 2 : 1)}</div>
      <p class="small" style="margin:6px 0 0">${(MEANING[r.feature] || ((b) => `The effect of ${r.feature.toLowerCase()} changes at <b>${fmt(b, 2)}</b>.`))(r.breakpoint)}</p></div>`).join("")
      || `<div class="note">No clear tipping points for this time of day.</div>`);
    const key = tgt === "lst_day" ? "dominant_lst_day" : "dominant_lst_night";
    setRaster(map, key, 0.85);
    $("#dleg").innerHTML = gl(`<h2>Reading the map</h2><p class="lead">Each place is coloured by the factor that raises (or lowers) its
      ${tgt === "lst_day" ? "daytime" : "night-time"} temperature the most.</p>${await legendHTML(key)}
      <p class="small muted" style="margin-top:14px">"2-D surface" = paving, greenness and water indices; "3-D form" = building height, volume and openness to the sky.</p>`);
  };
  $$("#t button").forEach((b) => b.onclick = () => { $$("#t button").forEach((x) => x.classList.toggle("on", x === b)); tgt = b.dataset.v; draw(); });
  await draw();
  return () => { ch?.destroy(); map.remove(); };
}
