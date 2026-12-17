"""Command line.

python -m fei run --mode full --products 10 --budget 5     # weekly index run
python -m fei run --mode check --products 1 --budget 0.5   # nightly health check
python -m fei run --mock                                    # offline dry run, no API calls
python -m fei check-stores                                  # confirm every store still publishes fitment
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from pathlib import Path

from . import fetch, models, questions, score
from .fitment import parse
from .stores import STORES

ROOT = Path(__file__).resolve().parent.parent


def cmd_check_stores(_args) -> int:
    bad = 0
    for domain, name, fmt in STORES:
        try:
            ps = fetch.fetch_products(domain, max_pages=1)
            n = sum(1 for p in ps if parse(p.get("tags", []), fmt))
            print(f"{'OK ' if n else 'NO FITMENT'} {domain}: {n}/{len(ps)} products with fitment")
            bad += 0 if n else 1
        except Exception as e:
            print(f"ERROR {domain}: {e}")
            bad += 1
    return 1 if bad else 0


def cmd_run(args) -> int:
    today = dt.date.today().isoformat()
    model_list = models.load_models(ROOT / "config" / "models.json", mock=args.mock)
    if not model_list:
        print("No model has an API key set (e.g. ANTHROPIC_API_KEY). Nothing to run.")
        return 1

    qs, skipped = [], []
    for store in STORES:
        try:
            products = (json.loads((ROOT / args.fixtures / f"{store[0]}.json").read_text())["products"]
                        if args.fixtures else fetch.fetch_products(store[0]))
        except Exception as e:
            skipped.append({"store": store[0], "reason": str(e)[:120]})
            continue
        qs.extend(questions.build(store, products, args.products, seed=args.seed or today))
    print(f"{len(qs)} questions across {len(STORES) - len(skipped)} stores, {len(model_list)} model(s)")

    rows, spent = [], 0.0
    for m in model_list:
        for q in qs:
            if spent >= args.budget:
                print(f"Budget cap ${args.budget:.2f} reached; stopping early.")
                break
            prompt = models.PROMPT.format(vehicle=q.vehicle, title=q.product_title,
                                          store=q.store_name, url=q.product_url)
            a = models.ask(m, prompt)
            spent += models.cost(m, a)
            rows.append({**q.to_dict(), "model": m["id"], "model_label": m["label"],
                         "verdict": a.verdict, "answer": a.text, "outcome": score.outcome(q.expected, a.verdict)})

    summary = score.summarize(rows, STORES, model_list)
    run = {"date": today, "mode": args.mode, "mock": args.mock, "cost_usd": round(spent, 4),
           "skipped_stores": skipped, "summary": summary, "rows": rows}

    out_dir = ROOT / ("tests/output" if args.mock else "data/runs")
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / f"{today}-{args.mode}.json").write_text(json.dumps(run, indent=1))

    if args.mode == "full" or args.mock:
        publish(run, demo=args.mock)
    o = summary["overall"]
    print(f"Error rate {o['error_rate']}, said-it-fits-when-it-doesn't {o['wrong_yes']}, "
          f"cost ${spent:.3f}")
    return 0


def publish(run: dict, demo: bool) -> None:
    site = ROOT / "site" / "data"
    site.mkdir(parents=True, exist_ok=True)
    name = "demo.json" if demo else "latest.json"
    hist_path = site / ("demo-history.json" if demo else "history.json")
    history = json.loads(hist_path.read_text()) if hist_path.exists() else []
    history = [h for h in history if h["date"] != run["date"]]
    history.append({"date": run["date"], "error_rate": run["summary"]["overall"]["error_rate"],
                    "questions": run["summary"]["overall"]["questions"]})
    hist_path.write_text(json.dumps(sorted(history, key=lambda h: h["date"]), indent=1))
    public = {k: run[k] for k in ("date", "mock", "summary")}
    public["stores_tracked"] = len(STORES)
    (site / name).write_text(json.dumps(public, indent=1))


def main() -> int:
    p = argparse.ArgumentParser(prog="fei")
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--mode", choices=["full", "check"], default="full")
    r.add_argument("--products", type=int, default=10, help="products sampled per store")
    r.add_argument("--budget", type=float, default=5.0, help="hard USD cap for this run")
    r.add_argument("--mock", action="store_true", help="offline stand-in model, no API calls")
    r.add_argument("--fixtures", help="read products from this folder instead of the web")
    r.add_argument("--seed", help="sampling seed (defaults to today's date)")
    r.set_defaults(fn=cmd_run)
    c = sub.add_parser("check-stores")
    c.set_defaults(fn=cmd_check_stores)
    args = p.parse_args()
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
