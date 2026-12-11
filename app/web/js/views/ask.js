import { html, $, $$, gl, getJSON } from "../core.js";

const EX = ["Which 10 wards are hottest at night?", "Most vulnerable wards in the West", "Wards with the least tree cover",
  "Most crowded wards", "Where does the cooling plan spend most?", "Average heat by corporation"];
const NICE = (c) => c.replace(/_/g, " ").replace(/\bpct\b/, "%").replace(/\bc\b/, "°C").replace(/\bk\b/, "°C");

export async function render(el) {
  const st = await getJSON("/api/status").catch(() => ({ ask_mode: "keyword" }));
  html(el, `<div class="page" style="max-width:1000px">
    <div class="card">
      <h2>Ask about Bengaluru's 369 wards</h2>
      <p class="lead">Questions about heat, people, trees or the cooling plan. Answers come straight from the ward data — nothing is made up.</p>
      <div class="ask-box"><input type="text" id="q" placeholder="e.g. Which wards are hottest at night?" autocomplete="off"><button class="btn primary" id="go">Ask</button></div>
      <div class="chips" style="margin-top:12px">${EX.map((e) => `<button class="chip">${e}</button>`).join("")}</div>
      <p class="small faint" style="margin:12px 0 0">Mode: ${st.ask_mode === "claude" ? "AI (Claude) understands free-form questions" :
        "built-in question matching (understands heat, vulnerability, trees, population, plan and corporations; add \"top 5\" or a corporation name)"}.</p>
    </div>
    <div class="answer" id="ans"></div></div>`);
  const ask = async (q) => {
    if (!q.trim()) return;
    $("#q").value = q;
    const box = document.createElement("div");
    box.innerHTML = `<div class="bubble" style="background:var(--panel3)"><b>You:</b> ${q.replace(/</g, "&lt;")}</div><div class="bubble"><div class="spinner"></div></div>`;
    $("#ans").prepend(box);
    try {
      const r = await (await fetch("/api/ask", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ q }) })).json();
      const tbl = r.columns.length ? `<div class="tablewrap" style="margin-top:12px"><table class="t"><thead><tr>${r.columns.map((c) => `<th>${NICE(c)}</th>`).join("")}</tr></thead>
        <tbody>${r.rows.map((row) => `<tr>${row.map((v, i) => `<td>${r.columns[i] === "ward_name" ? `<a href="#/ward?w=${encodeURIComponent(v)}">${v}</a>` : v ?? "—"}</td>`).join("")}</tr>`).join("")}</tbody></table></div>` : "";
      box.lastElementChild.innerHTML = gl(`<b>ThermOS:</b> ${r.explanation}${tbl}${r.sql ? `<details style="margin-top:10px"><summary>How this was computed</summary><pre>${r.sql}</pre></details>` : ""}`);
    } catch (e) { box.lastElementChild.innerHTML = "Sorry — something went wrong."; }
  };
  $("#go").onclick = () => ask($("#q").value);
  $("#q").onkeydown = (e) => { if (e.key === "Enter") ask($("#q").value); };
  $$(".chip", el).forEach((c) => c.onclick = () => ask(c.textContent));
  $("#q").focus();
}
