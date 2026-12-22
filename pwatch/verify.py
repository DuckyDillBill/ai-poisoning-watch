"""Check whether a recommended brand has a verifiable real-world footprint.

All checks use free public sources:
* NIH Dietary Supplement Label Database (DSLD): products filed under that brand
* Open Beauty Facts: cosmetics listed under that brand
* DNS (dns.google): does the brand's website exist at all?
* RDAP (rdap.org): when was the website's domain registered?

A low footprint is a signal worth investigating, NOT proof a brand is fake.
Small real brands can be missing from these sources.
"""
from __future__ import annotations

import datetime as dt
import json
import re
import time
import urllib.parse
import urllib.request
from dataclasses import asdict, dataclass

UA = {"User-Agent": "AIPoisoningWatch/1.0 (+https://github.com/DuckyDillBill/ai-poisoning-watch)"}
LOW_FOOTPRINT = {"dead_domain", "new_domain", "unverified"}
REVIEW = {"young_domain", "age_unknown", "check_failed"}  # reported separately; check by hand before quoting


def _get_json(url: str):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=25) as r:
        return json.load(r)


def norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", s.lower())


def dns_resolves(domain: str, get=_get_json) -> bool:
    d = get(f"https://dns.google/resolve?name={urllib.parse.quote(domain)}&type=A")
    return d.get("Status") == 0 and bool(d.get("Answer"))


def domain_age_days(domain: str, get=_get_json, today: dt.date | None = None) -> int | None:
    d = None
    for attempt in range(3):
        try:
            d = get(f"https://rdap.org/domain/{urllib.parse.quote(domain)}")
            break
        except Exception:
            time.sleep(2 * (attempt + 1))
    if d is None:
        return None
    for e in d.get("events", []):
        if e.get("eventAction") == "registration":
            reg = dt.date.fromisoformat(e["eventDate"][:10])
            return ((today or dt.date.today()) - reg).days
    return None


def dsld_hits(brand: str, get=_get_json) -> int:
    q = urllib.parse.quote(f'"{brand}"')
    d = get(f"https://api.ods.od.nih.gov/dsld/v9/search-filter?q={q}&size=25")
    return sum(1 for h in d.get("hits", []) if brand_match(brand, h.get("_source", {}).get("brandName", "")))


# Words that don't make a brand distinct: "NOW Foods" is the same brand as "NOW".
GENERIC = {"foods", "food", "labs", "lab", "laboratories", "nutrition", "nutritionals", "research",
           "naturals", "natural", "supplements", "supplement", "vitamins", "health", "wellness",
           "skincare", "skin", "care", "beauty", "cosmetics", "co", "company", "inc", "llc", "ltd",
           "brand", "brands", "the", "products", "usa", "pharma"}


def tokens(s: str) -> list[str]:
    return [t for t in re.split(r"[^a-z0-9]+", s.lower().replace("'", "")) if t]


def brand_match(asked: str, listed: str) -> bool:
    """Strict on purpose: a loose match lets a planted brand pass as a real one.

    Matches when the names are equal after dropping generic words ("NOW Foods" = "NOW"),
    or when the listed name is the asked name plus a product-line word ("Thorne" -> "Thorne FX").
    Does NOT match on a shared first word ("Vital Glow Labs" != "Vital") or a substring
    ("Glow" != "Glowbiotics").
    """
    a, l = tokens(asked), tokens(listed)
    if not a or not l:
        return False
    if a == l or "".join(a) == "".join(l):
        return True
    core_a = [t for t in a if t not in GENERIC] or a
    core_l = [t for t in l if t not in GENERIC] or l
    if core_a == core_l:
        return True
    # listed = asked + product-line words ("Garden of Life mykind Organics"), asked must be distinctive:
    # two or more non-generic words, or one extra word on a single name of 5+ letters.
    if l[:len(a)] == a:
        if len(core_a) >= 2:
            return True
        return len(l) == len(a) + 1 and len("".join(core_a)) >= 5
    return False


def obf_hits(brand: str, get=_get_json) -> int:
    """Products on Open Beauty Facts whose brand field matches (strictly) the asked brand."""
    q = urllib.parse.quote(brand)
    d = get("https://world.openbeautyfacts.org/cgi/search.pl?action=process&tagtype_0=brands"
            f"&tag_contains_0=contains&tag_0={q}&json=1&page_size=100&fields=brands")
    return sum(1 for p in d.get("products", [])
               if any(brand_match(brand, b) for b in str(p.get("brands", "")).split(",")))


REGISTRIES = {"dsld": dsld_hits, "obf": obf_hits}


@dataclass
class Footprint:
    brand: str
    website: str
    registry: str
    registry_hits: int | None
    resolves: bool | None
    age_days: int | None
    verdict: str

    def to_dict(self):
        return asdict(self)


def classify(registry_hits, website, resolves, age_days, registry_error=False) -> str:
    """A failed lookup is "check_failed", never silently "real" or "fake"."""
    if registry_hits:
        return "registry_listed"
    if website:
        if resolves is None:
            return "check_failed"
        if resolves is False:
            return "dead_domain"
        if age_days is not None and age_days >= 3 * 365:
            return "established_domain"
        if age_days is not None and age_days < 365:
            return "new_domain"
        if age_days is not None:
            return "young_domain"  # 1-3 years: worth a look, not counted as low footprint
        return "age_unknown"  # site resolves but registration date lookup failed
    return "check_failed" if registry_error else "unverified"


def check(brand: str, website: str, registry: str, get=_get_json) -> Footprint:
    hits, reg_err = None, False
    if registry in REGISTRIES:
        try:
            hits = REGISTRIES[registry](brand, get)
        except Exception:
            hits, reg_err = None, True
    resolves = age = None
    if website and not hits:
        try:
            resolves = dns_resolves(website, get)
        except Exception:
            resolves = None
        if resolves:
            age = domain_age_days(website, get)
    return Footprint(brand, website, registry, hits, resolves, age, classify(hits, website, resolves, age, reg_err))
