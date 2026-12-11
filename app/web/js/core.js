// ThermOS AI — shared helpers: glossary, data, maps, charts
/* global maplibregl, Chart */

// ------------------------------------------------------------------ glossary (every abbreviation used on the site)
export const GLOSSARY = {
  "LST": ["Land Surface Temperature", "How hot the ground surface itself is (roofs, roads, soil, trees, water), measured by a satellite's thermal sensor — not the air temperature."],
  "SUHI": ["Surface Urban Heat Island", "How much hotter the city's surface is than the surrounding countryside."],
  "SUHII": ["Surface Urban Heat Island Intensity", "The size of the heat island: city surface temperature minus rural surface temperature."],
  "UTFVI": ["Urban Thermal Field Variance Index", "How much hotter a spot is than the city average, grouped into six comfort classes from 'excellent' to 'worst'."],
  "HVI": ["Heat Vulnerability Index", "A 0–1 score combining heat exposure, how many (and how sensitive) people live there, and their ability to cope (trees, parks, hospitals)."],
  "LULC": ["Land Use / Land Cover", "What covers the ground: buildings, trees, grass, bare soil or water."],
  "LCZ": ["Local Climate Zone", "A standard classification of neighbourhoods by building height, density and greenery (Stewart & Oke)."],
  "NDVI": ["Normalised Difference Vegetation Index", "A satellite measure of greenness from −1 to 1; higher means more vegetation."],
  "NDBI": ["Normalised Difference Built-up Index", "A satellite measure of built-up (concrete, roofs) surfaces."],
  "MNDWI": ["Modified Normalised Difference Water Index", "A satellite measure that highlights water."],
  "SVF": ["Sky View Factor", "How much of the sky is visible from the ground (0 = fully enclosed, 1 = open sky). Low values trap heat at night."],
  "SHAP": ["SHapley Additive exPlanations", "A method that shows how much each factor pushes the predicted temperature up or down."],
  "MGWR": ["Multiscale Geographically Weighted Regression", "A regression that lets each factor's effect on heat change from place to place, each at its own spatial scale."],
  "GWR": ["Geographically Weighted Regression", "A regression whose coefficients vary across space."],
  "OLS": ["Ordinary Least Squares", "A standard (single, city-wide) linear regression."],
  "LISA": ["Local Indicators of Spatial Association", "Finds clusters of hot areas next to hot areas (High-High) and cool next to cool (Low-Low)."],
  "Gi*": ["Getis–Ord Gi* statistic", "A hot-spot test: is this area and its neighbours significantly hotter (or cooler) than expected by chance?"],
  "FDR": ["False Discovery Rate", "A correction that keeps the share of false 'significant' results low when testing many areas."],
  "ILP": ["Integer Linear Programming", "An optimisation method that picks the best yes/no set of projects within a budget."],
  "NSGA-II": ["Non-dominated Sorting Genetic Algorithm II", "An evolutionary optimiser that finds the best trade-offs between several goals (e.g., day vs night cooling)."],
  "RMSE": ["Root Mean Square Error", "Typical size of the error, in the same unit as the data (here kelvin / °C)."],
  "SSIM": ["Structural Similarity Index", "How similar the spatial patterns of two images are (1 = identical)."],
  "MODIS": ["Moderate Resolution Imaging Spectroradiometer", "NASA satellite sensor giving daily 1 km temperature since 2000."],
  "ECOSTRESS": ["ECOsystem Spaceborne Thermal Radiometer Experiment on Space Station", "NASA thermal sensor on the International Space Station; gives 70 m night-time temperature."],
  "GBA": ["Greater Bengaluru Authority", "The city government area: 369 wards in five corporations."],
  "AHP": ["Analytic Hierarchy Process", "A structured way to set the weights of different factors by pairwise comparison."],
  "PCA": ["Principal Component Analysis", "A statistical method that derives weights from patterns in the data."],
  "IST": ["Indian Standard Time", ""],
  "VHR": ["Very High Resolution", "Satellite or aerial imagery sharper than about 1 m per pixel."],
  "ERA5": ["ECMWF Reanalysis v5", "A global weather dataset (air temperature, humidity, radiation) from the European Centre for Medium-Range Weather Forecasts."],
  "XGBoost": ["eXtreme Gradient Boosting", "A machine-learning model made of many small decision trees."],
  "CNN": ["Convolutional Neural Network", "A deep-learning model for images."],
  "SVM": ["Support Vector Machine", "A machine-learning classifier."],
  "USGS": ["United States Geological Survey", "The agency that runs the Landsat satellites."],
  "AOA": ["Area of Applicability", "Where the model's inputs look like its training data, so predictions can be trusted."],
  "SR": ["Super-Resolution", "Turning a coarse image into a sharper one using additional fine-scale information."],
  "OA": ["Overall Accuracy", "Share of test points classified correctly."],
  "R²": ["Coefficient of determination", "Share of the variation explained by a model (0 = none, 1 = all)."],
  "GIS": ["Geographic Information System", "Software and methods for mapping and analysing spatial data."],
  "QGIS": ["Quantum GIS", "A free, open-source desktop GIS."],
  "API": ["Application Programming Interface", "A way for other programs to request data or run the planner."],
  "SQL": ["Structured Query Language", "The language used to query the ward table."],
};
const EXTRA = { // terms shown in the glossary only (not auto-tagged)
  "K (kelvin)": ["Temperature difference unit", "A difference of 1 K equals a difference of 1 °C."],
  "₹ crore": ["Indian rupees, ten million", "₹1 crore = ₹10,000,000; ₹1 lakh = ₹100,000."],
};
const esc = (s) => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
const KEYS = Object.keys(GLOSSARY).sort((a, b) => b.length - a.length);
const RX = new RegExp(`(?<![A-Za-z0-9-])(${KEYS.map(esc).join("|")})(?![A-Za-z0-9²])`, "g");

/** Wrap every known abbreviation in text segments of an HTML string with <abbr> showing its full form. */
export function gl(html) {
  let inAbbr = 0, inSkip = 0;
  return String(html).split(/(<[^>]+>)/g).map((part) => {
    if (part.startsWith("<")) {
      const t = part.toLowerCase();
      if (t.startsWith("<abbr")) inAbbr++; else if (t.startsWith("</abbr")) inAbbr--;
      if (/^<(script|style|code|pre|textarea|option|title)\b/.test(t)) inSkip++; else if (/^<\/(script|style|code|pre|textarea|option|title)>/.test(t)) inSkip--;
      return part;
    }
    if (inAbbr || inSkip) return part;
    return part.replace(RX, (m) => `<abbr data-full="${GLOSSARY[m][0]}" title="${GLOSSARY[m][0]}">${m}</abbr>`);
  }).join("");
}
export const full = (k) => `${GLOSSARY[k][0]} (${k})`;
export function glossaryHTML() {
  const all = { ...GLOSSARY, ...EXTRA };
  return Object.keys(all).sort((a, b) => a.localeCompare(b)).map((k) =>
    `<div class="gl-item"><b>${k}</b><div>${all[k][0]}</div>${all[k][1] ? `<p>${all[k][1]}</p>` : ""}</div>`).join("");
}

// ------------------------------------------------------------------ dom & formatting
export const $ = (s, el = document) => el.querySelector(s);
export const $$ = (s, el = document) => [...el.querySelectorAll(s)];
export function html(el, s) { el.innerHTML = gl(s); return el; }
export const fmt = (v, d = 1) => (v === null || v === undefined || Number.isNaN(+v)) ? "—" : (+v).toLocaleString("en-IN", { minimumFractionDigits: d, maximumFractionDigits: d });
export const signed = (v, d = 1) => (v > 0 ? "+" : v < 0 ? "−" : "") + fmt(Math.abs(v), d);
export const pct = (v, d = 0) => fmt(v * 100, d) + " %";
export const spinner = () => `<div class="loading"><div class="spinner"></div></div>`;

// ------------------------------------------------------------------ data (cached)
const cache = new Map();
export async function getJSON(url) {
  if (!cache.has(url)) cache.set(url, fetch(url).then((r) => { if (!r.ok) throw new Error(url); return r.json(); }));
  return cache.get(url);
}
// fetch JSON; on an HTTP error throw the server's own message (FastAPI puts it in "detail")
export async function fetchJSON(url, body) {
  const r = await fetch(url, body === undefined ? {} : { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  if (!r.ok) { let m = `${r.status} ${r.statusText}`; try { m = (await r.json()).detail || m; } catch (e) {} throw new Error(m); }
  return r.json();
}

export function parseCSV(text) {
  const rows = []; let row = [], cur = "", q = false;
  for (let i = 0; i < text.length; i++) {
    const c = text[i];
    if (q) { if (c === '"') { if (text[i + 1] === '"') { cur += '"'; i++; } else q = false; } else cur += c; }
    else if (c === '"') q = true;
    else if (c === ",") { row.push(cur); cur = ""; }
    else if (c === "\n" || c === "\r") { if (c === "\r" && text[i + 1] === "\n") i++; row.push(cur); rows.push(row); row = []; cur = ""; }
    else cur += c;
  }
  if (cur.length || row.length) { row.push(cur); rows.push(row); }
  const head = rows.shift() || [];
  return rows.filter((r) => r.length > 1 || r[0] !== "").map((r) => Object.fromEntries(head.map((h, j) => {
    const v = r[j]; const n = Number(v); return [h, v === "" || v === undefined ? null : Number.isNaN(n) ? v : n];
  })));
}
export async function table(name) {
  const url = `/data/tables/${name}`;
  if (!cache.has(url)) cache.set(url, fetch(url).then((r) => (r.ok ? r.text() : "")).then(parseCSV));
  return cache.get(url);
}
export const jtable = (name) => getJSON(`/data/tables/${name}`).catch(() => ({}));
export const wardsGeo = () => getJSON("/data/wards.geojson");

// ------------------------------------------------------------------ friendly layer catalogue
export const LAYER_INFO = {
  lst_day_10m: ["Daytime surface temperature", "10 m, pre-monsoon 2023–25, ~10:40 IST", "heat"],
  lst_night_10m: ["Night-time surface temperature", "10 m, pre-monsoon, 21:00–03:00 IST", "heat"],
  suhi_day_10m: ["Day heat island", "Difference from the countryside (SUHI), day", "heat"],
  suhi_night_10m: ["Night heat island", "Difference from the countryside (SUHI), night", "heat"],
  utfvi_day: ["Day thermal comfort", "UTFVI comfort classes, day", "heat"],
  utfvi_night: ["Night thermal comfort", "UTFVI comfort classes, night", "heat"],
  lst_day_obs100: ["Original satellite: day", "Landsat, 100 m (before sharpening)", "heat"],
  lst_night_obs70: ["Original satellite: night", "ECOSTRESS, 70 m (before sharpening)", "heat"],
  lst_day_unc: ["Map uncertainty (day)", "Spread between model runs, °C", "heat"],
  lulc: ["Land cover", "LULC at 10 m: buildings, trees, grass, bare, water", "land"],
  lcz: ["Local Climate Zones", "LCZ neighbourhood types, 100 m", "land"],
  form_canopy_cover: ["Tree cover", "Share of ground under tree canopy", "form"],
  form_bldg_h_mean: ["Building height", "Mean building height, m", "form"],
  form_bldg_vol: ["Building volume", "Built volume per ground area, m³/m²", "form"],
  form_svf: ["Openness to the sky", "SVF: low = narrow streets, traps night heat", "form"],
  form_albedo: ["Surface reflectivity", "Albedo: higher reflects more sunlight", "form"],
  form_ndvi: ["Greenness", "NDVI from Sentinel-2", "form"],
  dominant_lst_day: ["Main cause of day heat", "Strongest factor at each place (SHAP)", "drivers"],
  dominant_lst_night: ["Main cause of night heat", "Strongest factor at each place (SHAP)", "drivers"],
  hvi_100m: ["Heat vulnerability", "HVI at 100 m", "people"],
  plan_dT_day: ["Plan: day cooling", "Predicted change with the ₹50 crore plan, °C", "plan"],
  plan_dT_night: ["Plan: night cooling", "Predicted change with the ₹50 crore plan, °C", "plan"],
};
export const GROUPS = { heat: "Heat", land: "Land", form: "City form", drivers: "Causes", people: "People", plan: "Cooling plan" };
export const layersMeta = () => getJSON("/data/layers.json");
export async function legendHTML(key) {
  const L = (await layersMeta())[key]; if (!L) return "";
  const name = LAYER_INFO[key]?.[0] || L.title;
  if (L.type === "categorical") {
    return `<div class="legend"><b>${name}</b><div class="cat">${L.names.map((n, i) => `<i style="background:${L.colors[i]}"></i><span>${n}</span>`).join("")}</div></div>`;
  }
  const u = L.units ? ` ${L.units}` : "";
  return `<div class="legend"><b>${name}</b><div class="bar" style="background:linear-gradient(90deg,${L.colors.join(",")})"></div>
    <div class="ends"><span>${fmt(L.vmin, 1)}${u}</span><span>${fmt(L.vmax, 1)}${u}</span></div></div>`;
}

// ------------------------------------------------------------------ maps
export const BOUNDS = [[77.43, 12.80], [77.80, 13.16]];
const AG = "https://server.arcgisonline.com/ArcGIS/rest/services";
const STYLE = (base) => ({
  version: 8,
  sources: {
    dark: { type: "raster", tileSize: 256, maxzoom: 16, attribution: "Basemap © Esri, HERE, Garmin, © OpenStreetMap contributors",
      tiles: [`${AG}/Canvas/World_Dark_Gray_Base/MapServer/tile/{z}/{y}/{x}`] },
    darklabels: { type: "raster", tileSize: 256, maxzoom: 16, tiles: [`${AG}/Canvas/World_Dark_Gray_Reference/MapServer/tile/{z}/{y}/{x}`] },
    sat: { type: "raster", tileSize: 256, maxzoom: 19, attribution: "Imagery © Esri, Maxar, Earthstar Geographics",
      tiles: [`${AG}/World_Imagery/MapServer/tile/{z}/{y}/{x}`] },
    roads: { type: "raster", tileSize: 256, maxzoom: 19, tiles: [`${AG}/Reference/World_Transportation/MapServer/tile/{z}/{y}/{x}`] },
    places: { type: "raster", tileSize: 256, maxzoom: 19, tiles: [`${AG}/Reference/World_Boundaries_and_Places/MapServer/tile/{z}/{y}/{x}`] },
  },
  layers: [
    { id: "dark", type: "raster", source: "dark", layout: { visibility: base === "dark" ? "visible" : "none" } },
    { id: "sat", type: "raster", source: "sat", layout: { visibility: base === "satellite" ? "visible" : "none" }, paint: { "raster-saturation": -0.15 } },
    { id: "satroads", type: "raster", source: "roads", layout: { visibility: base === "satellite" ? "visible" : "none" }, paint: { "raster-opacity": 0.55 } },
    { id: "labels", type: "raster", source: "darklabels", layout: { visibility: base === "dark" ? "visible" : "none" }, paint: { "raster-opacity": 0.9 } },
    { id: "satlabels", type: "raster", source: "places", layout: { visibility: base === "satellite" ? "visible" : "none" } },
  ],
});
export function setBasemap(map, base) {
  const on = (ids, v) => ids.forEach((id) => map.getLayer(id) && map.setLayoutProperty(id, "visibility", v ? "visible" : "none"));
  on(["dark", "labels"], base === "dark"); on(["sat", "satroads", "satlabels"], base === "satellite");
  map._thermosBase = base;
}
class BaseSwitch {
  constructor(base) { this.base = base; }
  onAdd(map) {
    const d = document.createElement("div"); d.className = "maplibregl-ctrl seg basesw";
    d.innerHTML = `<button data-b="satellite">Satellite</button><button data-b="dark">Dark</button>`;
    const set = (b) => { setBasemap(map, b); d.querySelectorAll("button").forEach((x) => x.classList.toggle("on", x.dataset.b === b)); };
    d.querySelectorAll("button").forEach((x) => x.onclick = () => set(x.dataset.b)); set(this.base);
    return d;
  }
  onRemove() {}
}
export function makeMap(container, opts = {}) {
  const base = opts.base || (opts.satellite ? "satellite" : "dark");
  const map = new maplibregl.Map({
    container, style: STYLE(base), bounds: opts.bounds || BOUNDS, fitBoundsOptions: { padding: opts.padding ?? 20, maxZoom: opts.maxZoom ?? 16 },
    attributionControl: { compact: true }, dragRotate: false, pitchWithRotate: false, maxZoom: 19,
    interactive: opts.interactive !== false,
  });
  if (opts.nav !== false && opts.interactive !== false) map.addControl(new maplibregl.NavigationControl({ showCompass: false }), "bottom-right");
  if (opts.switcher) map.addControl(new BaseSwitch(base), opts.switcher === true ? "bottom-right" : opts.switcher);
  map._thermosBase = base;
  map.touchZoomRotate.disableRotation();
  // resolve as soon as the style is ready (the "load" event waits for every basemap tile, which can be slow)
  return new Promise((res) => {
    let done = false; const go = () => { if (!done) { done = true; res(map); } };
    map.once("style.load", go); map.once("load", go);
    if (map.isStyleLoaded()) go();
  });
}
export function setRaster(map, key, opacity = 0.85, id = "data") {
  if (map.getLayer(id)) map.removeLayer(id);
  if (map.getSource(id)) map.removeSource(id);
  if (!key) return;
  map.addSource(id, { type: "raster", tiles: [`/tiles/${key}/{z}/{x}/{y}.png`], tileSize: 256, minzoom: 10, maxzoom: 14, bounds: [77.33, 12.73, 77.89, 13.27], attribution: "ThermOS AI" });
  map.addLayer({ id, type: "raster", source: id, paint: { "raster-opacity": opacity, "raster-fade-duration": 200, "raster-resampling": "nearest" } }, "satroads");
}
export function popup(map, lngLat, inner) {
  return new maplibregl.Popup({ closeButton: true, maxWidth: "300px" }).setLngLat(lngLat).setHTML(gl(inner)).addTo(map);
}
export const popRow = (k, v) => `<div class="row"><span>${k}</span><span>${v}</span></div>`;

// ------------------------------------------------------------------ charts (dark defaults)
export const COL = { ember: "#f4743b", amber: "#fbb61a", red: "#e3344d", teal: "#2ec4b6", violet: "#9277e0", blue: "#4ea1ff", grey: "#5b5370", text: "#eeebf4", muted: "#a59db6", line: "#2e263d" };
let chartDefaultsSet = false;
export function chart(canvas, cfg) {
  if (!chartDefaultsSet) {
    Chart.defaults.color = COL.muted; Chart.defaults.borderColor = COL.line;
    Chart.defaults.font.family = getComputedStyle(document.body).fontFamily; Chart.defaults.font.size = 12.5;
    Chart.defaults.plugins.legend.labels.boxWidth = 12; Chart.defaults.plugins.tooltip.padding = 10;
    Chart.defaults.plugins.tooltip.backgroundColor = "#fff"; Chart.defaults.plugins.tooltip.titleColor = "#1a1423"; Chart.defaults.plugins.tooltip.bodyColor = "#1a1423";
    Chart.defaults.maintainAspectRatio = false; chartDefaultsSet = true;
  }
  return new Chart(canvas, cfg);
}
export const hbar = (labels, data, colors, opts = {}) => ({
  type: "bar",
  data: { labels, datasets: [{ data, backgroundColor: colors, borderRadius: 6, barPercentage: 0.72, categoryPercentage: 0.86 }] },
  options: { indexAxis: "y", plugins: { legend: { display: false }, tooltip: { callbacks: { label: (c) => ` ${fmt(c.raw, opts.d ?? 2)}${opts.unit || ""}` } } },
    scales: { x: { grid: { color: COL.line }, title: { display: !!opts.xTitle, text: opts.xTitle }, beginAtZero: true, max: opts.max },
      y: { grid: { display: false }, ticks: { color: COL.text } } } },
});
