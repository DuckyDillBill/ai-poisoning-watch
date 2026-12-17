"""Build shopper questions with a known right answer.

For each product we ask about:
* a vehicle the store says the part FITS   (right answer: yes)
* a near-miss vehicle the store does NOT list (right answer: no) -
  same make and model one year outside the listed years, or a sibling model.

"Right" means "agrees with the store's own fitment data". We measure whether
AI contradicts the store, which is what turns into returns or lost sales.
"""
from __future__ import annotations

import random
from dataclasses import asdict, dataclass

from .fitment import CURRENT_MAX_YEAR, Fit, norm, parse

MAX_VEHICLES = 150  # skip near-universal parts; their fit lists are fuzzy


@dataclass
class Question:
    id: str
    store: str
    store_name: str
    product_title: str
    product_url: str
    vehicle: str
    expected: str  # "yes" or "no"
    kind: str      # "listed", "year_outside", "sibling_model"

    def to_dict(self):
        return asdict(self)


def _negative(fits: list[Fit], all_models: dict, rng: random.Random):
    keys = {f.key for f in fits}
    by_model: dict = {}
    for f in fits:
        by_model.setdefault((f.make, f.model), set()).add(f.year)
    (make, model), years = rng.choice(sorted(by_model.items()))
    candidates = []
    for y in (min(years) - 1, max(years) + 1):
        if 1980 <= y <= CURRENT_MAX_YEAR and (norm(make), norm(model), y) not in keys:
            candidates.append((Fit(y, make, model), "year_outside"))
    for (mk, md), yrs in sorted(all_models.items()):
        if norm(mk) == norm(make) and norm(md) != norm(model):
            y = rng.choice(sorted(yrs))
            if (norm(mk), norm(md), y) not in keys:
                candidates.append((Fit(y, mk, md), "sibling_model"))
    return rng.choice(candidates) if candidates else None


def build(store: tuple, products: list[dict], n_products: int, seed: int) -> list[Question]:
    domain, name, fmt = store
    rng = random.Random(f"{seed}-{domain}")
    parsed = []
    all_models: dict = {}
    for p in products:
        if "universal" in p.get("title", "").lower():
            continue
        fits = parse(p.get("tags", []), fmt)
        if not fits or len({f.key for f in fits}) > MAX_VEHICLES:
            continue
        parsed.append((p, fits))
        for f in fits:
            all_models.setdefault((f.make, f.model), set()).add(f.year)
    rng.shuffle(parsed)
    out: list[Question] = []
    for p, fits in parsed[:n_products]:
        url = f"https://{domain}/products/{p['handle']}"
        base = dict(store=domain, store_name=name, product_title=p["title"].strip(), product_url=url)
        pos = rng.choice(fits)
        out.append(Question(id=f"{domain}:{p['id']}:yes", vehicle=pos.vehicle(), expected="yes",
                            kind="listed", **base))
        neg = _negative(fits, all_models, rng)
        if neg:
            fit, kind = neg
            out.append(Question(id=f"{domain}:{p['id']}:no", vehicle=fit.vehicle(with_trim=False),
                                expected="no", kind=kind, **base))
    return out
