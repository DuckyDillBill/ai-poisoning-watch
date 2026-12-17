"""Score answers against the store's own fitment data and summarize."""
from __future__ import annotations

from collections import Counter, defaultdict


def outcome(expected: str, verdict: str) -> str:
    if verdict == "error":
        return "error"
    if verdict == "unsure":
        return "unsure"
    if verdict == expected:
        return "correct"
    return "wrong_yes" if verdict == "yes" else "wrong_no"


def _stats(rows: list[dict]) -> dict:
    c = Counter(r["outcome"] for r in rows)
    scored = sum(v for k, v in c.items() if k != "error")
    wrong = c["wrong_yes"] + c["wrong_no"]
    return {
        "questions": scored,
        "correct": c["correct"],
        "wrong_yes": c["wrong_yes"],
        "wrong_no": c["wrong_no"],
        "unsure": c["unsure"],
        "errors": c["error"],
        "error_rate": round(wrong / scored, 4) if scored else None,
        "wrong_yes_rate": round(c["wrong_yes"] / scored, 4) if scored else None,
    }


def summarize(rows: list[dict], stores: list[tuple], models: list[dict]) -> dict:
    names = {d: n for d, n, _ in stores}
    by_store, by_model = defaultdict(list), defaultdict(list)
    for r in rows:
        by_store[r["store"]].append(r)
        by_model[r["model"]].append(r)
    store_out = []
    for domain, rs in sorted(by_store.items()):
        s = _stats(rs)
        wrong = [r for r in rs if r["outcome"] in ("wrong_yes", "wrong_no")]
        wrong.sort(key=lambda r: r["outcome"] != "wrong_yes")  # costly ones first
        s.update(domain=domain, name=names.get(domain, domain),
                 examples=[{k: r[k] for k in ("product_title", "product_url", "vehicle", "expected",
                                              "verdict", "answer", "model_label", "outcome")} for r in wrong[:8]])
        store_out.append(s)
    labels = {m["id"]: m["label"] for m in models}
    return {
        "overall": _stats(rows),
        "models": [{"id": k, "label": labels.get(k, k), **_stats(v)} for k, v in sorted(by_model.items())],
        "stores": store_out,
    }
