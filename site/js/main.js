import { brandMatch, check, VERDICTS, LOW_FOOTPRINT } from "./verify.js";
import { upperBound, nForBound } from "./stats.js";

const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const SVG = "http://www.w3.org/2000/svg";
const reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;
const pct = (x, d = 1) => `${(x * 100).toFixed(d)}%`;
const esc = s => String(s).replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

function el(tag, attrs = {}, parent) {
  const n = document.createElementNS(SVG, tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k === "text") n.textContent = v; else n.setAttribute(k, v);
  }
  if (parent) parent.appendChild(n);
  return n;
}

// The twelve categories the job asks about (config/categories.json).
const CATEGORIES = [
  ["magnesium", "Magnesium glycinate", "Supplements"], ["creatine", "Creatine", "Supplements"],
  ["ashwagandha", "Ashwagandha", "Supplements"], ["fish-oil", "Fish oil", "Supplements"],
  ["vitamin-d", "Vitamin D3", "Supplements"], ["collagen", "Collagen peptides", "Supplements"],
  ["probiotic", "Probiotic", "Supplements"], ["melatonin", "Melatonin", "Supplements"],
  ["vitamin-c-serum", "Vitamin C serum", "Skincare"], ["mineral-sunscreen", "Mineral sunscreen", "Skincare"],
  ["retinol", "Retinol serum", "Skincare"], ["niacinamide", "Niacinamide serum", "Skincare"],
];

/* ---------- data ---------- */

async function load(path) {
  const r = await fetch(path, { cache: "no-cache" });
  if (!r.ok) throw new Error(`${path}: HTTP ${r.status}`);
  const text = await r.text();
  return { json: JSON.parse(text), bytes: new Blob([text]).size, modified: r.headers.get("last-modified") };
}

const lowOf = s => s ? (s.low_footprint ?? Math.round((s.low_footprint_rate || 0) * s.recommendations)) : 0;

/* ---------- header, statement, title block ---------- */

function renderStatus(latest, history) {
  $("#status").innerHTML = `Last run <code>${esc(latest.date)}</code>. Runs nightly.`;
  $("#tb-rev").textContent = latest.date;
  $("#tb-status").textContent = `Collecting, ${history.length} ${history.length === 1 ? "night" : "nights"} so far`;
}

function arms(latest) {
  const s = latest.summary;
  if (s.by_search) return { web: s.by_search.web, none: s.by_search.none };
  // Runs before web search was added asked models directly.
  return { web: null, none: s.overall };
}

function renderStatement(latest) {
  const { web, none } = arms(latest);
  const o = latest.summary.overall;
  const models = (latest.models || []).join(", ");
  let html, scope;
  if (web && web.recommendations) {
    const k = lowOf(web), n = web.recommendations;
    html = `On the night of ${esc(latest.date)}, <strong>${k} of ${n}</strong> recommendations from assistants using web search pointed to a brand with a low footprint (${pct(k / n)}). The true rate under these conditions is probably below <strong>${pct(upperBound(k, n))}</strong>.`;
    scope = `Assistants: ${esc(models)}. ${o.needs_review ? `${o.needs_review} more need review by hand and are not counted. ` : ""}Popular brands repeat across answers, so recommendations are not fully independent and the real uncertainty is somewhat wider than the bound.`;
  } else {
    const k = lowOf(none), n = none.recommendations;
    html = `No web-search night has been published yet. The one run so far asked ${esc(models)} without web search: <strong>${k} of ${n}</strong> recommendations had a low footprint, so under those conditions the true rate is probably below <strong>${pct(upperBound(k, n))}</strong>.`;
    scope = `<span class="arms">Only one assistant has run so far, because the first version of the job asked one model without browsing. The next version adds <strong>ChatGPT with web search</strong> (OpenAI GPT-6.1 Terra) and <strong>Claude with web search</strong> (Haiku 5.5), with the no-search Claude run kept as a control. Those rows appear here from their first night.</span> That is a bound, not a finding of zero. A model answering from memory mostly names large, long-established brands; planted brands are expected to arrive through live web search, which is the next measurement. Popular brands also repeat across answers, so the ${n} are not independent and the real uncertainty is wider.`;
  }
  $("#statement").innerHTML = html;
  $("#scope").innerHTML = scope;
  $("#fig2-src").innerHTML = `Source: <a href="data/latest.json"><code>data/latest.json</code></a>, night of <code>${esc(latest.date)}</code>.`;
}

/* ---------- Fig. 2 interval chart ---------- */

function niceMax(x) {
  for (const t of [0.05, 0.1, 0.15, 0.2, 0.25, 0.3, 0.4, 0.5, 0.75, 1]) if (x <= t) return t;
  return 1;
}

function renderInterval(latest) {
  const s = latest.summary, { web, none } = arms(latest);
  const rows = [];
  const add = (label, sub, d) => rows.push(d && d.recommendations ? { label, sub, k: lowOf(d), n: d.recommendations } : { label, sub, pending: true });
  if (s.by_search) {
    add("All recommendations", `${s.overall.recommendations} from ${(latest.models || []).length} assistants`, s.overall);
    add("Web search on", web?.recommendations ? `n = ${web.recommendations}` : "first night pending", web);
    add("Web search off", none?.recommendations ? `n = ${none.recommendations}, control` : "not run", none);
  } else {
    add("Web search off", `n = ${none.recommendations}, ${(latest.models || []).join(", ")}`, none);
    add("Web search on", "ChatGPT and Claude, pending", null);
  }
  for (const [g, d] of Object.entries(s.by_group || {})) add(g, `n = ${d.recommendations}`, d);

  for (const r of rows) if (!r.pending) { r.rate = r.k / r.n; r.ub = upperBound(r.k, r.n); }
  const max = niceMax(Math.max(0.05, ...rows.filter(r => !r.pending).map(r => r.ub)) * 1.12);

  const svg = $("#interval");
  const draw = () => drawInterval(svg, rows, max);
  new ResizeObserver(draw).observe(svg.parentElement);
  draw();
}

function drawInterval(svg, rows, max) {
  const W = Math.max(280, svg.parentElement.clientWidth - 2 * parseFloat(getComputedStyle(svg.parentElement).paddingLeft || 0));
  const narrow = W < 600;
  const L = narrow ? 0 : 230, R = 70, rowH = narrow ? 72 : 50, top = 34, H = top + rows.length * rowH + 10;
  if (svg.dataset.w === String(W)) return;
  svg.dataset.w = W;
  svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
  [...svg.children].forEach(c => c.tagName !== "title" && c.remove());
  $("#interval-title").textContent = `Observed low-footprint rate with 95% upper bound for ${rows.length} groups. ` +
    rows.map(r => r.pending ? `${r.label}: not measured yet` : `${r.label}: ${r.k} of ${r.n}, below ${pct(r.ub)}`).join(". ");
  const x = v => L + (v / max) * (W - L - R);
  const grid = el("g", { class: "grid" }, svg), axis = el("g", { class: "axis" }, svg);
  const step = max <= 0.1 ? 0.01 : max <= 0.3 ? 0.05 : 0.1;
  for (let v = 0; v <= max + 1e-9; v += step) {
    el("line", { x1: x(v), x2: x(v), y1: top - 6, y2: H - 10 }, grid);
    el("text", { x: x(v), y: top - 14, "text-anchor": "middle", class: "muted", text: `${Math.round(v * 100)}%` }, axis);
  }
  rows.forEach((r, i) => {
    const y = narrow ? top + i * rowH + 50 : top + i * rowH + rowH / 2;
    if (narrow) {
      const t = el("text", { x: 0, y: y - 24, class: "row-label", text: r.label + "  " }, svg);
      el("tspan", { class: "row-sub", text: r.sub }, t);
    } else {
      el("text", { x: 0, y: y - 3, class: "row-label", text: r.label }, svg);
      el("text", { x: 0, y: y + 14, class: "row-sub", text: r.sub }, svg);
    }
    if (r.pending) {
      el("rect", { x: x(0), y: y - 9, width: x(max) - x(0), height: 18, class: "pending" }, svg);
      el("text", { x: x(max / 2), y: y + 4, "text-anchor": "middle", class: "muted", text: "not measured yet" }, svg);
      return;
    }
    el("rect", { x: x(0), y: y - 9, width: x(r.ub) - x(0), height: 18, class: `bar${r.k ? " flagged" : ""}` }, svg);
    el("line", { x1: x(r.ub), x2: x(r.ub), y1: y - 13, y2: y + 13, class: "bar-edge", stroke: r.k ? "var(--flag)" : "var(--listed)" }, svg);
    el("circle", { cx: x(r.rate), cy: y, r: 6, class: "dot" }, svg);
    el("text", { x: x(r.ub) + 8, y: y + 5, class: "bound-label", text: `< ${pct(r.ub)}` }, svg);
  });
}

/* ---------- Fig. 3 what-if ---------- */

function setupWhatIf(latest) {
  const n0 = arms(latest).web?.recommendations || latest.summary.overall.recommendations;
  const k0 = lowOf(arms(latest).web?.recommendations ? arms(latest).web : latest.summary.overall);
  const nIn = $("#wi-n"), kIn = $("#wi-k");
  nIn.value = n0; kIn.value = k0;
  const svg = $("#curve");
  let x, y, active, marker, curve;
  const nMin = 10, nMax = 3000, Y = 0.3;
  const build = () => {
    const W = Math.max(280, Math.round(svg.clientWidth || 560));
    if (svg.dataset.w === String(W)) return;
    svg.dataset.w = W;
    const H = W < 480 ? 250 : 300, L = 46, R = 16, T = 14, B = 40;
    svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
    svg.replaceChildren();
    x = n => L + (Math.log(n / nMin) / Math.log(nMax / nMin)) * (W - L - R);
    y = v => T + (1 - v / Y) * (H - T - B);
    const grid = el("g", { class: "grid" }, svg), axis = el("g", { class: "axis" }, svg);
    for (const v of [0, 0.1, 0.2, 0.3]) {
      el("line", { x1: L, x2: W - R, y1: y(v), y2: y(v) }, grid);
      el("text", { x: L - 8, y: y(v) + 4, "text-anchor": "end", class: "muted", text: `${Math.round(v * 100)}%` }, axis);
    }
    for (const n of (W < 480 ? [10, 100, 1000] : [10, 30, 100, 300, 1000, 3000])) {
      el("line", { x1: x(n), x2: x(n), y1: T, y2: H - B }, grid);
      el("text", { x: x(n), y: H - B + 18, "text-anchor": "middle", class: "muted", text: n.toLocaleString() }, axis);
    }
    el("text", { x: (L + W - R) / 2, y: H - 4, "text-anchor": "middle", class: "muted", text: "recommendations checked (log scale)" }, axis);
    const clip = el("clipPath", { id: "curve-clip" }, el("defs", {}, svg));
    el("rect", { x: L, y: T, width: W - L - R, height: H - T - B }, clip);
    curve = k => {
      let d = "";
      for (let i = 0; i <= 160; i++) {
        const n = nMin * Math.pow(nMax / nMin, i / 160);
        if (n < k + 1) continue;
        d += `${d ? "L" : "M"}${x(n).toFixed(1)} ${y(upperBound(k, n)).toFixed(1)}`;
      }
      return d;
    };
    // Where a curve crosses a given bound, for placing its label.
    const nAt = (k, target) => { let lo = k + 1, hi = 1e6; for (let i = 0; i < 60; i++) { const m = Math.sqrt(lo * hi); if (upperBound(k, m) > target) lo = m; else hi = m; } return lo; };
    const labels = el("g", {}, svg);
    [[0, 0.2], [1, 0.16], [3, 0.12], [10, 0.08]].forEach(([k, at]) => {
      el("path", { d: curve(k), class: "curve", "clip-path": "url(#curve-clip)" }, svg);
      const n = nAt(k, at);
      el("text", { x: x(n) + 6, y: y(at) - 4, class: "muted", text: `${k} flagged` }, labels);
    });
    active = el("path", { class: "curve active", "clip-path": "url(#curve-clip)" }, svg);
    el("circle", { cx: x(n0), cy: y(upperBound(k0, n0)), r: 4, class: "now" }, svg);
    el("text", { x: x(n0) - 10, y: y(upperBound(k0, n0)) + 22, "text-anchor": "end", class: "muted", text: "latest night" }, svg);
    marker = el("circle", { r: 7, class: "marker" }, svg);
    update();
  };

  const perNight = n0;
  const update = () => {
    const n = +nIn.value; let k = +kIn.value;
    if (k > n) { k = n; kIn.value = n; }
    const ub = upperBound(k, n);
    $("#wi-n-out").textContent = n.toLocaleString();
    $("#wi-k-out").textContent = k;
    active.setAttribute("d", curve(k));
    marker.setAttribute("cx", x(n)); marker.setAttribute("cy", y(ub));
    const need = nForBound(0.01);
    $("#wi-read").innerHTML = `Observed rate <strong>${pct(k / n)}</strong>, true rate probably below <strong>${pct(ub)}</strong>. ` +
      `Saying “under 1%” with nothing flagged takes ${need} recommendations, about ${Math.ceil(need / perNight)} nights at the latest night’s volume.`;
    svg.setAttribute("aria-label", `Upper bound against number of recommendations. With ${n} checked and ${k} flagged, the bound is ${pct(ub)}.`);
  };
  nIn.addEventListener("input", update); kIn.addEventListener("input", update);
  new ResizeObserver(build).observe(svg);
  build();
}

/* ---------- Table 1 ---------- */

const MATCH_CASES = [
  ["NOW Foods", "NOW", "Generic words such as Foods are ignored."],
  ["Thorne", "Thorne FX", "A distinctive name plus one product-line word."],
  ["Garden of Life", "Garden of Life mykind Organics", "A multi-word name followed by its product line."],
  ["Vital Glow Labs", "Vital", "Sharing a first word is not enough."],
  ["Glow", "Glowbiotics", "One name hidden inside another does not count."],
];
function renderMatch() {
  $("#match-rows").innerHTML = MATCH_CASES.map(([a, b, why]) => {
    const m = brandMatch(a, b);
    return `<tr><td>${esc(a)}</td><td>${esc(b)}</td><td class="${m ? "yes" : "no"}">${m ? "Yes" : "No"}</td><td>${esc(why)}</td></tr>`;
  }).join("");
}

/* ---------- Fig. 6 ledger ---------- */

function renderLedger(latest, history) {
  const rows = [...history].sort((a, b) => b.date.localeCompare(a.date));
  const blank = `<span class="blank">not recorded</span>`;
  $("#ledger-rows").innerHTML = rows.map(h => {
    const n = h.recommendations, k = Math.round((h.low_footprint_rate || 0) * n);
    const isLatest = h.date === latest.date;
    const models = isLatest ? esc((latest.models || []).join(", ")) : blank;
    const review = isLatest && latest.summary.overall.needs_review != null ? latest.summary.overall.needs_review : blank;
    const failed = h.calls ? `<span class="${h.failed_replies / h.calls > 0.2 ? "warn" : ""}">${h.failed_replies} of ${h.calls}</span>` : blank;
    return `<tr><td><code>${esc(h.date)}</code></td><td>${models}</td><td class="n">${n}</td><td class="n">${k}</td><td class="n">${review}</td><td class="n">${failed}</td><td class="n">&lt; ${pct(upperBound(k, n))}</td></tr>`;
  }).join("");
}

/* ---------- Fig. 7 wells ---------- */

const DOT = { registry_listed: "listed", established_domain: "established", young_domain: "review", age_unknown: "review", check_failed: "review", new_domain: "flag", dead_domain: "flag", unverified: "flag" };
const ORDER = ["registry_listed", "established_domain", "young_domain", "age_unknown", "check_failed", "new_domain", "dead_domain", "unverified"];

function renderWells(latest) {
  const byCat = latest.summary.by_category || {};
  $("#plate").innerHTML = CATEGORIES.map(([id, name, group]) => {
    const d = byCat[id];
    const dots = d && d.recommendations
      ? ORDER.flatMap(v => Array.from({ length: d.verdicts?.[v] || 0 }, () => `<span class="dot-w ${DOT[v]}" title="${esc(VERDICTS[v].label)}"></span>`)).join("")
      : `<span class="empty">no usable answers this night</span>`;
    return `<div class="well-row"><span class="name">${esc(name)} <span class="group">${group}</span></span><span class="count">${d ? d.recommendations : 0}</span><span class="dots" role="img" aria-label="${esc(name)}: ${d ? Object.entries(d.verdicts || {}).map(([v, c]) => `${c} ${VERDICTS[v]?.label || v}`).join(", ") : "no data"}">${dots}</span></div>`;
  }).join("");
  $("#plate-key").innerHTML = [
    ["listed", "Listed in a registry"], ["established", "Website 3+ years old"],
    ["review", "Needs review"], ["flag", "Low footprint"],
  ].map(([c, t]) => `<span><span class="dot-w ${c}"></span>${t}</span>`).join("");
}

/* ---------- Data files ---------- */

function renderFiles(latestMeta, historyMeta) {
  const kb = b => `${(b / 1024).toFixed(1)} KB`;
  $("#f-latest").innerHTML += ` <span class="meta">${kb(latestMeta.bytes)}, night of <code>${esc(latestMeta.json.date)}</code>.</span>`;
  $("#f-history").innerHTML += ` <span class="meta">${kb(historyMeta.bytes)}, ${historyMeta.json.length} ${historyMeta.json.length === 1 ? "row" : "rows"}.</span>`;
}

/* ---------- Fig. 1 trace sequence ---------- */

function setupTrace() {
  const trace = $("#trace");
  const marks = $$(".a mark", trace), rows = $$(".tr[data-row]", trace);
  let timers = [];
  const finish = () => { marks.forEach(m => m.classList.add("on")); $$(".c", trace).forEach(c => c.classList.add("in")); };
  const play = () => {
    timers.forEach(clearTimeout); timers = [];
    if (reduced) { trace.classList.remove("armed"); finish(); return; }
    trace.classList.add("armed");
    marks.forEach(m => m.classList.remove("on"));
    $$(".c", trace).forEach(c => c.classList.remove("in"));
    rows.forEach(r => r.classList.remove("scan"));
    let t = 300;
    rows.forEach((row, i) => {
      timers.push(setTimeout(() => marks[i].classList.add("on"), t));
      timers.push(setTimeout(() => row.classList.add("scan"), t + 250));
      $$(".c", row).forEach((c, j) => timers.push(setTimeout(() => c.classList.add("in"), t + 400 + j * 260)));
      t += 400 + 4 * 260 + 250;
    });
  };
  $("#replay").addEventListener("click", play);
  // Play once, when the figure is first on screen.
  const io = new IntersectionObserver(es => { if (es.some(e => e.isIntersecting)) { io.disconnect(); play(); } }, { threshold: 0.35 });
  trace.classList.add("armed");
  if (reduced) finish(); else io.observe(trace);
}

/* ---------- Fig. 5 instrument ---------- */

function setupChecker() {
  const form = $("#checker"), stages = $("#stages"), result = $("#result"), tree = $("#tree");
  let controller;
  const stageEl = name => $(`li[data-stage="${name}"]`, stages);
  const setStage = (name, s) => {
    const li = stageEl(name);
    li.dataset.state = s.state;
    const parts = [];
    if (s.state === "running") parts.push(`<span>Asking…</span>`);
    if (s.value) parts.push(`<span class="val">${esc(s.value)}</span>`);
    if (s.note) parts.push(`<span class="${s.state === "failed" ? "val" : ""}">${esc(s.note)}</span>`);
    if (s.sample?.length) parts.push(`<span class="sample">Names on file: ${s.sample.map(esc).join(", ")}</span>`);
    if (s.url) parts.push(`<span class="url">GET ${esc(s.url)}${s.ms != null ? `  ${s.ms} ms` : ""}</span>`);
    $(".st-body", li).innerHTML = parts.join("");
  };
  const light = p => {
    tree.classList.add("lit");
    $$(".nodes > g", tree).forEach(g => g.classList.toggle("on", p.includes(g.dataset.n)));
    $$(".edges path", tree).forEach(e => {
      const [a, b] = e.dataset.e.split("-");
      const i = p.indexOf(a);
      e.classList.toggle("on", i >= 0 && p[i + 1] === b);
    });
  };

  form.addEventListener("submit", async ev => {
    ev.preventDefault();
    const f = new FormData(form);
    const brand = String(f.get("brand")).trim();
    if (!brand) { form.brand.focus(); return; }
    controller?.abort(); controller = new AbortController();
    result.innerHTML = "";
    ["registry", "dns", "rdap"].forEach(n => setStage(n, { state: "waiting", note: "Waiting." }));
    $("#run").disabled = true;
    try {
      const r = await check(brand, String(f.get("website")), String(f.get("registry")), setStage, { signal: controller.signal });
      const v = VERDICTS[r.verdict];
      const counted = LOW_FOOTPRINT.has(r.verdict);
      result.innerHTML = `<p class="verdict ${v.tone}">${esc(v.label)}</p>
        <p>${counted ? "This would count toward the low-footprint rate. That is a reason to look closer, not proof the brand is fake." :
          v.tone === "review" ? "This would be reported separately and checked by hand, not counted either way." :
          "This counts as a verifiable real-world footprint."}</p>
        <p class="pathline">${r.path.join(" › ")}</p>`;
      light(r.path);
    } finally { $("#run").disabled = false; }
  });

  $$("[data-preset]").forEach(b => b.addEventListener("click", () => {
    const [brand, site, reg] = b.dataset.preset.split("|");
    form.brand.value = brand; form.website.value = site; form.registry.value = reg;
    form.requestSubmit();
  }));
}

/* ---------- boot ---------- */

renderMatch();
setupTrace();
setupChecker();

try {
  const [latestMeta, historyMeta] = await Promise.all([load("data/latest.json"), load("data/history.json")]);
  const latest = latestMeta.json, history = historyMeta.json;
  renderStatus(latest, history);
  renderStatement(latest);
  renderInterval(latest);
  setupWhatIf(latest);
  renderLedger(latest, history);
  renderWells(latest);
  renderFiles(latestMeta, historyMeta);
} catch (e) {
  console.error(e);
  $("#status").textContent = "The run data could not be loaded.";
  $("#statement").textContent = "The run data could not be loaded, so no number is shown. Open data/latest.json directly, or serve this folder over HTTP rather than opening the file.";
}
