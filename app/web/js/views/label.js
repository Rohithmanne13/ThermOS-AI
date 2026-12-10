import { html, $, $$, gl, makeMap } from "../core.js";

const ROLES = [["label_annotator2", "Reviewer"], ["label_annotator1", "Annotator 1"], ["label_final", "Final decision"]];
const COLORS = { "Built-up": "#e3344d", "Tree canopy": "#3ccf6e", "Low vegetation": "#a6d96a", "Bare": "#d9b365", "Water": "#4ea1ff" };

export async function render(el) {
  let role = "label_annotator2", map, point;
  html(el, `<div class="page" style="max-width:1200px">
    <div class="card" style="margin-bottom:18px;display:flex;gap:18px;align-items:center;flex-wrap:wrap">
      <div><h2>Check the land-cover map</h2><p class="lead" style="margin:2px 0 0">Look at the 10 m square in the middle and pick what mostly covers it.
        Your answers improve the accuracy estimate of the Land Use / Land Cover (LULC) map.</p></div>
      <div style="margin-left:auto" class="seg" id="roles">${ROLES.map(([k, n]) => `<button data-v="${k}" class="${k === role ? "on" : ""}">${n}</button>`).join("")}</div>
    </div>
    <div id="lb"></div></div>`);
  const load = async () => {
    const r = await (await fetch(`/api/labels/next?role=${role}`)).json();
    if (!r.point) { $("#lb").innerHTML = `<div class="card"><h2>All ${r.total} points are labelled for this role ✓</h2></div>`; return; }
    point = r.point;
    $("#lb").innerHTML = gl(`<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px">
        <b>Point ${point.point_id}</b><span class="small muted">${r.done} of ${r.total} done</span></div>
      <div class="progress" style="margin-bottom:16px"><div style="width:${(100 * r.done / r.total).toFixed(1)}%"></div></div>
      <div class="label-grid">
        <div><img class="chipimg" src="${point.chip}" alt="Very High Resolution (VHR) image chip"><p class="small faint">120 m × 120 m Very High Resolution (VHR) image; red box = the 10 m cell to label</p></div>
        <div class="minimap"><div id="sm" style="position:absolute;inset:0"></div></div>
      </div>
      ${role === "label_final" ? `<p class="note" style="margin-top:12px">Annotator 1 said <b>${point.annotator1 || "—"}</b> · Reviewer said <b>${point.annotator2 || "—"}</b></p>` : ""}
      <div class="classbtns">${r.classes.map((c, i) => `<button data-c="${c}"><span style="color:${COLORS[c]}">■</span>${c} <kbd>${i + 1}</kbd></button>`).join("")}
        <button data-c="unclear">Unclear / mixed <kbd>U</kbd></button></div>`);
    $$(".classbtns button").forEach((b) => b.onclick = () => save(b.dataset.c));
    map?.remove();
    const d = 5 / 111320, e = d / Math.cos(point.lat * Math.PI / 180);
    map = await makeMap($("#sm"), { satellite: true, bounds: [[point.lon - 6 * e, point.lat - 6 * d], [point.lon + 6 * e, point.lat + 6 * d]], padding: 0 });
    map.addSource("c", { type: "geojson", data: { type: "Feature", geometry: { type: "Polygon", coordinates: [[[point.lon - e, point.lat - d], [point.lon + e, point.lat - d], [point.lon + e, point.lat + d], [point.lon - e, point.lat + d], [point.lon - e, point.lat - d]]] } } });
    map.addLayer({ id: "c", type: "line", source: "c", paint: { "line-color": "#ff2a2a", "line-width": 2.5 } });
  };
  const save = async (label) => {
    await fetch("/api/labels", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ point_id: point.point_id, role, label }) });
    load();
  };
  const key = (e) => {
    if (e.target.tagName === "INPUT" || !point) return;
    const C = ["Built-up", "Tree canopy", "Low vegetation", "Bare", "Water"];
    if (e.key >= "1" && e.key <= "5") save(C[+e.key - 1]); else if (e.key.toLowerCase() === "u") save("unclear");
  };
  document.addEventListener("keydown", key);
  $$("#roles button").forEach((b) => b.onclick = () => { $$("#roles button").forEach((x) => x.classList.toggle("on", x === b)); role = b.dataset.v; load(); });
  await load();
  return () => { document.removeEventListener("keydown", key); map?.remove(); };
}
