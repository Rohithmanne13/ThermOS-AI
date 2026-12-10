// ThermOS AI — full 15-minute presentation with backup slides (pptxgenjs, structured deck)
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
function stat(slide, x, y, w, h, value, label, fill, dark = true, vsize = 30) {
  slide.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h, rectRadius: 0.12, fill: { color: fill },
    line: { color: fill }, objectName: nm("stat_card") });
  txt(slide, value, { x: x + 0.2, y: y + 0.15, w: w - 0.4, h: h * 0.5, fontSize: vsize, bold: true,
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

// ---------------- extra helpers for the full deck
const SHOT = (f) => path.join(__dirname, "shots", f);
const SR = 1.632;            // cropped website screenshot ratio
let clock = 0;               // running talk time (s) for the timing cue in the notes
const mmss = (t) => `${Math.floor(t / 60)}:${String(t % 60).padStart(2, "0")}`;
function notes(slide, secs, text) {
  if (!secs) { slide.addNotes(`[Backup slide: show only if asked]\n\n${text}`); return; }
  clock += secs;
  slide.addNotes(`[About ${secs} s · ends at ${mmss(clock)}]\n\n${text}`);
}
function card(slide, x, y, w, h, fill) {
  slide.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h, rectRadius: 0.12, fill: { color: fill || HEX.lt2 },
    line: { color: fill || HEX.lt2 }, objectName: nm("card") });
}
function caption(slide, text, x, y, w) {
  txt(slide, text, { x, y, w, h: 0.3, fontSize: 11, color: C.accent6 });
}
function table(slide, rows, o) {
  const head = rows[0].map((h) => ({ text: h, options: { bold: true, color: C.background1, fill: { color: HEX.dk2 } } }));
  const body = rows.slice(1).map((r, i) => r.map((c) => ({ text: String(c), options: { fill: { color: i % 2 ? "FFFFFF" : HEX.lt2 } } })));
  slide.addTable([head, ...body], Object.assign({ fontSize: 13, color: C.text1, border: { type: "solid", pt: 0.5, color: "D9D6E0" },
    margin: 0.06, valign: "middle", objectName: nm("table") }, o));
}
const barOpts = (title, colors, max, extra = {}) => Object.assign({ barDir: "bar", chartColors: colors, varyColors: true, showValue: true,
  dataLabelPosition: "outEnd", dataLabelFormatCode: "0.00", showLegend: false, showTitle: true, title,
  valGridLine: { color: "E6E6E6", size: 0.5 }, catGridLine: { style: "none" }, valAxisMinVal: 0, valAxisMaxVal: max,
  catAxisOrientation: "maxMin", objectName: nm("chart") }, chartTxt, extra);
const grey = (n) => Array(n).fill(HEX.accent6);

// ======================================================= 1. title
pres.addSection({ title: "Introduction" });
let s = pres.addSlide({ masterName: "TITLE_DARK", sectionTitle: "Introduction" });
s.addText("ThermOS AI: 10 m day–night heat maps and cooling plans for Bengaluru", { placeholder: "title" });
s.addText([
  { text: "Explainable GeoAI for urban heat mapping, driver attribution and optimal cooling-intervention planning", options: { breakLine: true } },
  { text: " ", options: { breakLine: true, fontSize: 8 } },
  { text: "Manne Rohith Sai · Sunnapu Suhith Reddy · Attuluri Aakash · Chandala Tharun Sai Pranav", options: { breakLine: true, fontSize: 14 } },
  { text: "DAS 703 Geographic Information Systems · IIIT Bangalore", options: { breakLine: true, fontSize: 14 } },
  { text: "github.com/Rohithmanne13/ThermOS-AI", options: { fontSize: 14, color: C.accent2 } },
], { placeholder: "body" });
pic(s, LOC("hero_night.png"), 1.05, 7.6, 0.6, 5.2, 6.3, { alt: "10 m night land-surface temperature map of Bengaluru" });
txt(s, "Night land-surface temperature at 10 m (ECOSTRESS, super-resolved)", { x: 7.6, y: 6.95, w: 5.2, h: 0.3, fontSize: 11, color: C.accent6 });
notes(s, 25, "Good morning. We are team ThermOS AI. In one line: we turn free satellite data into 10-metre heat maps of Bengaluru for both day and night, explain why each place is hot, find the people most at risk, and choose the trees, cool roofs and lake restorations that help them most per rupee. The picture is our super-resolved night temperature map: bright means warm.");

// ======================================================= 2. problem + RQs
s = content("Heat is uneven, coarse data hide it, and cooling money is limited", "Introduction");
txt(s, [
  { text: "The problem", options: { bold: true, fontSize: 18, color: C.text2, breakLine: true } },
  { text: "Bengaluru replaced trees and lakes with concrete, so some neighbourhoods are degrees hotter than others.", options: { bullet: true, breakLine: true } },
  { text: "Free thermal satellites see only 100 m (Landsat) to 1 km (MODIS): too coarse for streets and blocks.", options: { bullet: true, breakLine: true } },
  { text: "Studies use city averages and linear correlations, missing non-linear and place-specific effects.", options: { bullet: true, breakLine: true } },
  { text: "So it is unclear where heat is worst, what drives it, and where cooling helps the most people per rupee.", options: { bullet: true } },
], { x: 0.5, y: 1.45, w: 5.6, h: 5.2, fontSize: 15, paraSpaceAfter: 10 });
const rqs = [["RQ1", "How do day and night surface heat islands vary across neighbourhoods and Local Climate Zones?"],
  ["RQ2", "How accurately can deep-learning downscaling produce 10 m LST, versus bicubic and regression methods?"],
  ["RQ3", "Which 2-D and 3-D factors drive heat, are there thresholds, and how do effects vary over the city?"],
  ["RQ4", "Which wards are most heat-vulnerable, and which plan gives them the most cooling per rupee?"]];
rqs.forEach((r, i) => {
  const y = 1.45 + i * 1.3;
  card(s, 6.5, y, 6.3, 1.15);
  txt(s, r[0], { x: 6.7, y: y + 0.2, w: 0.9, h: 0.75, fontSize: 22, bold: true, fontFace: THEME.headFontFace, color: [C.accent3, C.accent1, C.accent4, C.accent5][i], valign: "middle" });
  txt(s, r[1], { x: 7.65, y: y + 0.12, w: 5.0, h: 0.95, fontSize: 14, valign: "middle" });
});
notes(s, 45, "Why this project? Bengaluru has lost much of its tree cover and lakes, and heat is very uneven: some neighbourhoods are several degrees hotter than others. But free thermal satellites are coarse, 100 metres at best, so they cannot show street-level heat. Most studies use city averages and simple correlations. So we asked four research questions: how the day and night heat islands vary across neighbourhoods and climate zones; whether deep learning can give accurate 10-metre temperature; which 2-D and 3-D factors drive heat, with thresholds; and which wards are most vulnerable and which plan cools them most per rupee.");

// ======================================================= 3. day-night flip
s = content("Cooler than the countryside by day, hotter at night", "Introduction");
stat(s, 0.5, 1.45, 3.1, 1.55, "−1.3 K", "day: city vs rural ring (MODIS, pre-monsoon)", HEX.accent3);
stat(s, 0.5, 3.2, 3.1, 1.55, "+2.3 K", "night: city vs rural ring", HEX.accent1);
stat(s, 0.5, 4.95, 3.1, 1.55, "+0.46 K", "per decade: night heat-island growth (2003–2025, p < 0.001)", HEX.accent5);
pic(s, FIG("fig02_modis_suhi.png"), 2.493, 3.9, 1.45, 8.9, 5.1, { alt: "MODIS seasonal SUHI and trends" });
notes(s, 40, "First, the big picture from 23 years of MODIS. Surprisingly, by day the city is about 1.3 K cooler than its rural ring, because the dry farmland around Bengaluru heats up faster than the irrigated, tree-lined core. At night it flips: the city is 2.3 K warmer, and this night heat island is growing by almost half a kelvin per decade, which is statistically significant. Night heat is what affects sleep and health, so our plans give night cooling 60 percent of the weight.");

// ======================================================= 4. objectives + pipeline
s = content("Five objectives, one reproducible GIS pipeline", "Introduction");
const objs = [
  ["O1  Land cover & Local Climate Zones", "RF, SVM, MLC, Hybrid Bayesian, U-Net; LCZ by rules, RF and a foundation-model CNN"],
  ["O2  LST, heat island, 10 m super-resolution", "Landsat + ECOSTRESS + MODIS; guided deep SR by day and night; SUHI, UTFVI"],
  ["O3  Why is it hot?", "GRASS 3-D form, LISA/Gi*, OLS/GWR/MGWR, XGBoost + SHAP, thresholds"],
  ["O4  Who is vulnerable?", "Ward heat-vulnerability index (AHP) with weight uncertainty"],
  ["O5  Where to cool?", "Trees, cool roofs, lakes: ILP + NSGA-II under budget and equity; web GIS"],
];
const ocol = [HEX.accent3, HEX.accent1, HEX.accent4, HEX.accent5, HEX.accent2];
objs.forEach((o, i) => row(s, 0.5, 1.5 + i * 1.08, 6.3, i + 1, o[0], o[1], ocol[i]));
pic(s, FIG("fig00_pipeline.png"), 1.156, 7.1, 1.35, 5.7, 5.55, { alt: "Pipeline diagram" });
notes(s, 35, "These are the five objectives from our proposal, and the diagram shows how they connect. Land cover and climate zones; temperature retrieval and super-resolution; explaining the drivers; a vulnerability index; and optimised cooling plans with a web GIS. Everything runs from one restartable, scripted pipeline, so the full study can be reproduced from open data.");

// ======================================================= 5. data
pres.addSection({ title: "Data and heat mapping" });
s = content("Open data only: thermal sensors, 3-D form and people", "Data and heat mapping");
const dat = [["116", "Landsat 8/9 scenes\n2014–2025, 100 m thermal"], ["184", "ECOSTRESS overpasses\n51 at night, 70 m"],
  ["2,090", "MODIS 8-day images\n2003–2025, 1 km"], ["10 m", "Sentinel-2 composites\n2017–2025 (+ Sentinel-1)"],
  ["2.5-D", "Open Buildings heights\n+ Meta canopy height"], ["369", "GBA wards · WorldPop\nOSM · ERA5 · Census"]];
dat.forEach((d, i) => {
  const x = 0.5 + (i % 3) * 2.75, y = 1.45 + Math.floor(i / 3) * 2.5;
  card(s, x, y, 2.5, 2.25);
  txt(s, d[0], { x: x + 0.2, y: y + 0.25, w: 2.1, h: 0.8, fontSize: 32, bold: true, fontFace: THEME.headFontFace, color: i < 3 ? C.accent1 : C.accent3 });
  txt(s, d[1], { x: x + 0.2, y: y + 1.15, w: 2.1, h: 1.1, fontSize: 14 });
});
pic(s, FIG("fig01_study_area.png"), 1.165, 8.85, 1.4, 4.0, 5.2, { alt: "Study area map" });
txt(s, "All layers warped once onto nested UTM 43N grids (10 / 30 / 70 / 100 / 1000 m)", { x: 0.5, y: 6.45, w: 8.1, h: 0.3, fontSize: 13, color: C.accent6 });
notes(s, 35, "All inputs are free. 116 Landsat scenes for daytime temperature, 184 ECOSTRESS overpasses including 51 at night, 2,090 MODIS images for the 23-year context, Sentinel-2 for 10-metre guidance, Google Open Buildings and Meta canopy height for 3-D form, and WorldPop, OpenStreetMap, ERA5 and the 369 ward boundaries for people and weather. Every layer is warped once onto a family of nested grids, so everything lines up pixel for pixel.");

// ======================================================= 6. LST retrieval
s = content("Our LST retrieval is the most accurate of three methods", "Data and heat mapping");
s.addChart(pres.charts.BAR, [{ name: "RMSE vs USGS (K)", labels: ["Single-channel RTE (ours)", "Split-window", "Mono-window"], values: [0.94, 2.35, 2.73] }],
  Object.assign({ x: 0.5, y: 1.45, w: 6.6, h: 4.3 }, barOpts("RMSE against the USGS ST product (K), 116 scenes", [HEX.accent1, HEX.accent6, HEX.accent6], 3.2)));
stat(s, 7.5, 1.45, 5.3, 1.3, "+0.6 K", "lake water LST − ERA5 air temperature (known emissivity)", HEX.accent3);
stat(s, 7.5, 2.95, 5.3, 1.3, "r = 0.71", "spatial agreement with same-day MODIS (119 pairs)", HEX.accent4);
stat(s, 7.5, 4.45, 5.3, 1.3, "+0.12 K", "bias vs USGS city-wide; −0.01 K over lakes", HEX.dk2);
txt(s, "Radiative transfer with USGS atmospheric layers + NDVI-threshold emissivity. No field radiometers: validation is cross-sensor plus a physical check on lakes.", { x: 0.5, y: 6.05, w: 12.3, h: 0.6, fontSize: 14, italic: true, color: C.text2 });
notes(s, 40, "We retrieve temperature ourselves, using the single-channel radiative-transfer equation with USGS atmospheric layers and emissivity from NDVI thresholds. Against the official USGS product the error is 0.94 K with almost no bias, much better than mono-window or split-window. Since we had no field instruments, we also checked water, whose emissivity is known: lake temperatures sit within 0.6 K of air temperature. MODIS agrees spatially at r 0.71.");

// ======================================================= 7. SR method
s = content("Super-resolution: learn at coarse scale, apply at fine scale", "Data and heat mapping");
pic(s, FIG("fig03_scales.png"), 2.531, 0.5, 1.3, 12.3, 3.0, { alt: "Same area at 1 km, 100 m and 10 m" });
const srm = [["Wald's protocol", "no 10 m thermal truth exists: train 1 km → 100 m on Landsat, then apply the same ×10 step 100 m → 10 m"],
  ["19 guidance layers", "Sentinel-2 indices and bands, building height/volume, canopy, sky-view factor, terrain, WorldCover"],
  ["Physics-constrained", "loss = L1 + SSIM + consistency; back-projection makes the 10 m map average exactly to the observed LST"],
  ["Day and night models", "Guided ResNet and Guided SwinIR by day; ECOSTRESS 490 → 70 → 10 m at night"]];
srm.forEach((r, i) => {
  const x = 0.5 + (i % 2) * 6.25, y = 4.55 + Math.floor(i / 2) * 1.2;
  row(s, x, y, 6.0, i + 1, r[0], r[1], [HEX.accent1, HEX.accent2, HEX.accent3, HEX.accent4][i]);
});
notes(s, 45, "The core GeoAI part. There is no 10-metre thermal satellite, so there is no 10-metre truth to train on. We use Wald's protocol: degrade Landsat from 100 metres to 1 kilometre, train a network to recover 100 metres using 19 guidance layers such as Sentinel-2 indices, building height and canopy, and then apply the same ten-times step from 100 metres to 10. A physics term in the loss and a back-projection step guarantee the 10-metre map averages exactly back to what the satellite saw. We train separate day and night models.");

// ======================================================= 8. SR results
s = content("Guided super-resolution halves the interpolation error", "Data and heat mapping");
s.addChart(pres.charts.BAR, [{ name: "Day RMSE (K)", labels: ["Guided SwinIR (ours)", "Guided ResNet (ours)", "ResNet without 3-D", "Random forest", "TsHARP", "ATPRK", "Bicubic", "DisTrad"],
  values: [0.86, 0.87, 0.91, 1.36, 1.40, 1.65, 1.69, 1.88] }],
  Object.assign({ x: 0.5, y: 1.4, w: 7.2, h: 4.6 }, barOpts("Day RMSE on spatial hold-out blocks (K), 75 scenes", [HEX.accent1, HEX.accent1, HEX.accent2, ...grey(5)], 2.2, { catAxisLabelFontSize: 11 })));
stat(s, 8.1, 1.45, 4.7, 1.25, "SSIM 0.85 · R² 0.87", "day SwinIR; bicubic only 0.28 SSIM", HEX.accent1);
stat(s, 8.1, 2.9, 4.7, 1.25, "0.57 K vs 0.59 K", "night ResNet vs bicubic: night heat is smooth", HEX.accent4);
stat(s, 8.1, 4.35, 4.7, 1.25, "0.83 K vs 1.65 K", "temporal hold-out (unseen year), day", HEX.accent3);
txt(s, "Ablations: without 3-D layers 0.91 K; without the physics loss 0.87 K. Model does not transfer across sensors or times of day.", { x: 0.5, y: 6.2, w: 12.3, h: 0.6, fontSize: 14, italic: true, color: C.text2 });
notes(s, 40, "Does it work? On held-out spatial blocks, our guided SwinIR reaches 0.86 K error against 1.69 for bicubic interpolation and 1.36 for the best classical method, random forest, so we halve the error, with SSIM 0.85. It also holds on an unseen year. At night the gain is small, 0.57 against 0.59, because night temperature is spatially smooth. Removing building and tree heights makes the day model worse, so 3-D form helps. This answers RQ2.");

// ======================================================= 9. maps
s = content("10 m maps: cool lakes by day, warm dense wards at night", "Data and heat mapping");
pic(s, FIG("fig04_lst10_day_night.png"), 2.307, 0.5, 1.35, 12.3, 5.2, { alt: "10 m day and night LST maps" });
txt(s, "At 10 m, built-up pixels are −0.89 K (day) and +1.20 K (night) vs matched rural pixels. LCZ definition: −0.43 / +1.06 K. Uncertainty is mapped too.", { x: 0.5, y: 6.6, w: 12.3, h: 0.35, fontSize: 14, italic: true, color: C.text2 });
notes(s, 30, "Here are the results. Left, daytime: lakes and the tree-lined core are the coolest places, bare and paved land on the fringe is hottest. Right, night: the dense western and central wards stay warm while the eastern lake belt cools. The 10-metre heat-island numbers agree with MODIS: about minus 0.9 K by day and plus 1.2 K at night. This answers the first part of RQ1.");

// ======================================================= 10. LULC / LCZ
pres.addSection({ title: "Understanding heat" });
s = content("Land cover and climate zones, validated independently", "Understanding heat");
pic(s, FIG("fig16_lulc_lcz.png"), 2.122, 0.5, 1.35, 7.6, 3.6, { alt: "LULC and LCZ maps" });
pic(s, FIG("fig07_lst_by_lcz.png"), 2.526, 0.5, 5.0, 7.6, 1.95, { alt: "LST by LCZ" });
stat(s, 8.5, 1.4, 4.3, 1.2, "96.2 %", "SVM accuracy on consensus test labels (5 classifiers)", HEX.dk2);
stat(s, 8.5, 2.75, 4.3, 1.2, "70.6 %", "on 545 independent VHR points (81.4 % unambiguous)", HEX.accent1);
stat(s, 8.5, 4.1, 4.3, 1.2, "OA 0.90", "LCZ CNN from the SSL4EO foundation model", HEX.accent3);
txt(s, "By LCZ: water 8.6 K cooler than low plants by day; compact low-rise 1.45 K warmer at night.", { x: 8.5, y: 5.5, w: 4.3, h: 1.0, fontSize: 13, italic: true, color: C.text2 });
notes(s, 40, "Objective 1. We compared five land-cover classifiers: random forest, SVM, maximum likelihood, a hybrid Bayesian method and a U-Net. On test labels built from agreement between reference maps, SVM reaches 96 percent, but that is optimistic, so we also built an independent sample of 545 points from 0.6-metre imagery. There it scores 71 percent, or 81 on unambiguous points; the main confusion is low vegetation versus trees. For Local Climate Zones the foundation-model CNN is best at 0.90. Temperatures differ strongly by zone: water is 8.6 K cooler by day, compact low-rise is 1.45 K warmer at night. That completes RQ1.");

// ======================================================= 11. 3-D morphology
s = content("3-D city form from GRASS GIS: heights, sky view and shadows", "Understanding heat");
pic(s, FIG("fig17_3d_form.png"), 3.338, 0.5, 1.35, 12.3, 3.7, { alt: "Building height, canopy height, sky-view factor and shadow maps" });
stat(s, 0.5, 5.3, 3.9, 1.3, "SVF", "sky-view factor from r.horizon (16 directions)", HEX.accent4);
stat(s, 4.7, 5.3, 3.9, 1.3, "Shadows", "r.sunmask at the Landsat overpass; r.sun irradiance", HEX.accent2, false);
stat(s, 8.9, 5.3, 3.9, 1.3, "r = 0.999", "GRASS vs our numba re-implementation (SVF)", HEX.accent3);
notes(s, 25, "To describe the city in 3-D we built a digital surface model from building heights and tree canopy, and used GRASS GIS to compute the sky-view factor, shadows at the exact satellite overpass time and solar irradiance. We cross-checked GRASS against our own fast re-implementation, and they agree at r 0.999. These 3-D layers feed both the super-resolution and the driver models.");

// ======================================================= 12. spatial stats
s = content("Heat is strongly clustered, especially at night", "Understanding heat");
pic(s, FIG("fig08_hotspots.png"), 3.024, 0.5, 1.35, 12.3, 4.05, { alt: "LISA and Gi* hot spots" });
const mor = [["0.74 / 0.83 / 0.90", "night Moran's I: wards / 500 m grid / H3 hexagons"], ["395 of 1,214", "fine hot-spot hexes inside ward hot spots (MAUP)"], ["4 km", "variogram range = cross-validation block size"]];
mor.forEach((m, i) => stat(s, 0.5 + i * 4.15, 5.55, 3.95, 1.3, m[0], m[1], [HEX.accent1, HEX.accent5, HEX.accent4][i]));
notes(s, 35, "Spatial statistics. Night temperature is very strongly clustered: Moran's I is 0.74 on wards, 0.83 on a 500-metre grid and 0.90 on H3 hexagons. Gi star with false-discovery correction finds a night hot spot over the western and central wards and a cold spot on the eastern lake belt. Because results change with the zoning, the modifiable areal unit problem, we repeated everything at three scales: only a third of fine-scale hot-spot hexagons fall inside ward-level hot spots, so ward maps hide detail. The 4-kilometre variogram range sets our cross-validation block size.");

// ======================================================= 13. drivers
s = content("Drivers: built cover by day, building mass at night", "Understanding heat");
pic(s, FIG("fig09_shap.png"), 2.52, 0.5, 1.35, 7.9, 3.2, { alt: "SHAP importance" });
pic(s, FIG("fig10_thresholds.png"), 3.359, 0.5, 4.7, 7.9, 2.3, { alt: "SHAP thresholds" });
stat(s, 8.8, 1.4, 4.0, 1.15, "NDVI 0.20", "cooling sets in above this", HEX.accent3);
stat(s, 8.8, 2.7, 4.0, 1.15, "Imperv. 0.66", "warming changes slope here", HEX.accent1);
stat(s, 8.8, 4.0, 4.0, 1.15, "R² 0.82 · 0.91", "XGBoost (4 km spatial CV) · MGWR wards", HEX.accent4);
txt(s, "SHAP and MGWR agree: ρ 0.93 (sky-view factor), 0.90 (NDVI) by day; 0.96 (imperviousness) at night.", { x: 8.8, y: 5.35, w: 4.0, h: 1.2, fontSize: 13, italic: true, color: C.text2 });
notes(s, 45, "Objective 3 and RQ3: what makes a place hot? We fit models only on observed temperatures, never on our own super-resolved maps, to avoid circular reasoning. XGBoost with SHAP reaches R-squared 0.82 under strict spatial cross-validation. By day, built-up indices, imperviousness and missing canopy dominate; at night, building plan fraction, elevation and albedo, meaning stored heat and cold air draining to low ground. SHAP curves give planners targets: cooling starts above NDVI 0.2, and warming steepens above two-thirds impervious. Multiscale GWR raises ward R-squared to about 0.9 and shows the effects vary by place, and its local effects agree with SHAP.");

// ======================================================= 14. HVI
s = content("Most exposed: dense western wards with warm nights", "Understanding heat");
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
txt(s, "Exposure (day + night) · population and sensitive groups · lack of trees, parks, hospitals. AHP CR 0.004; 1,000 Monte-Carlo weightings; Sobol indices.", { x: 8.7, y: 5.65, w: 4.1, h: 1.1, fontSize: 13, italic: true, color: C.text2 });
notes(s, 35, "Objective 4: who is at risk? The heat-vulnerability index combines night and day exposure, population with children and elderly, and lack of coping options such as trees, parks and hospitals. Population is mapped dasymetrically onto residential buildings. Weights come from AHP with a consistency ratio of 0.004, and the ranking barely changes with equal or PCA weights: Spearman 0.96. The most vulnerable wards are dense western wards with warm nights, led by Nele Maheshwaramma Temple Ward. The map is our QGIS print layout.");

// ======================================================= 15. feasibility + method
pres.addSection({ title: "Planning cooling" });
s = content("Candidate sites are real places, checked pixel by pixel at 10 m", "Planning cooling");
pic(s, MAP("13_plan.png"), 1.414, 7.0, 1.3, 5.8, 4.1, { alt: "Optimised plan map (QGIS)" });
const fz = [["404 km²", "open ground for trees"], ["300 km²", "roofs for cool coatings"], ["21 ha", "old lake bed, 13 lakes"]];
fz.forEach((f, i) => stat(s, 0.5 + i * 2.15, 1.4, 2.0, 1.6, f[0], f[1], [HEX.accent3, HEX.accent6, HEX.accent4][i], true, 24));
txt(s, [
  { text: "Never on buildings, roads, footpaths, water, playgrounds, airfields or rail (OSM + Open Buildings + JRC)", options: { bullet: true, breakLine: true } },
  { text: "Costs: ₹4,000 per tree · ₹300 per m² cool roof · ₹50 lakh per ha of lake", options: { bullet: true, breakLine: true } },
  { text: "Each option re-predicted by the day and night heat models, including spill-over to neighbours", options: { bullet: true, breakLine: true } },
  { text: "Benefit = Σ population × HVI × (0.6 ΔT night + 0.4 ΔT day)", options: { bullet: true, breakLine: true } },
  { text: "ILP (HiGHS): budget, one level per site, ≥ 40 % of spend in the most vulnerable fifth of wards", options: { bullet: true } },
], { x: 0.5, y: 3.3, w: 6.2, h: 3.6, fontSize: 14, paraSpaceAfter: 6 });
caption(s, "QGIS print layout of the optimised ₹50 crore plan", 7.0, 5.5, 5.8);
notes(s, 40, "Objective 5: where to cool. We only allow physically possible places, checked pixel by pixel at 10 metres: trees only on open vegetated ground, cool roofs only on mapped roofs, lakes only on old lake bed that is still empty. Never on buildings, roads, footpaths, water or playgrounds. Each option has a cost, and its cooling is predicted by re-running our day and night heat models, so spill-over to neighbours counts. The benefit weights cooling by population and vulnerability, with night at 60 percent. An integer linear programme then picks the best set under the budget, with at least 40 percent of the money going to the most vulnerable fifth of wards.");

// ======================================================= 16. plan results
s = content("An optimised ₹50 crore plan cools 7.8× more than random", "Planning cooling");
s.addChart(pres.charts.BAR, [{ name: "Relative benefit", labels: ["ILP, equity 40 % (ours)", "Greedy benefit/cost", "Uniform per ward", "Cool roofs only", "Most-vulnerable-first", "Random", "Hottest-first", "Lakes only"],
  values: [1.00, 0.98, 0.70, 0.57, 0.17, 0.13, 0.11, 0.09] }],
  Object.assign({ x: 0.5, y: 1.4, w: 6.4, h: 4.5 }, barOpts("Vulnerability-weighted cooling at equal cost (relative to ILP)", [HEX.accent1, ...grey(7)], 1.2)));
const pr = [["2,519", "sites: mostly trees, plus cool roofs"], ["39 %", "of spend in the most vulnerable wards"], ["0.25 %", "benefit given up for the equity rule"], ["4.1 K", "strongest local daytime cooling"]];
pr.forEach((p, i) => stat(s, 7.3 + (i % 2) * 2.8, 1.4 + Math.floor(i / 2) * 1.75, 2.6, 1.55, p[0], p[1], [HEX.accent1, HEX.accent5, HEX.accent3, HEX.accent4][i]));
txt(s, [
  { text: "City-wide mean change is small (−0.05 K by day): cooling is local.", options: { bullet: true, breakLine: true } },
  { text: "NSGA-II: trees cool mainly by day, cool roofs add night cooling.", options: { bullet: true, breakLine: true } },
  { text: "Each extra crore buys less: benefit per crore falls from 3,554 (₹10 cr) to 1,186 (₹250 cr).", options: { bullet: true } },
], { x: 7.3, y: 5.0, w: 5.5, h: 1.6, fontSize: 14, paraSpaceAfter: 4 });
notes(s, 45, "The result for a 50 crore budget: 2,519 sites, mostly tree planting plus cool roofs, with 39 percent of the money in the most vulnerable wards. Compared at equal cost, it gives 7.8 times the vulnerability-weighted cooling of a random plan and 8.8 times a hottest-first plan. Greedy comes within 2.3 percent, and the equity rule costs only a quarter of a percent of benefit, so fairness is nearly free. We are honest that city-wide averages barely move, minus 0.05 K, because the cooling is local, up to 4 K at the sites. The multi-objective search shows trees cool by day and cool roofs add night cooling. This answers RQ4.");

// ======================================================= 17. natural experiment
s = content("Reality check: the pattern holds, but the size is overstated", "Planning cooling");
pic(s, FIG("fig15_natural_experiment.png"), 1.012, 0.5, 1.3, 5.5, 5.5, { alt: "Natural experiment scatter" });
const ne = [["r = 0.73", "predicted vs observed LST change, 13,171 cells whose land cover really changed (2016/17 → 2023/25)", HEX.accent3],
  ["72 %", "sign agreement; slope 0.80", HEX.accent4],
  ["−0.80 vs −0.16 K", "mean predicted vs observed change: treat absolute cooling as an upper estimate", HEX.accent5]];
ne.forEach((n, i) => stat(s, 6.4, 1.4 + i * 1.65, 6.4, 1.45, n[0], n[1], n[2]));
txt(s, "The model was trained on 2023–25 data, so this is supporting evidence, not proof of causality.", { x: 6.4, y: 6.4, w: 6.4, h: 0.5, fontSize: 13, italic: true, color: C.text2 });
notes(s, 30, "Can we trust these counterfactuals? We used a natural experiment: 13 thousand places whose land cover really changed between 2016 and 2025. Predicted and observed temperature changes correlate at 0.73, with 72 percent sign agreement. But we want to be upfront: on average the model predicts minus 0.8 K where minus 0.16 K was observed, so the pattern is right but the size is overstated. We treat our cooling numbers as upper estimates.");

// ======================================================= 18. extensions
s = content("Extensions: parks, lakes, walking routes, air temperature, energy", "Planning cooling");
const ext = [["4.6 K", "Lakes cool their surroundings", "up to ~400 m by day; parks 0.6 K up to ~300 m"],
  ["0.8 K", "Cooler walking routes", "from metro stations: only 4 % longer, up to 4.3 K cooler"],
  ["r 0.85", "LST vs air temperature (ERA5)", "but LST is ≈ 10 K warmer at the overpass"],
  ["5.4 GWh", "AC electricity avoided per year", "by the plan's cool roofs (indicative)"],
  ["2–4 K", "Day cool island since 2000", "city cooler than its rural ring in every dry-season epoch"],
  ["+5 %", "Sentinel-1 radar", "raises classification accuracy (0.88 → 0.93)"]];
ext.forEach((e, i) => {
  const x = 0.5 + (i % 3) * 4.15, y = 1.45 + Math.floor(i / 3) * 2.6;
  card(s, x, y, 3.95, 2.35);
  txt(s, e[0], { x: x + 0.25, y: y + 0.2, w: 3.45, h: 0.8, fontSize: 32, bold: true, fontFace: THEME.headFontFace, color: [C.accent3, C.accent3, C.accent4, C.accent1, C.accent5, C.accent4][i], valign: "middle" });
  txt(s, [{ text: e[1], options: { bold: true, breakLine: true, color: C.text2, fontSize: 16 } }, { text: e[2], options: { fontSize: 14 } }],
    { x: x + 0.25, y: y + 1.05, w: 3.45, h: 1.2 });
});
notes(s, 30, "We also added several extensions. Lakes cool their surroundings by 4.6 K up to about 400 metres; parks by 0.6 K. Heat-aware walking routes from metro stations are only 4 percent longer but 0.8 K cooler. Surface temperature correlates with air temperature but is about 10 K higher at midday, a reminder not to confuse the two. The plan's cool roofs would avoid about 5 gigawatt-hours of air-conditioning electricity per year. And Landsat back to 2000 shows the daytime cool-island pattern in every epoch.");

// ======================================================= 19. website
pres.addSection({ title: "Delivery" });
s = content("A web GIS anyone can use: 11 pages, live planning", "Delivery");
pic(s, SHOT("web_overview_c.jpg"), SR, 0.5, 1.35, 6.05, 3.85, { alt: "Website overview page" });
pic(s, SHOT("web_plan_c.jpg"), SR, 6.75, 1.35, 6.05, 3.85, { alt: "Website cooling planner page" });
caption(s, "Overview: key findings, day/night map", 0.5, 5.25, 6.05);
caption(s, "Cooling planner: re-solves the ILP live for any budget, equity share and mix", 6.75, 5.25, 6.05);
txt(s, "FastAPI back end + MapLibre GL / Chart.js front end · heat map with swipe compare · hotspots · causes · who is at risk · accuracy · ward reports · Ask ThermOS (plain-English questions → SQL) · validation labelling · REST API", { x: 0.5, y: 5.75, w: 12.3, h: 0.9, fontSize: 14, color: C.text2 });
notes(s, 35, "Everything is usable, not just a report. We built a web GIS with a FastAPI back end and MapLibre maps. It has eleven pages: a 10-metre heat map where you can swipe between layers, hotspots, causes, vulnerability with live re-weighting, the accuracy evidence, a page per ward, and a question box. The cooling planner on the right re-solves the integer programme live in a few seconds whenever you change the budget, the equity share or the intervention mix, and shows the exact chosen sites.");

// ======================================================= 20. ward simulator
s = content("“Improve this ward”: test any intervention in any ward", "Delivery");
pic(s, SHOT("web_ward_impact_c.jpg"), SR, 0.5, 1.35, 6.05, 3.85, { alt: "Ward simulator results" });
pic(s, SHOT("web_ward_map_c.jpg"), SR, 6.75, 1.35, 6.05, 3.85, { alt: "Ward simulator cooling map" });
txt(s, [
  { text: "Example: the most vulnerable ward (rank 1). ", options: { bold: true } },
  { text: "Only 184 trees fit, so the best ₹50 lakh mix is 125 trees + ~15,000 m² of cool roof: −0.06 K day and −0.13 K night on the ward mean, up to −0.66 K locally; ~3,100 residents in cooled cells.", options: {} },
], { x: 0.5, y: 5.4, w: 12.3, h: 0.8, fontSize: 14 });
txt(s, "Places the amount on feasible 10 m sites, best first → changes the features → re-runs both heat models within 600 m → cooling, people, neighbours, cost, CO₂, AC energy.", { x: 0.5, y: 6.25, w: 12.3, h: 0.6, fontSize: 13, italic: true, color: C.text2 });
notes(s, 40, "The newest feature is Improve this ward. A planner picks a number of trees, an area of cool roof or of lake to restore, or just a budget. The system places it on the ward's feasible 10-metre sites, best places first, changes the land-surface features and re-runs both heat models for every cell within 600 metres, so neighbours are included. For the most vulnerable ward, only 184 trees physically fit, so the best 50 lakh mix adds cool roofs: the ward average drops 0.06 K by day and 0.13 K at night, up to 0.66 K locally, for about 3,100 residents. If the data cannot load, it shows an error, never made-up numbers.");

// ======================================================= 21. QGIS + reproducibility
s = content("QGIS cartography, open code and an open dataset", "Delivery");
pic(s, MAP("05_lst10_day.png"), 1.414, 0.5, 1.35, 6.4, 4.55, { alt: "QGIS print layout: 10 m day LST" });
caption(s, "QGIS print layout (one of 14) generated by PyQGIS; plus a 369-ward atlas", 0.5, 5.95, 6.4);
const rep = [["Reproducible", "one restartable scripted pipeline, Makefile, unit tests, Docker, fixed seeds"],
  ["Open code", "github.com/Rohithmanne13/ThermOS-AI (MIT licence)"],
  ["Open dataset", "ThermOS-BLR v1 super-resolution benchmark, CC BY 4.0 (GitHub release)"],
  ["Papers", "20-page course report and a 4-page IGARSS 2027 paper"]];
rep.forEach((r, i) => row(s, 7.3, 1.5 + i * 1.25, 5.5, i + 1, r[0], r[1], [HEX.accent1, HEX.accent2, HEX.accent3, HEX.accent4][i]));
notes(s, 25, "For cartography we generate a QGIS project with 14 print layouts, each with legend, scale bar, north arrow and sources, plus an atlas page for each of the 369 wards. Everything is reproducible: one restartable pipeline, tests and a Docker image. The code is public on GitHub under MIT, and the super-resolution benchmark dataset is released under CC BY 4.0. We also wrote a full course report and a 4-page paper for IGARSS 2027.");

// ======================================================= 22. limitations
pres.addSection({ title: "Conclusion" });
s = content("Limitations, stated honestly", "Conclusion");
const lim = [["No field campaign", "validation is cross-sensor (USGS, MODIS, ECOSTRESS) and physical (lakes)"],
  ["10 m LST is an estimate", "a constrained statistical downscaling, not an observation; does not transfer across sensors"],
  ["Overpass times", "Landsat sees only ~10:40 IST; ECOSTRESS night overpasses are irregular"],
  ["Model-based cooling", "correlational; natural experiment supports the pattern but suggests sizes are overstated"],
  ["Night model weaker", "spatial-CV R² 0.52 at night vs 0.82 by day"],
  ["Labels and proxies", "independent LULC labels AI-assisted (disclosed); Census 2011 and coarse population proxies"]];
lim.forEach((l, i) => row(s, 0.5 + (i % 2) * 6.25, 1.5 + Math.floor(i / 2) * 1.45, 6.0, i + 1, l[0], l[1], [HEX.accent5, HEX.accent1, HEX.accent2, HEX.accent4, HEX.accent3, HEX.accent6][i]));
txt(s, "AI use: a generative AI assistant (Claude) helped write code, edit text and photo-interpret the validation labels; the team checked all results and takes full responsibility.", { x: 0.5, y: 6.0, w: 12.3, h: 0.7, fontSize: 13, italic: true, color: C.text2 });
notes(s, 30, "We want to be clear about the limits. We had no field instruments, so validation is cross-sensor and physical. The 10-metre map is a constrained estimate, not an observation. Landsat only sees mid-morning, and night data are irregular. Cooling effects are model-based, and the natural experiment says the sizes are probably overstated. The night model is weaker than the day model. And the independent land-cover labels were AI-assisted, which we disclose, as we disclose that an AI assistant helped with code and writing.");

// ======================================================= 23. conclusion
s = pres.addSlide({ masterName: "CLOSING_DARK", sectionTitle: "Conclusion" });
s.addText("What we found: answers to the four research questions", { placeholder: "title" });
const concl = [["RQ1  Day–night flip", "city −1.3 K by day, +2.3 K at night, night island growing 0.46 K/decade; dense low-rise warmest at night"],
  ["RQ2  10 m LST works", "0.86 K error, half of bicubic; energy-conserving; 3-D form helps"],
  ["RQ3  Drivers and thresholds", "built cover by day, building mass at night; NDVI 0.20 and imperviousness 0.66; SHAP and MGWR agree"],
  ["RQ4  Plans that matter", "dense western wards most vulnerable; optimised plan 7.8× random at equal cost; equity nearly free"]];
concl.forEach((c, i) => {
  const y = 1.55 + i * 1.3;
  const col = [HEX.accent3, HEX.accent1, HEX.accent4, HEX.accent2][i];
  s.addShape(pres.shapes.OVAL, { x: 0.6, y, w: 0.6, h: 0.6, fill: { color: col }, line: { color: col }, objectName: nm("marker") });
  txt(s, String(i + 1), { x: 0.6, y: y + 0.03, w: 0.6, h: 0.54, fontSize: 18, bold: true, color: C.background1, align: "center", valign: "middle" });
  txt(s, [{ text: c[0], options: { bold: true, breakLine: true, fontSize: 19, color: C.background1 } }, { text: c[1], options: { fontSize: 15, color: C.background2 } }],
    { x: 1.45, y: y - 0.05, w: 7.0, h: 1.2 });
});
s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: 8.9, y: 1.5, w: 3.85, h: 3.9, rectRadius: 0.12, fill: { color: HEX.dk1 }, line: { color: HEX.dk1 }, objectName: nm("next_card") });
txt(s, [
  { text: "Next steps", options: { bold: true, breakLine: true, fontSize: 18, color: C.accent2 } },
  { text: "Field campaign with the prepared kit", options: { bullet: true, breakLine: true } },
  { text: "Calibrate cooling sizes with more natural experiments", options: { bullet: true, breakLine: true } },
  { text: "Public deployment of the website", options: { bullet: true, breakLine: true } },
  { text: "Work with ward officers on real plans", options: { bullet: true } },
], { x: 9.15, y: 1.75, w: 3.4, h: 3.5, fontSize: 15, color: C.background1, paraSpaceAfter: 8 });
txt(s, "Thank you · Questions?   ·   github.com/Rohithmanne13/ThermOS-AI", { x: 0.6, y: 6.6, w: 12, h: 0.4, fontSize: 15, bold: true, color: C.accent2 });
notes(s, 35, "To sum up against our research questions. One: Bengaluru is a cool island by day and a growing heat island at night, and dense low-rise areas are warmest at night. Two: guided deep super-resolution gives 10-metre temperature with half the error of interpolation. Three: built cover drives daytime heat and building mass drives night heat, with clear thresholds planners can use. Four: the dense western wards are most vulnerable, and an optimised plan delivers 7.8 times the cooling of a random plan at the same cost, with equity almost free. Next we would like a field campaign, better calibration of cooling sizes and a public deployment. Thank you, we are happy to take questions or show the live website.");

// ======================================================= APPENDIX (backup for questions)
pres.addSection({ title: "Backup slides" });
s = content("Backup A · Super-resolution benchmark (all methods)", "Backup slides");
table(s, [["Hold-out", "Method", "Scenes", "RMSE (K)", "SSIM", "R²"],
  ["Day, spatial", "Guided SwinIR", "75", "0.86", "0.85", "0.87"], ["Day, spatial", "Guided ResNet ensemble", "75", "0.86", "0.84", "0.87"],
  ["Day, spatial", "ResNet without physics loss", "75", "0.87", "0.84", "0.87"], ["Day, spatial", "ResNet without 3-D layers", "75", "0.91", "0.82", "0.86"],
  ["Day, spatial", "Random forest / TsHARP", "75", "1.36 / 1.40", "0.74 / 0.64", "0.70 / 0.67"], ["Day, spatial", "ATPRK / Bicubic / DisTrad", "25 / 75 / 75", "1.65 / 1.69 / 1.88", "0.66 / 0.28 / 0.51", "0.51 / 0.52 / 0.36"],
  ["Day, temporal", "SwinIR vs bicubic", "13", "0.84 vs 1.65", "0.84", "0.85"],
  ["Night, spatial", "Guided ResNet vs bicubic", "24", "0.57 vs 0.59", "0.49 vs 0.46", "0.85 vs 0.85"],
  ["Night, temporal", "Guided ResNet vs bicubic", "6", "0.34 vs 0.35", "0.55 vs 0.51", "0.92 vs 0.92"]],
  { x: 0.5, y: 1.4, w: 12.3, colW: [1.8, 3.6, 1.4, 2.0, 1.9, 1.6] });
txt(s, "Wald protocol, 1 km → 100 m (day, ×10) and 490 → 70 m (night, ×7); held-out 8 × 8 km blocks; Wilcoxon tests vs bicubic in reports/tables.", { x: 0.5, y: 5.6, w: 12.3, h: 0.5, fontSize: 13, italic: true, color: C.text2 });
notes(s, 0, "Backup: full super-resolution numbers, if asked.");

s = content("Backup B · Land cover and climate-zone accuracy", "Backup slides");
s.addChart(pres.charts.BAR, [{ name: "OA", labels: ["SVM", "Hybrid Bayesian (FCLS)", "Max. likelihood", "U-Net (ResNet-34)", "Random forest"], values: [0.962, 0.960, 0.958, 0.890, 0.874] }],
  Object.assign({ x: 0.5, y: 1.4, w: 6.4, h: 4.2 }, barOpts("Overall accuracy on 2,000 consensus test labels", [HEX.accent1, ...grey(4)], 1.1, { dataLabelFormatCode: "0.000" })));
table(s, [["Check", "Result"], ["Independent VHR sample (545 pts)", "OA 70.6 %, κ 0.62"], ["Unambiguous points (370)", "OA 81.4 %"],
  ["Agreement: WorldCover / Esri / Bhuvan", "70 % / 67 % / 44 %"], ["LCZ CNN (SSL4EO)", "OA 0.90, κ 0.86"], ["Sentinel-1 added to RF", "0.879 → 0.928"],
  ["LCZ vs global LCZ map", "31 % agreement"]], { x: 7.2, y: 1.45, w: 5.6, colW: [3.3, 2.3] });
notes(s, 0, "Backup: classifier comparison. Consensus labels are optimistic; the independent VHR sample is the honest number.");

s = content("Backup C · Driver models: global vs local", "Backup slides");
s.addChart(pres.charts.BAR, [
  { name: "OLS", labels: ["Day, wards", "Night, wards", "Day, 1 km grid", "Night, 1 km grid"], values: [0.78, 0.56, 0.72, 0.59] },
  { name: "GWR", labels: ["Day, wards", "Night, wards", "Day, 1 km grid", "Night, 1 km grid"], values: [0.88, 0.90, 0.90, 0.92] },
  { name: "MGWR", labels: ["Day, wards", "Night, wards", "Day, 1 km grid", "Night, 1 km grid"], values: [0.91, 0.90, 0.90, 0.90] }],
  Object.assign({ x: 0.5, y: 1.4, w: 7.0, h: 4.6, barDir: "col", chartColors: [HEX.accent6, HEX.accent2, HEX.accent1], showValue: true, dataLabelPosition: "outEnd",
    dataLabelFormatCode: "0.00", showLegend: true, legendPos: "b", legendFontFace: "+mn-lt", legendFontSize: 12, showTitle: true, title: "R² by model and unit",
    valGridLine: { color: "E6E6E6", size: 0.5 }, catGridLine: { style: "none" }, valAxisMinVal: 0, valAxisMaxVal: 1.05, objectName: nm("chart") }, chartTxt));
table(s, [["100 m model (4 km block CV)", "Day R²", "Night R²"], ["OLS", "0.75", "0.37"], ["Random forest", "0.81", "0.52"], ["XGBoost", "0.82", "0.52"],
  ["XGBoost without 3-D", "0.80", "–"], ["XGBoost + coordinates", "0.83", "0.72"]], { x: 7.8, y: 1.45, w: 5.0, colW: [2.8, 1.1, 1.1] });
txt(s, "GeoShapley: location effect 0.28 K by day and the largest single term at night (0.38 K) → missing drivers such as cold-air drainage.", { x: 7.8, y: 4.6, w: 5.0, h: 1.4, fontSize: 13, italic: true, color: C.text2 });
notes(s, 0, "Backup: OLS vs GWR vs MGWR, and the 100 m machine-learning models.");

s = content("Backup D · Plan strategies at ₹50 crore and sensitivity", "Backup slides");
table(s, [["Strategy", "Benefit", "× random", "Top-quintile spend"],
  ["ILP, equity ≥ 40 % (ours)", "107,872", "7.8×", "39 %"], ["ILP, no equity", "108,141", "7.8×", "30 %"], ["Greedy benefit/cost", "105,360", "7.6×", "29 %"],
  ["Trees only (ILP)", "105,541", "7.6×", "–"], ["Uniform per ward", "75,231", "5.4×", "–"], ["Cool roofs only (ILP)", "61,212", "4.4×", "–"],
  ["Most-vulnerable-first", "18,663", "1.3×", "–"], ["Random", "13,841", "1.0×", "16 %"], ["Hottest-first", "12,257", "0.9×", "38 %"]],
  { x: 0.5, y: 1.4, w: 6.6, colW: [2.8, 1.3, 1.1, 1.4], fontSize: 12 });
s.addChart(pres.charts.BAR, [{ name: "Benefit per ₹ crore", labels: ["₹10 cr", "₹25 cr", "₹50 cr", "₹100 cr", "₹250 cr"], values: [3554, 2693, 2157, 1685, 1186] }],
  Object.assign({ x: 7.4, y: 1.4, w: 5.4, h: 3.6 }, barOpts("Benefit per ₹ crore falls as the budget grows", [HEX.accent1, HEX.accent1, HEX.accent1, HEX.accent1, HEX.accent1], 4200,
    { barDir: "col", varyColors: false, dataLabelFormatCode: "#,##0", catAxisOrientation: "minMax" })));
txt(s, "Cool-roof cost ×0.5 → benefit 124,558 (roofs 36 % of spend); ×1.5 → 105,249. Lakes-only uses 2 fringe lakes (₹16.5 cr): no open old lake bed remains inside the wards.", { x: 7.4, y: 5.2, w: 5.4, h: 1.5, fontSize: 13, italic: true, color: C.text2 });
notes(s, 0, "Backup: every strategy and the budget and cost sensitivity.");

s = content("Backup E · Data sources and licences", "Backup slides");
table(s, [["Data", "Use", "Licence"], ["Landsat 8/9 C2 L2 (USGS)", "day LST, 100 m", "public domain"], ["ECOSTRESS, MODIS (NASA)", "night LST, climatology", "NASA open data"],
  ["Sentinel-1/2, Copernicus DEM, ERA5", "guidance, terrain, air temperature", "Copernicus licence"],
  ["Open Buildings 2.5D, Meta canopy height", "3-D form", "CC BY 4.0"], ["WorldCover, Esri LULC, Dynamic World", "reference land cover", "CC BY 4.0"],
  ["WorldPop, Census 2011", "population, sensitivity", "CC BY 4.0 / open"], ["OpenStreetMap, ward boundaries", "parks, roads, wards", "ODbL"],
  ["JRC Global Surface Water", "lakes, old lake beds", "free with attribution"], ["Esri World Imagery", "validation photo-interpretation only", "not redistributed"]],
  { x: 0.5, y: 1.4, w: 12.3, colW: [4.4, 4.6, 3.3] });
notes(s, 0, "Backup: every data source and its licence.");

(async () => {
  const out = path.join(R, "reports/slides/ThermOS_AI_Presentation_15min.pptx");
  await pres.writeFile({ fileName: out });
  await applyTheme(out, THEME);
  console.log("wrote", out, "talk time", mmss(clock));
})();
