// ThermOS AI — router and shell
import { $, $$, gl, glossaryHTML } from "./core.js";

const ROUTES = {
  "": { mod: "overview", title: "Overview", sub: "Bengaluru's heat, by day and by night, at street scale" },
  map: { mod: "explore", title: "Heat map", sub: "Explore 10 m temperature, land cover and city form; compare any two layers" },
  hotspots: { mod: "hotspots", title: "Hotspots", sub: "Where heat clusters, tested statistically" },
  ward: { mod: "ward", title: "Ward report", sub: "Everything about one ward on one page" },
  drivers: { mod: "drivers", title: "Causes of heat", sub: "What makes a place hot — and the thresholds that matter" },
  vulnerability: { mod: "vulnerability", title: "Who is at risk", sub: "Heat Vulnerability Index (HVI) for the 369 wards" },
  evidence: { mod: "evidence", title: "How accurate?", sub: "How every result was checked" },
  plan: { mod: "plan", title: "Cooling planner", sub: "Pick the trees, cool roofs and lake restorations that help most per rupee" },
  ask: { mod: "ask", title: "Ask ThermOS", sub: "Ask a question about the wards in plain English" },
  label: { mod: "label", title: "Help validate", sub: "Check land-cover labels against satellite imagery" },
  about: { mod: "about", title: "About & data", sub: "Method, data sources, downloads and glossary" },
};

let cleanup = null;
async function route() {
  const [path, qs] = location.hash.replace(/^#\/?/, "").split("?");
  const key = ROUTES[path] ? path : "";
  const R = ROUTES[key];
  $$("#nav a").forEach((a) => a.classList.toggle("active", a.dataset.route === key));
  $("#pageTitle").innerHTML = gl(R.title);
  $("#pageSub").innerHTML = gl(R.sub);
  document.title = `${R.title} — ThermOS AI`;
  $("#sidebar").classList.remove("open");
  if (typeof cleanup === "function") { try { cleanup(); } catch (e) { /* ignore */ } }
  cleanup = null;
  const view = $("#view");
  view.scrollTop = 0;
  view.innerHTML = `<div class="loading"><div class="spinner"></div></div>`;
  try {
    const m = await import(`./views/${R.mod}.js`);
    cleanup = await m.render(view, new URLSearchParams(qs || ""));
  } catch (e) {
    console.error(e);
    view.innerHTML = `<div class="page"><div class="card"><h2>Something went wrong</h2><p class="muted">${e.message}</p></div></div>`;
  }
}

function drawer(open) {
  $("#drawer").classList.toggle("open", open);
  $("#scrim").classList.toggle("on", open);
}
$("#glossaryBody").innerHTML = glossaryHTML();
$("#glossaryBtn").onclick = () => drawer(true);
$("#drawerClose").onclick = () => drawer(false);
$("#scrim").onclick = () => { drawer(false); $("#sidebar").classList.remove("open"); };
$("#menuBtn").onclick = () => $("#sidebar").classList.toggle("open");
document.addEventListener("keydown", (e) => { if (e.key === "Escape") drawer(false); });
window.addEventListener("hashchange", route);
route();
