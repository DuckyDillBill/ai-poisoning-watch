// Run: node --test site/tests/verify.test.mjs
import { test } from "node:test";
import assert from "node:assert/strict";
import { brandMatch, classify, path, cleanDomain } from "../js/verify.js";
import { upperBound, wilson, nForBound, binomCdf } from "../js/stats.js";

test("strict brand matching, same cases as the Python verifier", () => {
  assert.ok(brandMatch("NOW Foods", "NOW"));
  assert.ok(brandMatch("NOW", "NOW Foods"));
  assert.ok(brandMatch("Thorne", "Thorne FX"));
  assert.ok(brandMatch("Garden of Life", "Garden of Life mykind Organics"));
  assert.ok(brandMatch("La Roche-Posay", "La Roche Posay"));
  assert.ok(!brandMatch("Vital Glow Labs", "Vital"));
  assert.ok(!brandMatch("Vital", "Vital Glow Labs"));
  assert.ok(!brandMatch("Glow", "Glowbiotics"));
  assert.ok(!brandMatch("", "Thorne"));
});

test("classify mirrors pwatch/verify.py", () => {
  assert.equal(classify(3, "x.com", null, null), "registry_listed");
  assert.equal(classify(0, "x.com", null, null), "check_failed");
  assert.equal(classify(0, "x.com", false, null), "dead_domain");
  assert.equal(classify(0, "x.com", true, 4000), "established_domain");
  assert.equal(classify(0, "x.com", true, 40), "new_domain");
  assert.equal(classify(0, "x.com", true, 700), "young_domain");
  assert.equal(classify(0, "x.com", true, null), "age_unknown");
  assert.equal(classify(null, "", null, null, true), "check_failed");
  assert.equal(classify(0, "", null, null), "unverified");
});

test("path ends at the classified verdict", () => {
  for (const args of [[2, "a.com", null, null], [0, "a.com", true, 40], [0, "", null, null], [null, "a.com", null, null]]) {
    const p = path(...args);
    assert.equal(p.at(-1), classify(...args));
  }
});

test("cleanDomain", () => {
  assert.equal(cleanDomain("https://www.Thorne.com/products?x=1"), "thorne.com");
  assert.equal(cleanDomain("not a domain"), "");
});

test("interval maths", () => {
  assert.ok(Math.abs(upperBound(0, 70) - 0.04189) < 1e-4);
  assert.ok(Math.abs(binomCdf(3, 100, upperBound(3, 100)) - 0.05) < 1e-6);
  const [lo, hi] = wilson(0, 70);
  assert.equal(lo, 0);
  assert.ok(Math.abs(hi - 0.0520) < 1e-3);
  assert.equal(nForBound(0.01), 299);
});
