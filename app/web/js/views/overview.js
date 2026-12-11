import { html, $, $$, makeMap, setRaster, legendHTML, gl } from "../core.js";

const ICON = {
  map: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="m9 4-6 2v14l6-2 6 2 6-2V4l-6 2z"/></svg>',
  pin: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M12 22c4-3.5 7-7.2 7-11a7 7 0 0 0-14 0c0 3.8 3 7.5 7 11z"/></svg>',
  bars: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M4 20V10M10 20V4M16 20v-7"/></svg>',
  people: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="9" cy="8" r="3.5"/><path d="M2.5 20a6.5 6.5 0 0 1 13 0"/></svg>',
  leaf: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M12 22V12M12 12C12 7 8 4 3 4c0 5 3.5 8 9 8z"/></svg>',
  chat: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M21 12a8 8 0 0 1-11.6 7.1L4 20l1-4.6A8 8 0 1 1 21 12z"/></svg>',
};

export async function render(el) {
  html(el, `<div class="page">
    <section class="hero">
      <div class="hero-text">
        <span class="eyebrow">● Bengaluru · 369 wards · open satellite data</span>
        <h1>See where Bengaluru <span class="grad">heats up</span> — street by street, day and night</h1>
        <p>ThermOS AI turns free satellite images into 10-metre maps of Land Surface Temperature (LST), explains what makes
          each place hot, finds the people most at risk, and plans the trees, cool roofs and lake restorations that cool them best.</p>
        <div style="display:flex;gap:10px;flex-wrap:wrap">
          <a class="btn primary" href="#/map">Open the heat map →</a>
          <a class="btn" href="#/plan">Try the cooling planner</a>
        </div>
      </div>
      <div class="hero-map">
        <div class="map" id="heroMap" style="position:absolute;inset:0"></div>
        <div class="float" style="top:14px;left:14px;padding:6px">
          <div class="seg" id="dn"><button class="on" data-k="lst_day_10m">☀ Day</button><button data-k="lst_night_10m">☾ Night</button></div>
        </div>
        <div class="float" id="heroLegend" style="bottom:36px;left:14px;padding:12px 14px;width:270px"></div>
      </div>
    </section>

    <section class="grid g4">
      <div class="stat"><div class="dot bg-teal"></div><div class="v c-teal">−1.3 °C</div><div class="l">By day the city is <b>cooler</b> than the dry countryside around it</div></div>
      <div class="stat"><div class="dot bg-ember"></div><div class="v c-ember">+2.3 °C</div><div class="l">At night the city stays <b>warmer</b> — the heat that affects sleep and health</div></div>
      <div class="stat"><div class="dot bg-red"></div><div class="v c-red">+0.46 °C</div><div class="l">per decade: the night heat island is growing (2003–2025)</div></div>
      <div class="stat"><div class="dot bg-amber"></div><div class="v c-amber">7.8×</div><div class="l">more cooling for vulnerable people from an optimised ₹50 crore plan than a random one</div></div>
    </section>

    <div class="section-title"><h2>What you can do here</h2></div>
    <section class="grid g3">
      <a class="feature" href="#/map"><div class="ic bg-ember">${ICON.map}</div><div><b>Explore the heat map</b><span>Zoom into any street; compare day and night side by side.</span></div></a>
      <a class="feature" href="#/ward"><div class="ic bg-violet">${ICON.pin}</div><div><b>Look up your ward</b><span>Temperature, vulnerability and the cooling plan for one ward.</span></div></a>
      <a class="feature" href="#/drivers"><div class="ic bg-amber">${ICON.bars}</div><div><b>Understand the causes</b><span>Why some places are hotter, and the tipping points.</span></div></a>
      <a class="feature" href="#/vulnerability"><div class="ic bg-red">${ICON.people}</div><div><b>See who is at risk</b><span>Heat Vulnerability Index (HVI) — adjust what matters most.</span></div></a>
      <a class="feature" href="#/plan"><div class="ic bg-teal">${ICON.leaf}</div><div><b>Plan cooling</b><span>Set a budget; get the best mix of trees, cool roofs and lakes.</span></div></a>
      <a class="feature" href="#/ask"><div class="ic" style="background:#4ea1ff">${ICON.chat}</div><div><b>Ask a question</b><span>"Which wards are hottest at night?" — get the answer instantly.</span></div></a>
    </section>

    <div class="section-title"><h2>Key findings</h2></div>
    <section class="card">
      <ul class="findings">
        <li><span class="n">1</span><div><b>Day and night are different stories.</b> <span class="muted">Trees and lakes keep the core cool by day; dense western and central wards stay warmest at night.</span></div></li>
        <li><span class="n">2</span><div><b>Sharp 10 m maps, checked carefully.</b> <span class="muted">Our maps are accurate to 0.86 °C — half the error of simple interpolation.</span></div></li>
        <li><span class="n">3</span><div><b>Greenness has a tipping point.</b> <span class="muted">Cooling starts once NDVI (greenness) passes about 0.20; paving beyond two-thirds of the ground heats faster.</span></div></li>
        <li><span class="n">4</span><div><b>Lakes are powerful coolers.</b> <span class="muted">A lake cools its surroundings by 4.6 °C up to ~400 m away by day; parks by 0.6 °C.</span></div></li>
        <li><span class="n">5</span><div><b>Smart spending matters as much as money.</b> <span class="muted">Putting 40 % of the budget in the most vulnerable wards costs almost nothing in total cooling.</span></div></li>
      </ul>
    </section>
  </div>`);

  const map = await makeMap($("#heroMap"), { padding: 10, switcher: true });
  const show = async (k) => { setRaster(map, k, 0.9); $("#heroLegend").innerHTML = gl(await legendHTML(k)); };
  await show("lst_day_10m");
  $$("#dn button").forEach((b) => b.onclick = () => { $$("#dn button").forEach((x) => x.classList.toggle("on", x === b)); show(b.dataset.k); });
  return () => map.remove();
}
