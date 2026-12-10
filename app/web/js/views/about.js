import { html, $, getJSON, glossaryHTML, gl } from "../core.js";

const DATA = [
  ["Landsat 8/9", "USGS / NASA · 2014–2025", "Daytime surface temperature (116 scenes)"],
  ["ECOSTRESS", "NASA · 2018–2025", "Night-time surface temperature (51 night passes)"],
  ["MODIS", "NASA · 2003–2025", "20-year heat-island trend"],
  ["Sentinel-2 & Sentinel-1", "European Space Agency (Copernicus)", "10 m greenness, paving, water, radar"],
  ["Open Buildings 2.5D", "Google", "Building heights (2016, 2023)"],
  ["Canopy height", "Meta / World Resources Institute", "Tree height and cover"],
  ["WorldPop", "University of Southampton", "Population and age groups, 2025"],
  ["OpenStreetMap", "OSM contributors", "Parks, lakes, hospitals, streets"],
  ["ERA5", "ECMWF via Open-Meteo", "Air temperature, humidity, radiation"],
  ["GBA wards", "OpenCity / Bharatlas", "369 ward boundaries"],
];
const DL = { report: ["Project report", "PDF"], paper: ["Research paper (IGARSS 2027)", "PDF"], slides: ["Presentation", "PowerPoint"],
  atlas: ["Ward atlas — one page per ward", "PDF"], dataset: ["Open dataset (super-resolution benchmark)", "ZIP"], plan: ["Cooling plan sites", "GIS file (GeoPackage)"], hvi: ["Ward vulnerability layer", "GIS file (GeoPackage)"] };

export async function render(el) {
  const dl = await getJSON("/api/downloads").catch(() => ({}));
  html(el, `<div class="page">
    <div class="grid g-side">
      <div class="card"><h2>How ThermOS AI works</h2>
        <p class="muted">Satellites measure surface temperature at 70 m–1 km. We sharpen it to 10 m with a deep-learning model guided by
          Sentinel-2 images and the 3-D shape of buildings and trees, while making sure the sharp map always averages back to what the satellite saw.
          Machine learning (XGBoost with SHAP) and spatial statistics (MGWR, LISA, Gi*) explain the causes; a Heat Vulnerability Index (HVI) finds who is at risk;
          and an optimiser (ILP) chooses cooling projects within a budget. Everything is built with open data and runs in one reproducible pipeline
          (Python, GRASS GIS, QGIS).</p>
        <img class="figure" src="/fig/fig00_pipeline.png" alt="Pipeline diagram" style="margin-top:8px"></div>
      <div class="grid" style="align-content:start">
        <div class="card"><h2>Downloads</h2><div class="list-rows" style="margin-top:8px">${Object.entries(DL).filter(([k]) => dl[k]).map(([k, [n, t]]) =>
          `<a href="/download/${k}"><span class="grow">${n}<small>${t} · ${dl[k].mb} MB</small></span><span class="c-amber">⬇</span></a>`).join("")}</div></div>
        <div class="card"><h2>Team</h2><p class="muted" style="margin:6px 0 0">Manne Rohith Sai · Sunnapu Suhith Reddy · Attuluri Aakash · Chandala Tharun Sai Pranav</p>
          <p class="small faint" style="margin:8px 0 0">DAS 703 Geographic Information Systems (GIS), International Institute of Information Technology Bangalore</p>
          <p class="small" style="margin:12px 0 0">For developers: the planner and ward data are also available as an API — <a href="/docs" target="_blank">open the API docs</a>.</p></div>
      </div>
    </div>
    <div class="section-title"><h2>Data sources</h2><span class="small muted">all free and open</span></div>
    <div class="grid g3">${DATA.map(([n, s, u]) => `<div class="card" style="padding:16px"><b>${n}</b><div class="small faint">${s}</div><div class="small muted" style="margin-top:6px">${u}</div></div>`).join("")}</div>
    <div class="section-title"><h2>Glossary</h2><span class="small muted">hover any underlined abbreviation on the site to see its meaning</span></div>
    <div class="card"><div class="grid g2" style="gap:0 28px" id="gls"></div></div>
  </div>`);
  $("#gls").innerHTML = glossaryHTML();
}
