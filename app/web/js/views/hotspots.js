import { html, $, $$, gl, makeMap, getJSON, table, fmt, popup, popRow } from "../core.js";

const UNITS = { wards: ["Wards", "369 GBA wards"], grid500: ["500 m grid", "2,861 squares"], hex9: ["Hexagons", "6,631 small hexagons"] };
const PAL = { HH: "#e3344d", LL: "#4ea1ff", HL: "#fbb61a", LH: "#9fd3ff", hot: "#e3344d", cold: "#4ea1ff", ns: "#ffffff" };
const NAMES = {
  lisa: { HH: "Hot area among hot neighbours", LL: "Cool area among cool neighbours", HL: "Hot spot surrounded by cooler areas", LH: "Cool spot surrounded by hotter areas", ns: "No significant pattern" },
  gi_bin: { hot: "Significant hot spot", cold: "Significant cool spot", ns: "No significant pattern" },
};

export async function render(el) {
  let unit = "wards", vr = "lst_night", st = "gi_bin";
  html(el, `<div class="mapwrap"><div class="map" id="m"></div>
    <div class="float left">
      <h3>Find heat clusters</h3>
      <p class="small muted" style="margin:0 0 12px">Areas are coloured only where the pattern is statistically significant
        (999 random shuffles, False Discovery Rate (FDR) 5 %).</p>
      <div class="field"><label>Time of day</label><div class="seg" id="sv"><button data-v="lst_night" class="on">☾ Night</button><button data-v="lst_day">☀ Day</button></div></div>
      <div class="field"><label>Method</label><div class="seg" id="ss"><button data-v="gi_bin" class="on">Hot spots (Gi*)</button><button data-v="lisa">Clusters (LISA)</button></div></div>
      <div class="field"><label>Map units</label><div class="seg" id="su">${Object.entries(UNITS).map(([k, v]) => `<button data-v="${k}" class="${k === unit ? "on" : ""}">${v[0]}</button>`).join("")}</div></div>
      <div id="leg"></div>
    </div>
    <div class="float right" id="stats"></div></div>`);
  const map = await makeMap($("#m"), { switcher: true, padding: innerWidth > 820 ? { top: 30, bottom: 30, left: 370, right: 330 } : 20 });
  const summ = await table("spatial_autocorrelation_summary.csv");

  const load = async () => {
    const col = `${vr}_${st}`;
    const g = await getJSON(`/data/units_${unit}.geojson`);
    const pairs = Object.keys(NAMES[st]).flatMap((k) => [k, PAL[k]]);
    const fill = ["match", ["get", col], ...pairs, "#ffffff"];
    if (map.getSource("u")) map.getSource("u").setData(g);
    else {
      map.addSource("u", { type: "geojson", data: g });
      map.addLayer({ id: "u-fill", type: "fill", source: "u", paint: { "fill-color": "#fff", "fill-opacity": 0.75 } }, "satroads");
      map.addLayer({ id: "u-line", type: "line", source: "u", paint: { "line-color": "#ffffff", "line-opacity": 0.18, "line-width": 0.4 } }, "satroads");
      map.on("click", "u-fill", (e) => {
        const p = e.features[0].properties, c = `${vr}_${st}`;
        popup(map, e.lngLat, `<div class="pop"><b>${p.ward_name || UNITS[unit][0].replace(/s$/, "")}</b>
          ${popRow("Night surface temp.", fmt(p.lst_night, 1) + " °C")}${popRow("Day surface temp.", fmt(p.lst_day, 1) + " °C")}
          <div style="margin-top:6px;font-weight:600">${NAMES[st][p[c]] || "—"}</div></div>`);
      });
    }
    map.setPaintProperty("u-fill", "fill-color", fill);
    map.setPaintProperty("u-fill", "fill-opacity", ["case", ["==", ["get", col], "ns"], 0.05, 0.72]);
    const counts = {}; g.features.forEach((f) => { const v = f.properties[col]; counts[v] = (counts[v] || 0) + 1; });
    $("#leg").innerHTML = gl(`<div class="legend"><b>Legend</b><div class="cat">${Object.keys(NAMES[st]).filter((k) => counts[k]).map((k) =>
      `<i style="background:${PAL[k]};${k === "ns" ? "opacity:.25" : ""}"></i><span>${NAMES[st][k]} <span class="faint">(${counts[k]})</span></span>`).join("")}</div></div>`);
    const s = summ.find((r) => r.unit === unit && r.variable === vr);
    $("#stats").innerHTML = gl(`<h3>How clustered is the heat?</h3>
      ${s ? `<div class="stat" style="padding:14px 16px;margin:6px 0 12px"><div class="v c-ember">${fmt(s.moran_I, 2)}</div>
      <div class="l">Clustering strength (Moran's I: 0 = random, 1 = perfectly clustered), p = ${fmt(s.p_sim, 3)}</div></div>
      <div class="kv"><span>Significant hot areas</span><span>${s.gi_hot ?? s.HH}</span><span>Significant cool areas</span><span>${s.gi_cold ?? s.LL}</span><span>Units analysed</span><span>${s.n}</span></div>` : ""}
      <p class="small muted" style="margin:14px 0 0">${vr === "lst_night" ? "At night, heat concentrates over the dense western and central wards; the eastern lake belt stays cool." :
        "By day the pattern is weaker: lakes and tree-lined areas form the cool spots."} Finer map units show stronger clustering — the
        same data summarised differently can change the answer (the "modifiable areal unit problem").</p>`);
  };
  const seg = (id, set) => $$(`#${id} button`).forEach((b) => b.onclick = () => { $$(`#${id} button`).forEach((x) => x.classList.toggle("on", x === b)); set(b.dataset.v); load(); });
  seg("sv", (v) => vr = v); seg("ss", (v) => st = v); seg("su", (v) => unit = v);
  await load();
  return () => map.remove();
}
