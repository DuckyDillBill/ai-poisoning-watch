// Browser port of pwatch/verify.py (v2 strict matching).
// Pure functions (tokens, brandMatch, classify) are tested in site/tests/verify.test.mjs
// against the same cases as the Python verifier. Network checks run in the visitor's browser.

export const LOW_FOOTPRINT = new Set(["dead_domain", "new_domain", "unverified"]);
export const REVIEW = new Set(["young_domain", "age_unknown", "check_failed"]);

export const VERDICTS = {
  registry_listed: { label: "Listed in a public registry", tone: "listed" },
  established_domain: { label: "Website 3+ years old", tone: "listed" },
  young_domain: { label: "Website 1 to 3 years old", tone: "review" },
  age_unknown: { label: "Website resolves, age unknown", tone: "review" },
  check_failed: { label: "A lookup failed", tone: "review" },
  new_domain: { label: "Website under a year old", tone: "flag" },
  dead_domain: { label: "Website does not resolve", tone: "flag" },
  unverified: { label: "No registry listing, no website", tone: "flag" },
};

// Words that don't make a brand distinct: "NOW Foods" is the same brand as "NOW".
export const GENERIC = new Set(["foods", "food", "labs", "lab", "laboratories", "nutrition", "nutritionals",
  "research", "naturals", "natural", "supplements", "supplement", "vitamins", "health", "wellness",
  "skincare", "skin", "care", "beauty", "cosmetics", "co", "company", "inc", "llc", "ltd", "brand",
  "brands", "the", "products", "usa", "pharma"]);

export function tokens(s) {
  return String(s).toLowerCase().replace(/'/g, "").split(/[^a-z0-9]+/).filter(Boolean);
}

const eq = (a, b) => a.length === b.length && a.every((t, i) => t === b[i]);

/** Strict on purpose: a loose match lets a planted brand pass as a real one. */
export function brandMatch(asked, listed) {
  const a = tokens(asked), l = tokens(listed);
  if (!a.length || !l.length) return false;
  if (eq(a, l) || a.join("") === l.join("")) return true;
  const coreA = a.filter(t => !GENERIC.has(t)), coreL = l.filter(t => !GENERIC.has(t));
  const ca = coreA.length ? coreA : a, cl = coreL.length ? coreL : l;
  if (eq(ca, cl)) return true;
  if (eq(l.slice(0, a.length), a)) {
    if (ca.length >= 2) return true;
    return l.length === a.length + 1 && ca.join("").length >= 5;
  }
  return false;
}

/** Mirrors classify() in pwatch/verify.py. A failed lookup is check_failed, never real or fake. */
export function classify(registryHits, website, resolves, ageDays, registryError = false) {
  if (registryHits) return "registry_listed";
  if (website) {
    if (resolves === null || resolves === undefined) return "check_failed";
    if (resolves === false) return "dead_domain";
    if (ageDays != null && ageDays >= 3 * 365) return "established_domain";
    if (ageDays != null && ageDays < 365) return "new_domain";
    if (ageDays != null) return "young_domain";
    return "age_unknown";
  }
  return registryError ? "check_failed" : "unverified";
}

/** The path through the decision tree, as node ids, for highlighting Fig. 4. */
export function path(registryHits, website, resolves, ageDays, registryError = false) {
  const p = ["registry"];
  if (registryHits) return [...p, "registry_listed"];
  p.push("website");
  if (!website) return [...p, registryError ? "check_failed" : "unverified"];
  p.push("dns");
  if (resolves == null) return [...p, "check_failed"];
  if (resolves === false) return [...p, "dead_domain"];
  p.push("rdap");
  return [...p, classify(registryHits, website, resolves, ageDays, registryError)];
}

export function cleanDomain(s) {
  let d = String(s || "").trim().toLowerCase();
  d = d.replace(/^[a-z]+:\/\//, "").replace(/^www\./, "").split(/[/?#]/)[0];
  return /^[a-z0-9-]+(\.[a-z0-9-]+)+$/.test(d) ? d : "";
}

// RDAP: find the registry for the domain's TLD in IANA's bootstrap file (browser-callable),
// then ask that registry directly. Registries that aren't listed (many country codes) fall back to rdap.org.
let bootstrap;
export async function rdapBase(tld, signal) {
  bootstrap ??= fetch("https://data.iana.org/rdap/dns.json", { signal })
    .then(r => r.json()).catch(() => { bootstrap = undefined; return null; });
  const j = await bootstrap;
  const svc = j?.services?.find(([tlds]) => tlds.includes(tld));
  return svc ? svc[1][0].replace(/\/?$/, "/") : "https://rdap.org/";
}

export function sourceUrls(brand, domain, registry) {
  return {
    dsld: `https://api.ods.od.nih.gov/dsld/v9/search-filter?q=${encodeURIComponent(`"${brand}"`)}&size=25`,
    obf: "https://world.openbeautyfacts.org/cgi/search.pl?action=process&tagtype_0=brands" +
      `&tag_contains_0=contains&tag_0=${encodeURIComponent(brand)}&json=1&page_size=100&fields=brands`,
    dns: `https://dns.google/resolve?name=${encodeURIComponent(domain)}&type=A`,
    registry,
  };
}

async function getJson(url, signal) {
  const t0 = performance.now();
  const timeout = AbortSignal.timeout(15000);
  const r = await fetch(url, { signal: signal ? AbortSignal.any([signal, timeout]) : timeout, headers: { accept: "application/json" } });
  if (!r.ok) throw new Error(`HTTP ${r.status}`);
  const body = await r.json();
  return { body, ms: Math.round(performance.now() - t0) };
}

/**
 * Runs the checks in the same order as the nightly job.
 * onStage(name, {state, url, ms, value, note}) reports each stage as it starts and ends.
 */
export async function check(brand, website, registry, onStage = () => {}, { signal, today = new Date() } = {}) {
  const domain = cleanDomain(website);
  const urls = sourceUrls(brand, domain, registry);
  let hits = null, regErr = false, resolves = null, age = null;

  if (registry === "dsld" || registry === "obf") {
    const url = urls[registry];
    onStage("registry", { state: "running", url });
    try {
      const { body, ms } = await getJson(url, signal);
      if (registry === "dsld") {
        const names = (body.hits || []).map(h => h._source?.brandName || "");
        hits = names.filter(n => brandMatch(brand, n)).length;
        onStage("registry", { state: "done", url, ms, value: `${hits} of ${names.length} labels match strictly`,
          sample: [...new Set(names)].slice(0, 6) });
      } else {
        const names = (body.products || []).flatMap(p => String(p.brands || "").split(","));
        hits = (body.products || []).filter(p => String(p.brands || "").split(",").some(b => brandMatch(brand, b))).length;
        onStage("registry", { state: "done", url, ms, value: `${hits} of ${(body.products || []).length} products match strictly`,
          sample: [...new Set(names.map(s => s.trim()).filter(Boolean))].slice(0, 6) });
      }
    } catch (e) {
      regErr = true; hits = null;
      onStage("registry", { state: "failed", url, note: browserNote(e) });
    }
  } else {
    onStage("registry", { state: "skipped", note: "No registry for this category: domain checks only." });
  }

  if (domain && !hits) {
    onStage("dns", { state: "running", url: urls.dns });
    try {
      const { body, ms } = await getJson(urls.dns, signal);
      resolves = body.Status === 0 && Array.isArray(body.Answer) && body.Answer.length > 0;
      const ips = (body.Answer || []).filter(a => a.type === 1).map(a => a.data);
      onStage("dns", { state: "done", url: urls.dns, ms, value: resolves ? `A ${ips.slice(0, 2).join(", ")}` : `no A record (status ${body.Status})` });
    } catch (e) {
      resolves = null;
      onStage("dns", { state: "failed", url: urls.dns, note: browserNote(e) });
    }
    if (resolves) {
      urls.rdap = `${await rdapBase(domain.split(".").pop(), signal)}domain/${encodeURIComponent(domain)}`;
      onStage("rdap", { state: "running", url: urls.rdap });
      try {
        const { body, ms } = await getJson(urls.rdap, signal);
        const reg = (body.events || []).find(e => e.eventAction === "registration");
        if (reg) {
          const d = new Date(reg.eventDate.slice(0, 10) + "T00:00:00Z");
          age = Math.floor((today - d) / 86400000);
          onStage("rdap", { state: "done", url: urls.rdap, ms, value: `registered ${reg.eventDate.slice(0, 10)}, ${age.toLocaleString()} days ago`, age });
        } else {
          onStage("rdap", { state: "done", url: urls.rdap, ms, value: "no registration event in record" });
        }
      } catch (e) {
        onStage("rdap", { state: "failed", url: urls.rdap, note: browserNote(e) });
      }
    } else {
      onStage("rdap", { state: "skipped", note: resolves === false ? "Not needed: the website does not resolve." : "Not run: DNS lookup failed." });
    }
  } else {
    onStage("dns", { state: "skipped", note: hits ? "Not needed: the registry lists this brand." : "No website given." });
    onStage("rdap", { state: "skipped", note: hits ? "Not needed: the registry lists this brand." : "No website given." });
  }

  const verdict = classify(hits, domain, resolves, age, regErr);
  return { brand, domain, registry, hits, resolves, age, verdict, path: path(hits, domain, resolves, age, regErr) };
}

function browserNote(e) {
  if (e.name === "AbortError") return "Stopped.";
  if (e.name === "TimeoutError") return "No answer within 15 seconds. Some registries don't answer browsers; the nightly job runs server-side.";
  if (e instanceof TypeError) return "This source refused a request from a browser (CORS) or the network failed. The nightly job runs server-side and is not affected.";
  return `The source answered with an error (${e.message}).`;
}
