// ThermOS AI — 13-slide viva deck in plain words (pptxgenjs, structured deck)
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

// ---------------- viva deck: 12 slides, plain words
const SHOT = (f) => path.join(__dirname, "shots", f);
const SR = 1.631;
function say(slide, script, qa) {
  let t = "WHAT TO SAY\n" + script;
  if (qa && qa.length) t += "\n\nIF THE TA ASKS\n" + qa.map(([q, a]) => `Q: ${q}\nA: ${a}`).join("\n\n");
  slide.addNotes(t);
}
function card(slide, x, y, w, h, fill) {
  slide.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h, rectRadius: 0.12, fill: { color: fill || HEX.lt2 },
    line: { color: fill || HEX.lt2 }, objectName: nm("card") });
}
function bullets(slide, items, o) {
  txt(slide, items.map((t, i) => ({ text: t, options: Object.assign({ bullet: true }, i < items.length - 1 ? { breakLine: true } : {}) })),
    Object.assign({ fontSize: 16, paraSpaceAfter: 9 }, o));
}
function note(slide, text, x, y, w, h = 0.5) {
  txt(slide, text, { x, y, w, h, fontSize: 13, italic: true, color: C.text2 });
}

// ======================================================= 1. title
pres.addSection({ title: "Viva" });
let s = pres.addSlide({ masterName: "TITLE_DARK", sectionTitle: "Viva" });
s.addText("ThermOS AI: street-level heat maps and cooling plans for Bengaluru", { placeholder: "title" });
s.addText([
  { text: "We used free satellite data to find where Bengaluru is hottest, by day and by night, why, who is most at risk, and where planting trees or painting roofs white would help most.", options: { breakLine: true } },
  { text: " ", options: { breakLine: true, fontSize: 8 } },
  { text: "Manne Rohith Sai · Sunnapu Suhith Reddy · Attuluri Aakash · Chandala Tharun Sai Pranav", options: { breakLine: true, fontSize: 14 } },
  { text: "DAS 703 Geographic Information Systems · IIIT Bangalore", options: { fontSize: 14 } },
], { placeholder: "body" });
pic(s, LOC("hero_night.png"), 1.05, 7.6, 0.6, 5.2, 6.3, { alt: "Night heat map of Bengaluru at 10 m" });
txt(s, "Our night-time heat map of Bengaluru (bright = warmer)", { x: 7.6, y: 6.95, w: 5.2, h: 0.3, fontSize: 11, color: C.accent6 });
say(s, "Introduce the team. Our project is called ThermOS AI. In one sentence: we used free satellite images to map heat in Bengaluru street by street, for day and night, found out what makes places hot, found the people most at risk, and worked out where trees, white roofs or restored lakes would cool them most for the money. The picture is our night heat map: bright areas stay warm at night.",
  [["What does ThermOS stand for?", "Thermal + OS, like an operating system for city heat: one place for the maps, the reasons and the plans."]]);

// ======================================================= 2. problem
s = content("The problem, and the four questions we asked", "Viva");
txt(s, [
  { text: "The problem", options: { bold: true, fontSize: 19, color: C.text2, breakLine: true } },
  { text: "Bengaluru lost many trees and lakes to concrete, so some areas are much hotter than others.", options: { bullet: true, breakLine: true } },
  { text: "Free heat satellites are blurry: one pixel covers 100 m to 1 km, bigger than a whole street block.", options: { bullet: true, breakLine: true } },
  { text: "So a city cannot tell exactly which streets are hottest, why, or where cooling money should go.", options: { bullet: true } },
], { x: 0.5, y: 1.45, w: 5.7, h: 4.5, fontSize: 16, paraSpaceAfter: 12 });
const qs = [["1", "Where is it hottest, by day and by night?"], ["2", "Can we make the blurry heat images sharp, down to 10 m?"],
  ["3", "What makes a place hot: concrete, no trees, tall buildings?"], ["4", "Who is most at risk, and where should we cool first?"]];
qs.forEach((q, i) => {
  const y = 1.45 + i * 1.3;
  card(s, 6.6, y, 6.2, 1.1);
  s.addShape(pres.shapes.OVAL, { x: 6.85, y: y + 0.27, w: 0.56, h: 0.56, fill: { color: [HEX.accent3, HEX.accent1, HEX.accent4, HEX.accent5][i] }, line: { color: [HEX.accent3, HEX.accent1, HEX.accent4, HEX.accent5][i] }, objectName: nm("marker") });
  txt(s, q[0], { x: 6.85, y: y + 0.29, w: 0.56, h: 0.52, fontSize: 17, bold: true, color: C.background1, align: "center", valign: "middle" });
  txt(s, q[1], { x: 7.65, y: y + 0.1, w: 5.0, h: 0.9, fontSize: 16, valign: "middle" });
});
say(s, "Bengaluru has replaced a lot of trees and lakes with concrete, so heat is very uneven. The problem is that free heat satellites are blurry: one pixel is 100 metres or even 1 kilometre wide. So nobody can say exactly which streets are hottest, why, or where to spend cooling money. We asked four questions: where is it hottest by day and night; can we sharpen the images to 10 metres; what makes places hot; and who is most at risk and where to cool first.",
  [["Why Bengaluru?", "It is a fast-growing city that lost many lakes and trees, it was a case study in our GIS course, and all the data we needed is free."],
   ["What is LST?", "Land Surface Temperature: how hot the ground and roofs are, measured by satellites from the heat they give off. It is not the same as air temperature."]]);

// ======================================================= 3. data
s = content("What we used: only free, open data", "Viva");
const dat = [["Landsat", "daytime heat, 100 m, 116 images (2014–2025)"], ["ECOSTRESS", "night-time heat, 70 m, from the space station"],
  ["MODIS", "heat over 23 years (2003–2025), 1 km"], ["Sentinel-2", "sharp 10 m colour images of the ground"],
  ["Building & tree heights", "Google Open Buildings + Meta tree heights"], ["People & places", "population, 369 wards, parks, roads (OpenStreetMap)"]];
dat.forEach((d, i) => {
  const x = 0.5 + (i % 2) * 3.95, y = 1.45 + Math.floor(i / 2) * 1.7;
  card(s, x, y, 3.75, 1.5);
  txt(s, [{ text: d[0], options: { bold: true, breakLine: true, fontSize: 18, color: i < 3 ? C.accent1 : C.accent3 } }, { text: d[1], options: { fontSize: 14 } }],
    { x: x + 0.2, y: y + 0.18, w: 3.35, h: 1.2 });
});
pic(s, FIG("fig01_study_area.png"), 1.165, 8.6, 1.4, 4.2, 4.9, { alt: "Study area map" });
note(s, "Study area: Greater Bengaluru, 369 wards, with a ring of countryside around it for comparison.", 8.6, 6.35, 4.2);
say(s, "Everything we used is free. Landsat gives daytime heat at 100 metres. ECOSTRESS is a sensor on the International Space Station that gives us night-time heat. MODIS gives 23 years of history. Sentinel-2 gives sharp 10-metre pictures of the ground. Google and Meta give building and tree heights, and we used population data, the 369 ward boundaries and OpenStreetMap. We put all of these on the same grid in the same map projection so every pixel lines up.",
  [["Which coordinate system did you use?", "UTM zone 43 North (EPSG:32643), so distances and areas are in metres. All layers are put on one shared set of grids: 10, 30, 70, 100 and 1000 m."],
   ["How did you handle clouds?", "We used each satellite's cloud mask and kept only clear pixels, then combined many dates into one typical summer picture."]]);

// ======================================================= 4. big picture
s = content("Big picture: cooler than the countryside by day, hotter at night", "Viva");
pic(s, LOC("hero_day.png"), 1.053, 0.5, 1.35, 4.0, 4.6, { alt: "Daytime heat map" });
pic(s, LOC("hero_night.png"), 1.05, 4.65, 1.35, 4.0, 4.6, { alt: "Night-time heat map" });
txt(s, "Day", { x: 0.5, y: 6.0, w: 4.0, h: 0.35, fontSize: 15, bold: true, color: C.text2, align: "center" });
txt(s, "Night", { x: 4.65, y: 6.0, w: 4.0, h: 0.35, fontSize: 15, bold: true, color: C.text2, align: "center" });
stat(s, 9.0, 1.4, 3.8, 1.5, "1.3 °C cooler", "by day than the dry farmland around the city", HEX.accent3);
stat(s, 9.0, 3.1, 3.8, 1.5, "2.3 °C warmer", "at night than the countryside", HEX.accent1);
stat(s, 9.0, 4.8, 3.8, 1.5, "Getting worse", "night heat rises ~0.5 °C every 10 years", HEX.accent5);
say(s, "This is our first finding, from 23 years of data. Surprisingly, by day the city is about 1.3 degrees cooler than the countryside, because the farmland around Bengaluru is dry and bare and heats up fast, while the city has trees and shade. At night it flips: the city stays 2.3 degrees warmer, because concrete and buildings store heat and release it slowly. And night heat is getting worse, about half a degree every ten years. Night heat matters most for health and sleep, so our plans focus on night cooling.",
  [["What is an urban heat island?", "When a city is warmer than the countryside around it. We measured it as city temperature minus the temperature of a rural ring 2–12 km outside."],
   ["How do you know the trend is real?", "We used a Mann–Kendall trend test on 23 years of MODIS data; the night trend is statistically significant (p < 0.001)."]]);

// ======================================================= 5. sharper maps
s = content("Making blurry heat images sharp: 1 km → 100 m → 10 m", "Viva");
pic(s, FIG("fig03_scales.png"), 2.531, 0.5, 1.3, 12.3, 3.2, { alt: "Same area at 1 km, 100 m and 10 m" });
bullets(s, [
  "No satellite measures heat at 10 m, so there is no 10 m answer to learn from.",
  "Trick: we blurred 100 m images to 1 km and taught an AI model to sharpen them back, using the sharp 10 m photos, building and tree heights as hints.",
  "Then we used the same model to sharpen 100 m → 10 m. A rule makes sure the sharp map still averages to what the satellite measured.",
], { x: 0.5, y: 4.7, w: 8.2, h: 2.2, fontSize: 15, paraSpaceAfter: 6 });
stat(s, 9.0, 4.7, 3.8, 1.9, "Half the error", "0.86 °C average error vs 1.69 °C for simple smoothing", HEX.accent1);
say(s, "Our main AI part. No satellite measures heat at 10 metres, so we could not just train on 10-metre examples. The trick is called Wald's protocol: we took 100-metre Landsat heat images, blurred them to 1 kilometre, and trained a deep-learning model to sharpen them back to 100 metres, giving it sharp 10-metre clues like Sentinel-2 images, building heights and tree cover. Because the model learned to sharpen ten times, we then used it to go from 100 metres to 10. A physics rule makes sure the sharp map still averages exactly to what the satellite saw. Tested on areas it never saw, our error is 0.86 degrees, half of simple smoothing, which is 1.69.",
  [["Which model?", "A guided ResNet and a guided SwinIR (a transformer). Both are image super-resolution networks; 'guided' means they also get the sharp extra layers."],
   ["How did you test it fairly?", "We held back whole 8 km × 8 km blocks the model never saw during training, and also a whole year, and compared with six other methods (bicubic, TsHARP, DisTrad, ATPRK, random forest)."],
   ["How do you measure temperature from the satellite?", "From Landsat's thermal band with the radiative-transfer equation (correcting for the atmosphere and surface emissivity). It matches the official USGS product within about 0.9 °C."]]);

// ======================================================= 6. 10 m maps
s = content("Our 10 m heat maps: what they show", "Viva");
pic(s, FIG("fig04_lst10_day_night.png"), 2.307, 0.5, 1.3, 8.4, 3.75, { alt: "10 m day and night heat maps" });
bullets(s, [
  "Day: lakes and tree-lined areas are coolest; bare and paved land on the edge of the city is hottest.",
  "Night: the crowded western and central areas stay warm; the lake belt in the east cools down.",
  "Each 10 m pixel is about the size of a house plot, so planners can see individual streets.",
], { x: 0.5, y: 5.2, w: 8.4, h: 1.7, fontSize: 15, paraSpaceAfter: 5 });
card(s, 9.2, 1.35, 3.6, 5.5, HEX.lt2);
txt(s, [
  { text: "How we checked the heat values", options: { bold: true, fontSize: 16, color: C.text2, breakLine: true } },
  { text: "Against the official USGS (NASA) product: under 1 °C difference", options: { bullet: true, breakLine: true } },
  { text: "Water has a known behaviour: our lake temperatures are within 0.6 °C of air temperature", options: { bullet: true, breakLine: true } },
  { text: "Against other satellites (MODIS, ECOSTRESS): same pattern", options: { bullet: true } },
], { x: 9.4, y: 1.55, w: 3.2, h: 5.1, fontSize: 14, paraSpaceAfter: 8 });
say(s, "These are our 10-metre heat maps. By day, lakes and green areas are cool and the bare, paved edges of the city are hottest. At night, the crowded western and central areas stay warm while the eastern lake belt cools down. A 10-metre pixel is about one house plot, so you can see individual streets. We had no thermometers on the ground, so we checked our values against the official USGS product, against lakes, where water behaves predictably, and against other satellites.",
  [["Why no field data?", "We had no instruments or field team. We prepared a field kit for a future campaign, and used cross-satellite and physical checks instead."],
   ["Is a 10 m heat map a real measurement?", "No, it is an estimate guided by real measurements. It is constrained so it always agrees with what the satellite actually measured at 100 m."]]);

// ======================================================= 7. land cover + 3-D
s = content("What is on the ground: land cover, climate zones and 3-D shape", "Viva");
pic(s, FIG("fig16_lulc_lcz.png"), 2.122, 0.5, 1.3, 7.0, 3.3, { alt: "Land cover and Local Climate Zone maps" });
pic(s, FIG("fig17_3d_form.png"), 3.338, 0.5, 4.75, 7.0, 2.1, { alt: "Building height, sky view and tree cover maps" });
bullets(s, [
  "Land cover map (10 m): buildings, trees, grass, bare ground, water. We tried 5 methods; the best (SVM) was right 96 % of the time on test points.",
  "On a tougher independent check of 545 points it was right 71 % of the time; it mixes up grass and trees.",
  "Local Climate Zones: neighbourhood types like 'compact low-rise' or 'dense trees'. Compact low-rise areas are the warmest at night.",
  "GRASS GIS gave the 3-D shape: building heights, how much sky a street sees, and shadows.",
], { x: 7.8, y: 1.4, w: 5.0, h: 5.5, fontSize: 15, paraSpaceAfter: 12 });
say(s, "To explain heat, we first mapped what is on the ground. We made a 10-metre land-cover map with five classes and compared five methods: random forest, SVM, maximum likelihood, a hybrid Bayesian method and a U-Net deep-learning model. The best was SVM at 96 percent on test points, but on a tougher independent check of 545 points it was 71 percent, mostly because it mixes up grass and trees. We also mapped Local Climate Zones, which are standard neighbourhood types; compact low-rise areas are warmest at night. Finally, in GRASS GIS we computed building heights, the sky-view factor, meaning how much open sky a street sees, and shadows.",
  [["Why two accuracy numbers?", "96 % is on easy test points where several reference maps agree. 71 % is on independent random points checked against high-resolution imagery, which is the honest number. We report both."],
   ["Who checked the 545 points?", "They were interpreted from 0.6 m imagery with AI assistance, and we disclose that in the report."],
   ["What is the sky-view factor?", "The share of the sky visible from a point, from 0 (fully blocked) to 1 (open). Narrow streets between tall buildings have a low value and trap heat at night. We computed it with GRASS r.horizon."]]);

// ======================================================= 8. hotspots + causes
s = content("Where heat clusters, and what causes it", "Viva");
pic(s, FIG("fig08_hotspots.png"), 3.024, 0.5, 1.3, 12.3, 3.35, { alt: "Hot spot and cold spot maps" });
card(s, 0.5, 4.95, 4.0, 1.6); card(s, 4.65, 4.95, 4.0, 1.6); card(s, 8.8, 4.95, 4.0, 1.6);
txt(s, [{ text: "Daytime heat comes from", options: { bold: true, color: C.accent1, breakLine: true, fontSize: 16 } }, { text: "concrete and paving, and missing trees nearby", options: { fontSize: 15 } }], { x: 0.7, y: 5.05, w: 3.6, h: 1.7 });
txt(s, [{ text: "Night heat comes from", options: { bold: true, color: C.accent4, breakLine: true, fontSize: 16 } }, { text: "dense buildings that store heat, and low-lying ground", options: { fontSize: 15 } }], { x: 4.85, y: 5.05, w: 3.6, h: 1.7 });
txt(s, [{ text: "Tipping points", options: { bold: true, color: C.accent3, breakLine: true, fontSize: 16 } }, { text: "cooling starts once an area is reasonably green; heat jumps once about two-thirds is paved", options: { fontSize: 15 } }], { x: 9.0, y: 5.05, w: 3.6, h: 1.7 });
say(s, "Heat is not random: hot places sit next to other hot places. Statistical hot-spot tests, LISA and Getis-Ord Gi star, show a night hot spot over the dense western wards, in red, and a cool spot over the eastern lake belt, in blue. To find the causes we used a machine-learning model, XGBoost, explained with SHAP, plus a geographic regression called MGWR that lets causes differ from place to place. By day, heat comes from concrete and missing trees; at night, from dense buildings that store heat and low ground where warm air collects. We also found tipping points: cooling starts once an area is reasonably green, an NDVI of about 0.2, and heat jumps once about two-thirds of the ground is paved. The two methods agree on the main causes.",
  [["What is Moran's I?", "A number for how clustered a map is. Night heat scores 0.74 to 0.90 (strongly clustered; 0 would be random)."],
   ["What is MAUP and how did you handle it?", "The modifiable areal unit problem: results change with the size and shape of the zones. We repeated the tests on wards, a 500 m grid and hexagons, and the clustering held on all three."],
   ["What is SHAP?", "A way to explain a machine-learning model: it shows how much each factor pushed the temperature up or down at each place."],
   ["How good were the models?", "XGBoost explains about 82 % of daytime differences when tested on unseen areas; MGWR explains about 90 % at ward level. The night model is weaker (about 52 %)."]]);

// ======================================================= 9. vulnerability
s = content("Who is most at risk from heat", "Viva");
pic(s, MAP("12_hvi.png"), 1.414, 0.5, 1.3, 7.7, 5.45, { alt: "Ward heat-vulnerability map (QGIS)" });
txt(s, [
  { text: "We combined, for each ward", options: { bold: true, fontSize: 16, color: C.text2, breakLine: true } },
  { text: "how hot it gets (day and night)", options: { bullet: true, breakLine: true } },
  { text: "how many people live there, especially young children and the elderly", options: { bullet: true, breakLine: true } },
  { text: "how few trees, parks and hospitals are nearby", options: { bullet: true } },
], { x: 8.6, y: 1.4, w: 4.2, h: 2.4, fontSize: 15, paraSpaceAfter: 5 });
card(s, 8.6, 3.95, 4.2, 2.4, HEX.lt2);
txt(s, [
  { text: "Most at risk", options: { bold: true, fontSize: 16, color: C.accent5, breakLine: true } },
  { text: "Nele Maheshwaramma Temple", options: { bullet: { type: "number" }, breakLine: true } },
  { text: "Rajeshwarinagar", options: { bullet: { type: "number" }, breakLine: true } },
  { text: "Sangolli Rayanna", options: { bullet: { type: "number" }, breakLine: true } },
  { text: "Dayanand Nagara", options: { bullet: { type: "number" }, breakLine: true } },
  { text: "Bandi Reddy Circle", options: { bullet: { type: "number" } } },
], { x: 8.8, y: 4.1, w: 3.9, h: 2.6, fontSize: 15, paraSpaceAfter: 2 });
say(s, "Next, who is most at risk? We built a Heat Vulnerability Index for all 369 wards. It combines three things: how hot the ward gets by day and night, how many people live there, especially young children and the elderly, and how few trees, parks and hospitals are nearby. We weighted these with a standard method called AHP, and checked that the ranking barely changes if you use equal weights instead. The darkest red wards are dense western wards with warm nights. The top five are listed here.",
  [["How did you choose the weights?", "With AHP (Analytic Hierarchy Process), pairwise comparisons of importance. The consistency ratio was 0.004, well below the 0.1 limit. Equal and PCA weights give almost the same ranking (correlation 0.96)."],
   ["Where does population come from?", "WorldPop 2025, spread onto residential buildings (dasymetric mapping), plus Census 2011 for age groups."],
   ["Which software made this map?", "QGIS: we generated 14 print layouts and a 369-page ward atlas automatically with PyQGIS."]]);

// ======================================================= 10. plan
s = content("Where to cool: the best plan for ₹50 crore", "Viva");
pic(s, MAP("13_plan.png"), 1.414, 0.5, 1.3, 6.6, 4.65, { alt: "Optimised cooling plan map (QGIS)" });
txt(s, [
  { text: "How it works", options: { bold: true, fontSize: 16, color: C.text2, breakLine: true } },
  { text: "Options: trees, white (cool) roofs, restoring old lakes", options: { bullet: true, breakLine: true } },
  { text: "Only on real, possible places: never on roads, buildings, water or playgrounds", options: { bullet: true, breakLine: true } },
  { text: "Our heat model predicts the cooling at each place; people and risk are counted", options: { bullet: true, breakLine: true } },
  { text: "An optimiser picks the best set within the budget, with at least 40 % of money for the most at-risk wards", options: { bullet: true } },
], { x: 7.4, y: 1.4, w: 5.4, h: 3.3, fontSize: 14, paraSpaceAfter: 5 });
stat(s, 7.4, 4.85, 2.6, 1.6, "7.8× better", "than picking places at random", HEX.accent1, true, 24);
stat(s, 10.2, 4.85, 2.6, 1.6, "2,519 sites", "mostly trees, plus cool roofs", HEX.accent3, true, 24);
note(s, "Reality check on real land changes since 2016: right direction, but our model predicts more cooling than really happened.", 0.5, 6.05, 6.6, 0.8);
say(s, "Now, where should the city cool first? We considered three options: planting trees, painting roofs with a white cool coating, and restoring old lakes. We only allowed physically possible places, checked pixel by pixel: trees on open ground, coatings on real roofs, never on roads, buildings, water or playgrounds. For each place, our heat model predicts how much it would cool, and we weight that by how many people live there and how at-risk they are, with night cooling counted more. Then an optimiser, integer linear programming, picks the best set for the budget, with at least 40 percent of the money going to the most at-risk wards. For 50 crore rupees it picks 2,519 sites, mostly trees, and gives 7.8 times more cooling for vulnerable people than choosing at random. We also did a reality check on places that really changed since 2016: the model gets the direction right, but it predicts more cooling than really happened, so our numbers are best-case.",
  [["What is integer linear programming?", "An exact optimisation method: each site is a yes/no choice, and it finds the combination with the highest total benefit that stays within the budget. We used the HiGHS solver."],
   ["What do the options cost?", "About ₹4,000 per tree including 3 years of care, ₹300 per m² of cool roof, and ₹50 lakh per hectare of lake."],
   ["Does the fairness rule cost a lot?", "No, only 0.25 % of the total benefit."],
   ["How much does the city cool overall?", "Very little on average (about 0.05 °C); the cooling is local, up to about 4 °C right at the new trees. We say this honestly."]]);

// ======================================================= 11. what-if planner close-up
s = content("Inside the what-if planner: a street-level map of your plan", "Viva");
pic(s, SHOT("sim_map.jpg"), 1.912, 0.5, 1.3, 8.1, 4.24, { alt: "What-if planner map for the most vulnerable ward" });
txt(s, "Most vulnerable ward, ₹50 lakh plan: 125 trees + 14,977 m² of cool roof", { x: 0.5, y: 5.6, w: 8.1, h: 0.3, fontSize: 11, color: C.accent6 });
const feat = [["Real satellite photo underneath", "zoom down to single streets and houses"],
  ["Your change, drawn exactly", "solid green = trees to plant, solid white = roofs to coat, at 10 m"],
  ["Every possible place", "faded hatching: open ground, roofs, old lake beds; never roads or houses"],
  ["Where it gets cooler", "blue 100 m squares, darker = cooler; click one for its value; spills into neighbours"],
  ["Day or night", "switch the heat map and the cooling between day, night or off"],
  ["Context", "existing lakes and parks outlined; dashed ward boundary"]];
feat.forEach((f, i) => row(s, 8.85, 1.35 + i * 0.93, 3.95, i + 1, f[0], f[1], [HEX.accent6, HEX.accent2, HEX.accent4, HEX.accent3, HEX.accent1, HEX.accent5][i]));
card(s, 0.5, 6.0, 4.0, 0.9); card(s, 4.6, 6.0, 4.0, 0.9);
txt(s, [{ text: "Two ways to use it: ", options: { bold: true, color: C.text2 } }, { text: "choose the amounts, or give a budget and it finds the best mix", options: {} }], { x: 0.65, y: 6.08, w: 3.7, h: 0.78, fontSize: 13, valign: "middle" });
txt(s, [{ text: "Bottom bar: ", options: { bold: true, color: C.text2 } }, { text: "up to −0.55 °C day and −0.66 °C night at the sites; ward average −0.06 / −0.13 °C", options: {} }], { x: 4.75, y: 6.08, w: 3.7, h: 0.78, fontSize: 13, valign: "middle" });
say(s, "The city-wide plan is useful, but a ward officer needs to see their own streets. So we built a what-if planner, part of our website, that applies the same models to one ward. Here it is zoomed into the most vulnerable ward with a 50 lakh plan. Underneath is a real satellite photo, so you can zoom down to individual streets and houses. The solid green shapes are the trees we would plant and the solid white shapes are the roofs we would coat, drawn exactly at 10 metres. The faded hatching shows every place where an improvement is physically possible: open ground, roofs and old lake beds, never roads or houses. The blue squares, each 100 metres, show where it gets cooler: the darker, the cooler, and you can click any square to see its value. Some blue squares are outside the dashed ward boundary, because cooling spills over into neighbours. You can switch both the heat map and the cooling between day and night. Existing lakes and parks are outlined for context. The bar at the bottom sums it up: up to 0.55 degrees cooler by day and 0.66 at night at the sites themselves, and about 0.06 and 0.13 degrees on the ward average. You can either choose the amounts yourself or give a budget and let the optimiser find the best mix.",
  [["Why are the cooling squares 100 m and not 10 m?", "Our heat models that predict the effect of a change work on a 100 m grid (the resolution of the observed Landsat heat they were trained on). The planted trees and roofs themselves are placed and drawn exactly at 10 m."],
   ["Why does cooling appear outside the ward?", "The models include tree cover and paving within 300–500 m of each place, so greening one area also cools its neighbours. We re-run the models for every cell within 600 m of the ward."],
   ["Why are only 20 sites chosen here?", "This ward is very dense: only about 0.7 ha of open ground can take trees (184 trees), so the optimiser adds cool roofs. Space, not money, is the limit."],
   ["Where does the satellite photo come from?", "The Esri World Imagery basemap, used only for display."]]);

// ======================================================= 12. website
s = content("Our website: anyone can explore the maps and test ideas", "Viva");
pic(s, SHOT("web_overview_c.jpg"), SR, 0.5, 1.3, 6.05, 3.75, { alt: "Website home page" });
pic(s, SHOT("web_ward_impact_c.jpg"), SR, 6.75, 1.3, 6.05, 3.75, { alt: "Improve this ward simulator results" });
txt(s, "Home page: heat map and key findings", { x: 0.5, y: 5.1, w: 6.05, h: 0.3, fontSize: 11, color: C.accent6 });
txt(s, "“Improve this ward”: choose trees or cool roofs and see the result", { x: 6.75, y: 5.1, w: 6.05, h: 0.3, fontSize: 11, color: C.accent6 });
bullets(s, [
  "11 pages: zoomable heat maps, hotspots, causes, who is at risk, accuracy, a page for every ward, the cooling planner, and plain-English questions.",
  "“Improve this ward”: pick, say, 100 trees, and the site re-runs our heat model and shows how much cooler the ward gets and how many people benefit.",
], { x: 0.5, y: 5.5, w: 12.3, h: 1.4, fontSize: 14, paraSpaceAfter: 5 });
say(s, "We built a website so that anyone, for example a ward officer, can use the results. It has eleven pages: zoomable 10-metre heat maps, hotspots, causes, a vulnerability page, an accuracy page, a report page for every ward, the cooling planner, and a box where you can ask questions in plain English. On the right is the results panel of the what-if planner we just saw: for the plan you chose it shows how much cooler the ward gets by day and night, how many hectares cool down, and how many people benefit, including young children and the elderly. For the most vulnerable ward, only 184 trees physically fit, which shows space, not money, can be the limit.",
  [["What is it built with?", "A Python FastAPI server and a MapLibre web map. Run it with bin/web and open localhost:8000."],
   ["Can you show it live?", "Yes: start it with bin/web and open the Ward report page."]]);

// ======================================================= 13. conclusion
s = pres.addSlide({ masterName: "CLOSING_DARK", sectionTitle: "Viva" });
s.addText("What we found", { placeholder: "title" });
const fnd = [["Day vs night", "Bengaluru is cooler than the countryside by day but warmer at night, and night heat is rising."],
  ["Sharp maps", "AI made 10 m heat maps with half the error of simple smoothing."],
  ["Causes", "Concrete and missing trees by day; dense buildings at night. There are clear tipping points."],
  ["Action", "Dense western wards are most at risk; a smart plan cools them 7.8× more than a random one."]];
fnd.forEach((f, i) => {
  const y = 1.45 + i * 1.2, col = [HEX.accent3, HEX.accent1, HEX.accent4, HEX.accent2][i];
  s.addShape(pres.shapes.OVAL, { x: 0.6, y, w: 0.55, h: 0.55, fill: { color: col }, line: { color: col }, objectName: nm("marker") });
  txt(s, String(i + 1), { x: 0.6, y: y + 0.02, w: 0.55, h: 0.5, fontSize: 17, bold: true, color: C.background1, align: "center", valign: "middle" });
  txt(s, [{ text: f[0], options: { bold: true, breakLine: true, fontSize: 18, color: C.background1 } }, { text: f[1], options: { fontSize: 16, color: C.background2 } }],
    { x: 1.4, y: y - 0.05, w: 11.3, h: 1.1 });
});
txt(s, "Code, data, report and paper: github.com/Rohithmanne13/ThermOS-AI   ·   Thank you, questions?", { x: 0.6, y: 6.25, w: 12, h: 0.4, fontSize: 16, bold: true, color: C.accent2 });
txt(s, "AI assistance (Claude) was used for code, writing and checking labels, and is disclosed in the report.", { x: 0.6, y: 6.7, w: 11, h: 0.3, fontSize: 11, color: C.accent6 });
say(s, "To sum up. One: Bengaluru is cooler than the countryside by day but warmer at night, and night heat is rising. Two: our AI made 10-metre heat maps with half the error of simple smoothing. Three: daytime heat comes from concrete and missing trees, night heat from dense buildings, with clear tipping points. Four: the dense western wards are most at risk, and a smart plan cools them 7.8 times more than a random one. Everything, including the code, data, report and paper, is on GitHub. Thank you.",
  [["What are the limitations of your work?", "No thermometers on the ground (validation is against other satellites and lakes); the 10 m maps are estimates, not measurements; the cooling numbers are model predictions and probably on the high side; Landsat only sees about 10:40 am; the land-cover check labels were AI-assisted (disclosed)."],
   ["What would you do next?", "A field campaign with thermometers (we prepared a field kit), better calibration of the cooling sizes, and putting the website online for ward officers."],
   ["What was the hardest part?", "Getting reliable 10 m heat without any 10 m truth, and making sure planned sites were physically possible (not on roads or houses)."],
   ["Where are the deliverables?", "Report: reports/report; IGARSS paper: reports/paper_igarss; QGIS project and maps: qgis/ and outputs/maps; website: bin/web; all on GitHub."]]);

(async () => {
  const out = path.join(R, "reports/slides/ThermOS_AI_Viva.pptx");
  await pres.writeFile({ fileName: out });
  await applyTheme(out, THEME);
  console.log("wrote", out);
})();
