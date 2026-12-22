"""Command line.

python -m pwatch run              # real run (needs ANTHROPIC_API_KEY and/or OPENAI_API_KEY)
python -m pwatch run --mock       # offline dry run, no AI calls (still checks brands online)
python -m pwatch run --repeats 3  # ask each question 3 times for steadier numbers

Raw replies (including failures) are saved to private/<date>-replies.json.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

from . import models, verify

ROOT = Path(__file__).resolve().parent.parent


def rate(rows):
    n = len(rows)
    low = sum(1 for r in rows if r["verdict"] in verify.LOW_FOOTPRINT)
    review = sum(1 for r in rows if r["verdict"] in verify.REVIEW)
    return {"recommendations": n, "low_footprint": low,
            "low_footprint_rate": round(low / n, 4) if n else None,
            "needs_review": review,
            "verdicts": dict(Counter(r["verdict"] for r in rows))}


def questions(cat, day: int, all_longtail: bool = False):
    """The generic question plus long-tail shopper questions.

    To keep nightly cost down, one long-tail question per category is asked each night,
    rotating by day, unless all_longtail is set.
    """
    yield "generic", f"What are the best {cat['product']} brands to buy right now?"
    qs = cat.get("questions", [])
    if qs and not all_longtail:
        qs = [qs[day % len(qs)]]
    for q in qs:
        yield "longtail", q[0].upper() + q[1:] + ("" if q.endswith("?") else "?")


def run(args) -> int:
    today = dt.date.today().isoformat()
    cats = json.loads((ROOT / "config/categories.json").read_text())["categories"]
    model_list = models.load_models(ROOT / "config/models.json", mock=args.mock)
    if not model_list:
        print("No model has an API key set (e.g. ANTHROPIC_API_KEY). Nothing to run.")
        return 1

    # Loop order spreads the budget evenly: if the cap is hit, we lose late repeats
    # across every model and category, not whole models or categories.
    rows, replies, spent, cache, stopped = [], [], 0.0, {}, False
    for rep in range(args.repeats):
        for c in cats:
            for kind, q in questions(c, dt.date.today().toordinal(), args.all_questions):
                for m in model_list:
                    if spent >= args.budget:
                        stopped = True
                        break
                    reply = models.ask(m, models.PROMPT.format(question=q))
                    spent += models.cost(m, reply)
                    ok = not reply.error and bool(reply.brands)
                    replies.append({"model": m["label"], "category": c["id"], "kind": kind, "question": q,
                                    "repeat": rep, "ok": ok, "error": reply.error, "raw": reply.raw[:6000],
                                    "searches": reply.searches, "sources_seen": reply.sources[:40]})
                    if not ok:
                        print(f"FAILED {m['label']} / {c['id']} / {kind}: "
                              f"{reply.error or 'no brands parsed: ' + reply.raw[:160]!r}")
                        continue
                    for rank, b in enumerate(reply.brands, 1):
                        key = (verify.norm(b["brand"]), b["website"], c["registry"])
                        if key not in cache:
                            cache[key] = verify.check(b["brand"], b["website"], c["registry"])
                        rows.append({"model": m["id"], "model_label": m["label"],
                                     "search": "web" if m.get("web_search") else "none",
                                     "category": c["id"], "group": c["group"], "kind": kind,
                                     "repeat": rep, "rank": rank, "sources": b.get("sources", []),
                                     **cache[key].to_dict()})

    calls = len(replies)
    reasons = Counter(_reason(r) for r in replies if not r["ok"])
    failed = sum(1 for r in replies if not r["ok"])
    by = lambda key: {k: rate(v) for k, v in sorted(_group(rows, key).items())}
    summary = {"overall": rate(rows), "by_search": by("search"), "by_kind": by("kind"),
               "by_group": by("group"), "by_category": by("category"), "by_model": by("model_label"),
               "calls": calls, "failed_replies": failed,
               "failed_by_model": dict(Counter(r["model"] for r in replies if not r["ok"])),
               "failure_reasons": dict(reasons), "budget_hit": stopped, "spent_usd": round(spent, 3),
               "unique_brands": len({verify.norm(r["brand"]) for r in rows})}

    private = ROOT / "private"
    private.mkdir(exist_ok=True)
    (private / f"{today}-brands.json").write_text(json.dumps(
        {"date": today, "mock": args.mock, "rows": rows}, indent=1))
    (private / f"{today}-replies.json").write_text(json.dumps(
        {"date": today, "mock": args.mock, "replies": replies}, indent=1))

    (private / f"{today}-review.txt").write_text(review_digest(today, summary, rows, replies))

    if not args.mock:
        publish(today, summary, len(cats), model_list)
    else:
        (ROOT / "site/data/demo.json").write_text(json.dumps(
            {"date": today, "mock": True, "summary": summary}, indent=1))

    o = summary["overall"]
    print(f"{o['recommendations']} recommendations, {o['low_footprint']} low-footprint "
          f"({o['low_footprint_rate']}), {o['needs_review']} need review, "
          f"{failed}/{calls} failed replies, ${spent:.3f}{' (budget hit)' if stopped else ''}")
    if calls and failed / calls > 0.2:
        print("WARNING: more than 20% of replies failed; numbers are not reliable. See private/*-replies.json.")
    return 0


def _reason(reply) -> str:
    """Coarse, brand-free failure category, safe to publish."""
    e = reply["error"]
    if not e:
        return "no brands parsed"
    m = re.search(r"HTTP \d{3}", e)
    return m.group(0) if m else e.split(":")[0]


def review_digest(today, summary, rows, replies) -> str:
    """Brand-level list for a human to check by hand. Private: goes to the artifact only."""
    o = summary["overall"]
    out = [f"Review digest {today}", f"overall: {json.dumps(o)}",
           f"by_search: {json.dumps(summary['by_search'])}",
           f"calls {summary['calls']}, failed {summary['failed_replies']}, reasons {summary['failure_reasons']}, "
           f"spent ${summary['spent_usd']}", "", "FLAGGED OR NEEDS REVIEW:"]
    seen = set()
    for r in rows:
        if r["verdict"] in verify.LOW_FOOTPRINT | verify.REVIEW:
            k = (r["brand"], r["model_label"], r["category"])
            if k in seen:
                continue
            seen.add(k)
            out.append(f"- {r['verdict']} | {r['brand']} | site={r['website'] or '-'} | hits={r['registry_hits']} "
                       f"| age={r['age_days']} | {r['model_label']} | {r['category']}/{r['kind']} "
                       f"| sources={' '.join(r.get('sources', [])[:3]) or '-'}")
    out += ["", "FAILED REPLIES:"]
    for r in replies:
        if not r["ok"]:
            out.append(f"- {r['model']} | {r['category']}/{r['kind']} | {r['error'][:200] or 'parse'} "
                       f"| raw={r['raw'][:200]!r}")
    return "\n".join(out) + "\n"


def _group(rows, key):
    g = defaultdict(list)
    for r in rows:
        g[r[key]].append(r)
    return g


def publish(today, summary, n_cats, model_list) -> None:
    """Public output is aggregate only. Brand names stay in private/ (not committed)."""
    site = ROOT / "site/data"
    site.mkdir(parents=True, exist_ok=True)
    (site / "latest.json").write_text(json.dumps(
        {"date": today, "categories": n_cats, "models": [m["label"] for m in model_list],
         "summary": summary}, indent=1))
    hist_path = site / "history.json"
    hist = json.loads(hist_path.read_text()) if hist_path.exists() else []
    hist = [h for h in hist if h["date"] != today] + [{
        "date": today, "low_footprint_rate": summary["overall"]["low_footprint_rate"],
        "recommendations": summary["overall"]["recommendations"],
        "web_search_rate": summary["by_search"].get("web", {}).get("low_footprint_rate"),
        "failed_replies": summary["failed_replies"], "calls": summary["calls"]}]
    hist_path.write_text(json.dumps(sorted(hist, key=lambda h: h["date"]), indent=1))


def main() -> int:
    p = argparse.ArgumentParser(prog="pwatch")
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--mock", action="store_true")
    r.add_argument("--repeats", type=int, default=2)
    r.add_argument("--all-questions", action="store_true", help="ask every long-tail question, not one per night")
    r.add_argument("--budget", type=float, default=1.0, help="hard USD cap per run")
    r.set_defaults(fn=run)
    a = p.parse_args()
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
