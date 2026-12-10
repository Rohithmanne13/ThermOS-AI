// ThermOS AI — course presentation (pptxgenjs, structured deck)
const pptxgen = require("pptxgenjs");
const path = require("path");
const { applyTheme } = require(process.env.SKILL + "/scripts/apply_theme.js");

const R = path.resolve(__dirname, "../../..");
const FIG = (f) => path.join(R, "reports/figures", f);
const MAP = (f) => path.join(R, "outputs/maps", f);
const LOC = (f) => path.join(__dirname, f);

const THEME = {
  name: "ThermOS Inferno",
  headFontFace: "Cambria",
  bodyFontFace: "Calibri",
  colors: {
    dk1: "1A1423", lt1: "FFFFFF", dk2: "2B2140", lt2: "F3F1F6",
    accent1: "E85D04", accent2: "FAA307", accent3: "2A9D8F", accent4: "6A4C93",
    accent5: "9D0208", accent6: "8D99AE", hlink: "2A9D8F", folHlink: "6A4C93",
  },
};
const HEX = THEME.colors;

const pres = new pptxgen();
pres.layout = "LAYOUT_WIDE"; // 13.33 x 7.5 in
pres.title = "ThermOS AI";
pres.author = "Manne Rohith Sai, Sunnapu Suhith Reddy, Attuluri Aakash, Chandala Tharun Sai Pranav";
pres.subject = "DAS 703 Geographic Information Systems project";
pres.theme = { headFontFace: THEME.headFontFace, bodyFontFace: THEME.bodyFontFace };
const C = pres.SchemeColor;

const FOOT = "ThermOS AI  ·  DAS 703 Geographic Information Systems  ·  IIIT Bangalore";

// ---------------- layouts
pres.defineSlideMaster({
  title: "TITLE_DARK",
  background: { color: C.text2 },
  objects: [
    { placeholder: { options: { name: "title", type: "title", x: 0.6, y: 1.2, w: 6.6, h: 2.5, fontSize: 36, bold: true,
      color: C.background1, fontFace: THEME.headFontFace, valign: "bottom", align: "left" }, text: "" } },
    { placeholder: { options: { name: "body", type: "body", x: 0.6, y: 3.9, w: 6.6, h: 2.6, fontSize: 16,
      color: C.background2, valign: "top" }, text: "" } },
  ],
});
pres.defineSlideMaster({
  title: "CONTENT",
  background: { color: C.background1 },
  margin: [0.5, 0.5, 0.6, 0.5],
  objects: [
    { placeholder: { options: { name: "title", type: "title", x: 0.5, y: 0.3, w: 12.3, h: 0.85, fontSize: 28, bold: true,
      color: C.text2, fontFace: THEME.headFontFace, valign: "middle", align: "left", margin: 0 }, text: "" } },
    { text: { text: FOOT, options: { x: 0.5, y: 7.05, w: 9, h: 0.3, fontSize: 10, color: C.accent6, margin: 0 } } },
  ],
  slideNumber: { x: 12.3, y: 7.05, w: 0.5, h: 0.3, fontSize: 10, color: C.accent6 },
});
pres.defineSlideMaster({
  title: "CLOSING_DARK",
  background: { color: C.text2 },
  objects: [
    { placeholder: { options: { name: "title", type: "title", x: 0.6, y: 0.45, w: 12.1, h: 0.9, fontSize: 32, bold: true,
      color: C.background1, fontFace: THEME.headFontFace, align: "left", margin: 0 }, text: "" } },
  ],
  slideNumber: { x: 12.3, y: 7.05, w: 0.5, h: 0.3, fontSize: 10, color: C.accent6 },
});

// ---------------- helpers
let nObj = 0;
const nm = (s) => `${s}_${++nObj}`;
function pic(slide, file, ratio, x, y, maxW, maxH, opts = {}) {
  let w = maxW, h = maxW / ratio;
  if (h > maxH) { h = maxH; w = maxH * ratio; }
  const ox = opts.align === "left" ? x : x + (maxW - w) / 2;
  const oy = opts.valign === "top" ? y : y + (maxH - h) / 2;
  slide.addImage({ path: file, x: ox, y: oy, w, h, objectName: nm("figure"), altText: opts.alt || "figure",
    rounding: false });
  return { x: ox, y: oy, w, h };
}
function txt(slide, text, o) {
  slide.addText(text, Object.assign({ isTextBox: true, objectName: nm("text"), fontSize: 15, color: C.text1,
    valign: "top", margin: 0 }, o));
}
// stat callout: big number in a coloured rounded card
function stat(slide, x, y, w, h, value, label, fill, dark = true) {
  slide.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h, rectRadius: 0.12, fill: { color: fill },
    line: { color: fill }, objectName: nm("stat_card") });
  txt(slide, value, { x: x + 0.2, y: y + 0.15, w: w - 0.4, h: h * 0.5, fontSize: 30, bold: true,
    fontFace: THEME.headFontFace, color: dark ? C.background1 : C.text2, valign: "middle" });
  txt(slide, label, { x: x + 0.2, y: y + h * 0.55, w: w - 0.4, h: h * 0.42, fontSize: 13,
    color: dark ? C.background1 : C.text1 });
}
// numbered circle + bold header + description row (motif)
function row(slide, x, y, w, n, head, body, fill) {
  slide.addShape(pres.shapes.OVAL, { x, y, w: 0.5, h: 0.5, fill: { color: fill }, line: { color: fill }, objectName: nm("marker") });
  txt(slide, String(n), { x, y: y + 0.02, w: 0.5, h: 0.46, fontSize: 15, bold: true, color: C.background1, align: "center", valign: "middle" });
  txt(slide, [{ text: head, options: { bold: true, breakLine: true, color: C.text2 } }, { text: body, options: { fontSize: 13 } }],
    { x: x + 0.7, y: y - 0.05, w: w - 0.7, h: 0.85, fontSize: 15 });
}
const chartTxt = { catAxisLabelFontFace: "+mn-lt", valAxisLabelFontFace: "+mn-lt", dataLabelFontFace: "+mn-lt",
  titleFontFace: "+mn-lt", catAxisLabelColor: "4A4A4A", valAxisLabelColor: "4A4A4A", dataLabelColor: "2B2140",
  catAxisLabelFontSize: 12, valAxisLabelFontSize: 11, dataLabelFontSize: 11, titleFontSize: 13, titleColor: "2B2140" };

function content(title, section) {
  const s = pres.addSlide({ masterName: "CONTENT", sectionTitle: section });
  s.addText(title, { placeholder: "title" });
  return s;
}

// ======================================================= 1. title
pres.addSection({ title: "Introduction" });
let s = pres.addSlide({ masterName: "TITLE_DARK", sectionTitle: "Introduction" });
s.addText("ThermOS AI: 10 m day–night heat maps and cooling plans for Bengaluru", { placeholder: "title" });
s.addText([
  { text: "Explainable GeoAI for urban heat mapping, driver attribution and optimal intervention planning", options: { breakLine: true } },
  { text: " ", options: { breakLine: true, fontSize: 8 } },
  { text: "Manne Rohith Sai · Sunnapu Suhith Reddy · Attuluri Aakash · Chandala Tharun Sai Pranav", options: { breakLine: true, fontSize: 14 } },
  { text: "DAS 703 Geographic Information Systems · IIIT Bangalore · November 2026", options: { fontSize: 14 } },
], { placeholder: "body" });
pic(s, LOC("hero_night.png"), 1103 / 1050, 7.6, 0.6, 5.2, 6.3, { alt: "10 m night land-surface temperature map of Bengaluru" });
txt(s, "Night land-surface temperature at 10 m (ECOSTRESS → super-resolved)", { x: 7.6, y: 6.95, w: 5.2, h: 0.3, fontSize: 11, color: C.accent6 });
s.addNotes("Introduce the team and the one-line idea: we turn free satellite data into 10-metre heat maps for day and night, explain why places are hot, and pick the cooling interventions that help vulnerable people most per rupee. The image is our super-resolved night map: bright = warm.");

// ======================================================= 2. problem
s = content("Cooler than the countryside by day, hotter at night", "Introduction");
stat(s, 0.5, 1.45, 3.1, 1.55, "−1.3 K", "day: city vs rural ring (MODIS, pre-monsoon)", HEX.accent3);
stat(s, 0.5, 3.2, 3.1, 1.55, "+2.3 K", "night: city vs rural ring", HEX.accent1);
stat(s, 0.5, 4.95, 3.1, 1.55, "+0.46 K", "per decade: night heat-island growth (2003–2025, p < 0.001)", HEX.accent5);
pic(s, FIG("fig02_modis_suhi.png"), 2.493, 3.9, 1.45, 8.9, 5.1, { alt: "MODIS seasonal SUHI and trends" });
s.addNotes("Twenty-three years of MODIS. By day, dry farmland around the city heats faster than the irrigated, tree-lined core, so the city is a surface cool island. At night the city stays warmer, and that night heat island is growing by almost half a kelvin per decade. Night heat matters most for health, so our plans weight night cooling 60 percent.");

// ======================================================= 3. objectives + pipeline
s = content("Five objectives, one reproducible GIS pipeline", "Introduction");
const objs = [
  ["O1  Land cover & Local Climate Zones", "RF, SVM, MLC, Hybrid Bayesian, U-Net; LCZ by rules, RF and a foundation-model CNN"],
  ["O2  LST, heat island, 10 m super-resolution", "Landsat + ECOSTRESS + MODIS; guided deep SR by day and night"],
  ["O3  Why is it hot?", "GRASS 3-D form, LISA/Gi*, MGWR, XGBoost + SHAP, thresholds"],
  ["O4  Who is vulnerable?", "Ward heat-vulnerability index with weight uncertainty"],
  ["O5  Where to cool?", "Trees, cool roofs, lakes: ILP + NSGA-II under budget and equity"],
];
const ocol = [HEX.accent3, HEX.accent1, HEX.accent4, HEX.accent5, HEX.accent2];
objs.forEach((o, i) => row(s, 0.5, 1.5 + i * 1.08, 6.3, i + 1, o[0], o[1], ocol[i]));
pic(s, FIG("fig00_pipeline.png"), 1.156, 7.1, 1.35, 5.7, 5.55, { alt: "Pipeline diagram" });
s.addNotes("The proposal's five objectives. Everything runs as 49 scripted steps from one restartable runner, so the whole study can be reproduced from open data.");

// ======================================================= 4. data
pres.addSection({ title: "Methods and results" });
s = content("Open data only: thermal sensors, 3-D form and people", "Methods and results");
const dat = [["116", "Landsat 8/9 scenes\n2014–2025, 100 m thermal"], ["184", "ECOSTRESS overpasses\n51 at night, 70 m"],
  ["2,090", "MODIS 8-day images\n2003–2025, 1 km"], ["10 m", "Sentinel-2 composites\n2017–2025"],
  ["2.5-D", "Open Buildings heights\n+ Meta canopy height"], ["369", "GBA wards · WorldPop\nOSM · ERA5"]];
dat.forEach((d, i) => {
  const x = 0.5 + (i % 3) * 2.75, y = 1.45 + Math.floor(i / 3) * 2.5;
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w: 2.5, h: 2.25, rectRadius: 0.12, fill: { color: HEX.lt2 }, line: { color: HEX.lt2 }, objectName: nm("data_card") });
  txt(s, d[0], { x: x + 0.2, y: y + 0.25, w: 2.1, h: 0.8, fontSize: 32, bold: true, fontFace: THEME.headFontFace, color: i < 3 ? C.accent1 : C.accent3 });
  txt(s, d[1], { x: x + 0.2, y: y + 1.15, w: 2.1, h: 1.1, fontSize: 14 });
});
pic(s, FIG("fig01_study_area.png"), 1.165, 8.85, 1.4, 4.0, 5.2, { alt: "Study area map" });
txt(s, "All layers warped once onto nested UTM 43N master grids (10 / 30 / 70 / 100 / 1000 m)", { x: 0.5, y: 6.5, w: 8.1, h: 0.3, fontSize: 12, color: C.accent6 });
s.addNotes("All inputs are free. Landsat for day temperature, ECOSTRESS for night, MODIS for the 20-year context, Sentinel-2 for 10-metre guidance, building and tree heights for 3-D form, and population, OSM and ERA5 for people and weather. Every layer is snapped to a family of nested grids so everything lines up pixel for pixel.");

// ======================================================= 5. LST validation
s = content("Our LST retrieval is the most accurate of three methods", "Methods and results");
s.addChart(pres.charts.BAR, [{ name: "RMSE vs USGS (K)", labels: ["Single-channel RTE (ours)", "Split-window", "Mono-window"], values: [0.94, 2.35, 2.73] }],
  Object.assign({ x: 0.5, y: 1.45, w: 6.6, h: 4.3, barDir: "bar", chartColors: [HEX.accent1, HEX.accent6, HEX.accent6],
    showValue: true, dataLabelPosition: "outEnd", dataLabelFormatCode: "0.00", showLegend: false, showTitle: true,
    title: "RMSE against the USGS ST product (K), 116 scenes", valGridLine: { color: "E6E6E6", size: 0.5 }, catGridLine: { style: "none" },
    valAxisMinVal: 0, valAxisMaxVal: 3.2, varyColors: true, catAxisOrientation: "maxMin", objectName: nm("chart") }, chartTxt));
stat(s, 7.5, 1.45, 5.3, 1.3, "+0.6 K", "lake water LST − ERA5 air temperature (known emissivity)", HEX.accent3);
stat(s, 7.5, 2.95, 5.3, 1.3, "r = 0.71", "spatial agreement with same-day MODIS (119 pairs)", HEX.accent4);
stat(s, 7.5, 4.45, 5.3, 1.3, "−0.01 K", "ours vs USGS over lakes; bias +0.12 K city-wide", HEX.dk2);
txt(s, "No field radiometers: validation is cross-sensor (USGS, MODIS, ECOSTRESS) plus a physical check on lakes.", { x: 0.5, y: 6.1, w: 12.3, h: 0.5, fontSize: 14, italic: true, color: C.text2 });
s.addNotes("We retrieve temperature ourselves with the single-channel radiative-transfer equation. Against the official USGS product: 0.94 K error. That beats mono-window and split-window. Water has a known emissivity, and our lake temperatures sit within 0.6 K of air temperature. MODIS reads cooler than Landsat by about 3.7 K, but the USGS product shows the same offset, so it is a sensor difference.");

// ======================================================= 6. super-resolution
s = content("Guided super-resolution halves the interpolation error", "Methods and results");
pic(s, FIG("fig03_scales.png"), 2.531, 0.5, 1.35, 12.3, 2.75, { alt: "Same area at 1 km, 100 m and 10 m" });
s.addChart(pres.charts.BAR, [{ name: "Day RMSE (K)", labels: ["Guided SwinIR (ours)", "Guided ResNet (ours)", "No 3-D features", "Random forest", "TsHARP", "ATPRK", "Bicubic", "DisTrad"],
  values: [0.86, 0.86, 0.91, 1.36, 1.40, 1.65, 1.69, 1.88] }],
  Object.assign({ x: 0.5, y: 4.15, w: 7.4, h: 2.65, barDir: "bar", chartColors: [HEX.accent1, HEX.accent1, HEX.accent2, HEX.accent6, HEX.accent6, HEX.accent6, HEX.accent6, HEX.accent6],
    varyColors: true, showValue: true, dataLabelPosition: "outEnd", dataLabelFormatCode: "0.00", showLegend: false, showTitle: true,
    title: "Day RMSE on spatial hold-out blocks (K), 75 scenes", valGridLine: { color: "E6E6E6", size: 0.5 }, catGridLine: { style: "none" },
    valAxisMinVal: 0, valAxisMaxVal: 2.2, catAxisOrientation: "maxMin", catAxisLabelFontSize: 11, objectName: nm("chart") }, chartTxt));
txt(s, [
  { text: "How it learns without 10 m truth", options: { bold: true, color: C.text2, breakLine: true } },
  { text: "Wald's protocol: learn 1 km → 100 m, apply 100 m → 10 m with Sentinel-2 + 3-D guidance", options: { bullet: true, breakLine: true } },
  { text: "Physics loss + back-projection: the 10 m map averages exactly to the observed coarse LST", options: { bullet: true, breakLine: true } },
  { text: "Night: ECOSTRESS 490 → 70 → 10 m; RMSE 0.57 K vs 0.59 K (bicubic)", options: { bullet: true } },
], { x: 8.2, y: 4.25, w: 4.6, h: 2.7, fontSize: 14, paraSpaceAfter: 6 });
s.addNotes("There is no 10-metre thermal sensor, so we use Wald's protocol: degrade Landsat to 1 km, train the network to recover 100 m, then apply the same ten-times step from 100 m to 10 m. A consistency term guarantees the fine map averages back to what the satellite saw. On held-out blocks we reach 0.86 K versus 1.69 for bicubic and 1.36 for the best classical method. Removing building and tree heights makes it worse, so 3-D form helps.");

// ======================================================= 7. maps
s = content("10 m maps: cool lakes by day, warm dense wards at night", "Methods and results");
pic(s, FIG("fig04_lst10_day_night.png"), 2.307, 0.5, 1.35, 12.3, 5.35, { alt: "10 m day and night LST maps" });
txt(s, "At 10 m, built-up pixels are −0.89 K (day) and +1.20 K (night) relative to matched rural pixels.", { x: 0.5, y: 6.6, w: 12.3, h: 0.35, fontSize: 14, italic: true, color: C.text2 });
s.addNotes("Left, daytime: lakes and the tree-lined core are the coolest places; bare and paved land on the fringe is hottest. Right, night: the dense western and central wards stay warm while the eastern lake belt cools. Same story as MODIS, but now at street scale.");

// ======================================================= 8. LULC / LCZ
s = content("Land cover and climate zones, validated independently", "Methods and results");
pic(s, FIG("fig16_lulc_lcz.png"), 2.122, 0.5, 1.35, 7.6, 3.6, { alt: "LULC and LCZ maps" });
pic(s, FIG("fig07_lst_by_lcz.png"), 2.526, 0.5, 5.0, 7.6, 1.95, { alt: "LST by LCZ" });
stat(s, 8.5, 1.4, 4.3, 1.2, "96.2 %", "SVM accuracy on consensus test labels", HEX.dk2);
stat(s, 8.5, 2.75, 4.3, 1.2, "70.6 %", "on 545 independent VHR points (81.4 % unambiguous)", HEX.accent1);
stat(s, 8.5, 4.1, 4.3, 1.2, "OA 0.90", "LCZ CNN from the SSL4EO foundation model", HEX.accent3);
txt(s, "Main error: low vegetation vs trees/scrub. Heat analyses use canopy height instead, so they are unaffected.", { x: 8.5, y: 5.5, w: 4.3, h: 1.0, fontSize: 13, italic: true, color: C.text2 });
s.addNotes("Five classifiers. On test labels built from agreement between reference maps, SVM reaches 96 percent, but that is optimistic. On an independent stratified sample of 545 points interpreted from 0.6-metre imagery (AI-assisted and disclosed), the map scores 71 percent, or 81 on unambiguous points. We report both. LCZ: the foundation-model CNN is best. Water is 8.6 K cooler than low plants by day; compact low-rise is 1.45 K warmer at night.");

// ======================================================= 9. spatial statistics
s = content("Heat is strongly clustered, especially at night", "Methods and results");
pic(s, FIG("fig08_hotspots.png"), 3.024, 0.5, 1.35, 12.3, 4.1, { alt: "LISA and Gi* hot spots" });
const mor = [["0.74", "Moran's I, night LST, wards"], ["0.90", "Moran's I, night LST, H3 hexagons"], ["4 km", "variogram range = CV block size"]];
mor.forEach((m, i) => stat(s, 0.5 + i * 4.15, 5.6, 3.95, 1.25, m[0], m[1], [HEX.accent1, HEX.accent5, HEX.accent4][i]));
s.addNotes("Global Moran's I is 0.74 for night temperature across wards and 0.90 on hexagons, so the clustering is strong, and the number depends on the zoning (the MAUP). Gi* with FDR correction finds a night hot spot over the western and central wards and a cold spot on the eastern lake belt. The 4 km variogram range sets our cross-validation block size.");

// ======================================================= 10. drivers
s = content("Drivers: built cover by day, building mass at night", "Methods and results");
pic(s, FIG("fig09_shap.png"), 2.52, 0.5, 1.35, 7.9, 3.2, { alt: "SHAP importance" });
pic(s, FIG("fig10_thresholds.png"), 3.359, 0.5, 4.7, 7.9, 2.3, { alt: "SHAP thresholds" });
stat(s, 8.8, 1.4, 4.0, 1.15, "NDVI 0.20", "cooling sets in above this", HEX.accent3);
stat(s, 8.8, 2.7, 4.0, 1.15, "Imperv. 0.66", "warming changes slope here", HEX.accent1);
stat(s, 8.8, 4.0, 4.0, 1.15, "R² 0.82 → 0.91", "XGBoost (spatial CV) · MGWR wards", HEX.accent4);
txt(s, "SHAP and MGWR agree: ρ = 0.93 (sky-view factor), 0.90 (NDVI) by day; 0.96 (imperviousness) at night.", { x: 8.8, y: 5.35, w: 4.0, h: 1.2, fontSize: 13, italic: true, color: C.text2 });
s.addNotes("Models are fitted only on observed temperatures, never on our super-resolved maps, to avoid circularity. By day, built-up indices and missing canopy dominate; at night, building plan fraction, elevation and albedo. SHAP curves give planners targets: cooling starts above NDVI 0.2, and imperviousness above about two-thirds changes the slope. MGWR shows the effects vary by place, and its local effects agree with SHAP.");

// ======================================================= 11. HVI
s = content("Most exposed: dense western wards with warm nights", "Methods and results");
pic(s, MAP("12_hvi.png"), 1.414, 0.5, 1.3, 7.8, 5.6, { alt: "Ward heat-vulnerability index map (QGIS)" });
txt(s, [
  { text: "Most vulnerable wards", options: { bold: true, color: C.text2, breakLine: true } },
  { text: "Nele Maheshwaramma Temple Ward", options: { bullet: { type: "number" }, breakLine: true } },
  { text: "Rajeshwarinagar", options: { bullet: { type: "number" }, breakLine: true } },
  { text: "Sangolli Rayanna Ward", options: { bullet: { type: "number" }, breakLine: true } },
  { text: "Dayanand Nagara", options: { bullet: { type: "number" }, breakLine: true } },
  { text: "Bandi Reddy Circle Ward", options: { bullet: { type: "number" } } },
], { x: 8.7, y: 1.45, w: 4.1, h: 2.6, fontSize: 15, paraSpaceAfter: 4 });
stat(s, 8.7, 4.3, 4.1, 1.15, "ρ = 0.96", "ranking agrees across AHP, equal and PCA weights", HEX.accent4);
txt(s, "Exposure (day + night) · population & sensitivity · adaptive capacity; 1000 Monte-Carlo weightings.", { x: 8.7, y: 5.65, w: 4.1, h: 0.9, fontSize: 13, italic: true, color: C.text2 });
s.addNotes("The heat-vulnerability index combines night and day exposure, dasymetric population and sensitive groups, and lack of trees, parks and hospitals. The AHP consistency ratio is 0.004. The ranking barely changes with other weightings. The map is our QGIS print layout; the full 369-ward atlas is a deliverable.");

// ======================================================= 12. optimisation
s = content("An optimised ₹50 crore plan cools 7.8× more than random", "Methods and results");
s.addChart(pres.charts.BAR, [{ name: "Relative benefit", labels: ["ILP, equity 40 % (ours)", "Greedy benefit/cost", "Uniform per ward", "Cool roofs only", "Most-vulnerable-first", "Random", "Hottest-first", "Lakes only"],
  values: [1.00, 0.98, 0.70, 0.57, 0.17, 0.13, 0.11, 0.09] }],
  Object.assign({ x: 0.5, y: 1.4, w: 6.4, h: 4.4, barDir: "bar", chartColors: [HEX.accent1, HEX.accent6, HEX.accent6, HEX.accent6, HEX.accent6, HEX.accent6, HEX.accent6, HEX.accent6],
    varyColors: true, showValue: true, dataLabelPosition: "outEnd", dataLabelFormatCode: "0.00", showLegend: false, showTitle: true,
    title: "Vulnerability-weighted cooling at equal cost (relative to ILP)", valGridLine: { color: "E6E6E6", size: 0.5 }, catGridLine: { style: "none" },
    valAxisMinVal: 0, valAxisMaxVal: 1.2, catAxisOrientation: "maxMin", objectName: nm("chart") }, chartTxt));
pic(s, FIG("fig14_plan_map.png"), 1.15, 7.2, 1.3, 5.6, 4.5, { alt: "Optimised plan map" });
txt(s, [
  { text: "2,519 feasible sites · 39 % of spend in the most vulnerable wards · local cooling up to 4.1 K", options: { breakLine: true } },
  { text: "Trees cool mainly by day; cool roofs add night cooling (NSGA-II Pareto front)", options: {} },
], { x: 0.5, y: 6.05, w: 12.3, h: 0.8, fontSize: 14, italic: true, color: C.text2 });
s.addNotes("Each candidate (a 100-metre cell with trees or cool roofs, or a whole lake) gets a cost and a predicted cooling from the driver models, weighted by population and vulnerability. An integer programme picks the best set under the budget, with at least 40 percent of spend in the most vulnerable wards. Candidates are only physically possible places: open grassy ground for trees, real roofs for cool roofs, empty old lake bed for lakes — never roads, footpaths, buildings, water or playgrounds. The plan gives 7.8 times the cooling of a random plan and 8.8 times a hottest-first plan, and the equity rule costs only 0.25 percent. City-wide averages stay small; the cooling is local, up to 4 K.");

// ======================================================= 13. natural experiment + extensions
s = content("Reality check and extensions", "Methods and results");
pic(s, FIG("fig15_natural_experiment.png"), 1.012, 0.5, 1.3, 5.4, 5.4, { alt: "Natural experiment scatter" });
const ext = [["Lakes cool 4.6 K", "up to ~400 m by day; parks 0.6 K up to ~300 m"], ["Cool walking routes", "4 % longer, 0.8 K cooler (up to 4.3 K)"],
  ["Air temperature", "LST vs ERA5: r 0.85, LST ≈ 10 K warmer at overpass"], ["Cooling energy", "plan's cool roofs save ~5.4 GWh/yr of AC electricity"],
  ["2000–2025 change", "city 2–4 K cooler than rural ring by day in every epoch"], ["Dataset + 3-D view", "SR benchmark dataset, field kit, Sentinel-1 (+5 % LCZ)"]];
ext.forEach((e, i) => {
  const x = 6.3 + (i % 2) * 3.3, y = 1.35 + Math.floor(i / 2) * 1.85;
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w: 3.1, h: 1.65, rectRadius: 0.1, fill: { color: HEX.lt2 }, line: { color: HEX.lt2 }, objectName: nm("ext_card") });
  txt(s, [{ text: e[0], options: { bold: true, breakLine: true, color: C.accent1, fontSize: 16 } }, { text: e[1], options: { fontSize: 13 } }],
    { x: x + 0.2, y: y + 0.18, w: 2.7, h: 1.35 });
});
s.addNotes("Is the model's counterfactual believable? Places whose land cover really changed between 2017 and 2024: predicted and observed temperature changes correlate at 0.73 with 72 percent sign agreement. The pattern is right but the model over-predicts the size: about minus 0.8 K predicted against minus 0.16 K observed on average, so we treat absolute cooling as an upper estimate. The extensions add park and lake cooling distances, heat-aware walking routes from metro stations, an air-temperature link, an energy estimate, a 25-year change series, and a benchmark dataset.");

// ======================================================= 14. system
s = content("Delivered as a Web-GIS system anyone can use", "Methods and results");
const sys = [["Website (FastAPI + MapLibre)", "11 pages: heat map, hotspots, causes, who is at risk, accuracy, live cooling planner (ILP), ward reports, labelling"],
  ["Ask ThermOS", "natural-language questions over ward tables (DuckDB; keyword mode, Claude text-to-SQL when a key is set)"],
  ["Improve this ward", "pick trees, cool roofs or lake area for one ward; heat models re-run within 600 m: cooling, people, cost"],
  ["QGIS", "project, 14 print layouts and a 369-ward atlas (PyQGIS)"],
  ["Reproducibility", "restartable end-to-end pipeline, Makefile, unit tests, Docker, REST API, MIT licence"]];
sys.forEach((r, i) => row(s, 0.5, 1.45 + i * 1.08, 7.0, i + 1, r[0], r[1], [HEX.accent1, HEX.accent2, HEX.accent3, HEX.accent4, HEX.accent5][i]));
pic(s, MAP("05_lst10_day.png"), 1.414, 7.7, 1.45, 5.1, 3.7, { alt: "QGIS print layout: 10 m day LST" });
txt(s, "QGIS print layout (one of 14) generated by PyQGIS", { x: 7.7, y: 5.25, w: 5.1, h: 0.3, fontSize: 11, color: C.accent6 });
s.addNotes("Everything is usable, not just a report. The website has eleven pages; the cooling planner re-solves the integer programme live when you change the budget or the equity share. Every ward has its own page with an Improve this ward simulator: choose a number of trees, an area of cool roof or of lake to restore, and the day and night heat models are re-run for the ward and 600 metres around it, so you see the cooling, who benefits, neighbouring wards and the cost. For the most vulnerable ward only 184 trees fit, so the best 50 lakh mix adds cool roofs. The same is available as a REST API, and the QGIS project produces print-ready maps and a page per ward.");

// ======================================================= 15. conclusion
pres.addSection({ title: "Conclusion" });
s = pres.addSlide({ masterName: "CLOSING_DARK", sectionTitle: "Conclusion" });
s.addText("Conclusions and limitations", { placeholder: "title" });
const concl = [["10 m day and night heat maps", "0.86 K error, half that of interpolation; energy-conserving"],
  ["Explained, not just predicted", "SHAP + MGWR agree; thresholds give planners targets"],
  ["Plans that matter", "7.8× the cooling of a random plan at equal cost; equity is nearly free"]];
concl.forEach((c, i) => {
  const y = 1.6 + i * 1.5;
  s.addShape(pres.shapes.OVAL, { x: 0.6, y, w: 0.6, h: 0.6, fill: { color: [HEX.accent1, HEX.accent2, HEX.accent3][i] }, line: { color: [HEX.accent1, HEX.accent2, HEX.accent3][i] }, objectName: nm("marker") });
  txt(s, String(i + 1), { x: 0.6, y: y + 0.03, w: 0.6, h: 0.54, fontSize: 18, bold: true, color: C.background1, align: "center", valign: "middle" });
  txt(s, [{ text: c[0], options: { bold: true, breakLine: true, fontSize: 20, color: C.background1 } }, { text: c[1], options: { fontSize: 15, color: C.background2 } }],
    { x: 1.45, y: y - 0.05, w: 5.4, h: 1.2 });
});
s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: 7.3, y: 1.45, w: 5.45, h: 4.9, rectRadius: 0.12, fill: { color: HEX.dk1 }, line: { color: HEX.dk1 }, objectName: nm("limits_card") });
txt(s, [
  { text: "Limitations (honestly stated)", options: { bold: true, breakLine: true, fontSize: 18, color: C.accent2 } },
  { text: "No field campaign: validation is cross-sensor and physical", options: { bullet: true, breakLine: true } },
  { text: "10 m LST is a constrained estimate, not an observation", options: { bullet: true, breakLine: true } },
  { text: "Independent LULC labels are AI-assisted (disclosed)", options: { bullet: true, breakLine: true } },
  { text: "Cooling is model-based: natural experiment r = 0.73, but sizes likely overstated", options: { bullet: true, breakLine: true } },
  { text: "Landsat sees only ~10:40 IST; night relies on ECOSTRESS", options: { bullet: true } },
], { x: 7.6, y: 1.7, w: 4.9, h: 4.5, fontSize: 15, color: C.background1, paraSpaceAfter: 8 });
txt(s, "Also delivered: 4-page IGARSS 2027 paper · course report · benchmark dataset · AI assistance (Claude) disclosed", { x: 0.6, y: 6.6, w: 12, h: 0.4, fontSize: 14, color: C.accent6 });
s.addNotes("Three take-aways: street-scale maps day and night, explanations planners can act on, and plans that make every rupee count. We are upfront about the limits: no field data, the 10 m map is an estimate, the independent land-cover labels were AI-assisted, and cooling effects are model-based but supported by a natural experiment. Thank you; happy to take questions or demo the website.");

(async () => {
  const out = path.join(R, "reports/slides/ThermOS_AI_Slides.pptx");
  await pres.writeFile({ fileName: out });
  await applyTheme(out, THEME);
  console.log("wrote", out);
})();
