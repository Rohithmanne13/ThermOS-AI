import { html, $, $$, gl, makeMap, setRaster, legendHTML, layersMeta, LAYER_INFO, GROUPS, wardsGeo, popup, popRow, fmt, getJSON } from "../core.js";

const SHOWN = ["heat", "land", "form", "drivers", "people", "plan"];

export async function render(el, qs) {
  const meta = await layersMeta();
  const keys = Object.keys(LAYER_INFO).filter((k) => meta[k]);
  let A = qs.get("layer") && meta[qs.get("layer")] ? qs.get("layer") : "lst_day_10m";
  let B = "lst_night_10m", opacity = 0.7, compare = false, wardsOn = true;

  const groups = SHOWN.map((g) => {
    const items = keys.filter((k) => LAYER_INFO[k][2] === g);
    if (!items.length) return "";
    return `<div class="layer-group"><div class="gt">${GROUPS[g]}</div>${items.map((k) =>
      `<button class="layer-item" data-k="${k}">${LAYER_INFO[k][0]}<small>${LAYER_INFO[k][1]}</small></button>`).join("")}</div>`;
  }).join("");
  const opts = keys.map((k) => `<option value="${k}">${LAYER_INFO[k][0]}</option>`).join("");

  html(el, `<div class="mapwrap">
    <div class="map" id="mapA"></div>
    <div class="map" id="mapB" style="display:none"></div>
    <div class="swipe" id="swipe" style="display:none"></div>
    <div class="swipe-label" id="labA" style="display:none;left:356px"></div>
    <div class="swipe-label" id="labB" style="display:none;right:330px"></div>
    <div class="float left">
      <h3>Layers</h3>
      <p class="small muted" style="margin:0 0 6px">Pick a map. Tip: click a ward for its numbers.</p>
      <div id="layerList">${groups}</div>
      <div style="border-top:1px solid var(--line);margin-top:10px;padding-top:12px">
        <div class="field"><label>Heat layer opacity <output id="opv">70 %</output></label><input type="range" id="op" min="0" max="100" value="70"></div>
        <label class="toggle"><input type="checkbox" id="wards" checked> Show ward boundaries</label>
        <label class="toggle"><input type="checkbox" id="bgt"> Show existing <span style="color:#6aa8ff">lakes</span> &amp; <span style="color:#3fc47a">parks</span></label>
        <label class="toggle"><input type="checkbox" id="cmp"> Compare two layers (swipe)</label>
        <div id="cmpBox" style="display:none;margin-top:8px"><div class="field"><label>Right-hand layer</label><select id="selB">${opts}</select></div></div>
      </div>
    </div>
    <div class="float right" id="legendBox"></div>
  </div>`);

  const PAD = innerWidth > 820 ? { top: 30, bottom: 30, left: 370, right: 330 } : 20;
  const [mA, mB] = await Promise.all([makeMap($("#mapA"), { padding: PAD, base: "satellite", switcher: true }), makeMap($("#mapB"), { nav: false, padding: PAD, base: "satellite" })]);
  const geo = await wardsGeo();
  const addWards = (m) => {
    m.addSource("wards", { type: "geojson", data: geo });
    m.addLayer({ id: "wards-fill", type: "fill", source: "wards", paint: { "fill-color": "#fff", "fill-opacity": 0 } });
    m.addLayer({ id: "wards-line", type: "line", source: "wards", paint: { "line-color": "#ffffff", "line-opacity": 0.35, "line-width": 0.6 } });
  };
  addWards(mA);
  mA.addSource("bg", { type: "geojson", data: await getJSON("/data/bluegreen.geojson") });
  mA.addLayer({ id: "bg-fill", type: "fill", source: "bg", layout: { visibility: "none" }, paint: { "fill-color": ["match", ["get", "kind"], "lake", "#2f7cf6", "#1f9d55"], "fill-opacity": 0.55 } });
  mA.addLayer({ id: "bg-line", type: "line", source: "bg", layout: { visibility: "none" }, paint: { "line-color": ["match", ["get", "kind"], "lake", "#9fd3ff", "#8af0a8"], "line-width": 1.4 } });
  mA.on("click", "bg-fill", (e) => {
    const q = e.features[0].properties;
    popup(mA, e.lngLat, `<div class="pop"><b>${q.name || (q.kind === "lake" ? "Lake" : "Park")}</b>${popRow("Cools surroundings by day", "−" + fmt(q.day_cooling_intensity_k, 1) + " °C")}${popRow("Cooling reaches", "~" + fmt(q.day_cooling_distance_m, 0) + " m")}</div>`);
  });
  mA.on("click", "wards-fill", (e) => {
    if (!wardsOn) return;
    const p = e.features[0].properties;
    popup(mA, e.lngLat, `<div class="pop"><b>${p.ward_name}</b><div class="small muted" style="margin-bottom:6px">${p.Corporation} corporation</div>
      ${popRow("Day surface temp.", fmt(p.day_lst_mean, 1) + " °C")}${popRow("Night surface temp.", fmt(p.night_lst_mean, 1) + " °C")}
      ${popRow("Heat vulnerability (HVI)", fmt(p.hvi, 2) + ` · rank ${p.hvi_rank}`)}${popRow("Tree cover", fmt(p.canopy_cover * 100, 0) + " %")}
      <div style="margin-top:8px"><a href="#/ward?w=${encodeURIComponent(p.ward_name)}">Open ward report →</a></div></div>`);
  });
  mA.on("mouseenter", "wards-fill", () => { if (wardsOn) mA.getCanvas().style.cursor = "pointer"; });
  mA.on("mouseleave", "wards-fill", () => { mA.getCanvas().style.cursor = ""; });

  // keep the two maps in step
  let syncing = false;
  const sync = (from, to) => from.on("move", () => { if (syncing || !compare) return; syncing = true; to.jumpTo({ center: from.getCenter(), zoom: from.getZoom() }); syncing = false; });
  sync(mA, mB); sync(mB, mA);

  const refresh = async () => {
    setRaster(mA, A, opacity);
    ["wards-fill", "wards-line", "bg-fill", "bg-line"].forEach((id) => mA.getLayer(id) && mA.moveLayer(id));
    if (compare) setRaster(mB, B, opacity);
    $$(".layer-item").forEach((b) => b.classList.toggle("on", b.dataset.k === A));
    $("#legendBox").innerHTML = gl(await legendHTML(A) + (compare ? `<div style="margin-top:14px">${await legendHTML(B)}</div>` : "")
      + (meta[A]?.note ? `<p class="small muted" style="margin:12px 0 0">${meta[A].note}</p>` : ""));
    $("#labA").innerHTML = "◀ " + gl(LAYER_INFO[A][0]); $("#labB").innerHTML = gl(LAYER_INFO[B][0]) + " ▶";
  };
  // swipe
  let frac = 0.5;
  const place = () => {
    const w = el.querySelector(".mapwrap").clientWidth, x = Math.round(w * frac);
    $("#swipe").style.left = x + "px";
    $("#mapB").style.clipPath = `inset(0 0 0 ${x}px)`;
  };
  $("#swipe").addEventListener("pointerdown", (e) => {
    const wrap = el.querySelector(".mapwrap").getBoundingClientRect();
    const mv = (ev) => { frac = Math.min(0.95, Math.max(0.05, (ev.clientX - wrap.left) / wrap.width)); place(); };
    const up = () => { window.removeEventListener("pointermove", mv); window.removeEventListener("pointerup", up); };
    window.addEventListener("pointermove", mv); window.addEventListener("pointerup", up); e.preventDefault();
  });
  window.addEventListener("resize", place);

  $$(".layer-item").forEach((b) => b.onclick = () => { A = b.dataset.k; refresh(); });
  $("#op").oninput = (e) => { opacity = e.target.value / 100; $("#opv").textContent = e.target.value + " %"; [mA, mB].forEach((m) => m.getLayer("data") && m.setPaintProperty("data", "raster-opacity", opacity)); };
  $("#wards").onchange = (e) => { wardsOn = e.target.checked; mA.setLayoutProperty("wards-line", "visibility", wardsOn ? "visible" : "none"); };
  $("#bgt").onchange = (e) => ["bg-fill", "bg-line"].forEach((id) => mA.setLayoutProperty(id, "visibility", e.target.checked ? "visible" : "none"));
  $("#selB").value = B;
  $("#selB").onchange = (e) => { B = e.target.value; refresh(); };
  $("#cmp").onchange = (e) => {
    compare = e.target.checked;
    ["#mapB", "#swipe", "#labA", "#labB"].forEach((s) => $(s).style.display = compare ? "" : "none");
    $("#cmpBox").style.display = compare ? "" : "none";
    if (compare) { syncing = true; mB.resize(); mB.jumpTo({ center: mA.getCenter(), zoom: mA.getZoom() }); syncing = false; place(); }
    refresh();
  };
  await refresh();
  return () => { window.removeEventListener("resize", place); mA.remove(); mB.remove(); };
}
