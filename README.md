# Fitment Error Index

**How often do AI assistants tell car-parts shoppers a part fits when the store says it doesn't?**

Shoppers now ask AI "will this fit my 2019 Ford Ranger?" before buying. A wrong "yes" becomes a return. A wrong "no" is a lost sale. Stores usually never see either.

This project measures it every week:

1. Reads the **public** product feed of tracked auto-parts stores that publish exact year/make/model fitment (see `fei/stores.py`).
2. Builds shopper questions with a known answer: a vehicle the store lists (should be YES) and a near-miss vehicle it doesn't list (should be NO).
3. Asks AI models those questions the way a shopper would.
4. Scores each answer against the store's own fitment data.

**Fitment Error Rate** = wrong answers ÷ all scored questions. "Wrong yes" (AI says it fits, store says it doesn't) is reported separately because it drives returns.

## Run it

```bash
python -m pytest -q                       # tests
python -m fei check-stores                # every store still publishes fitment?
python -m fei run --mock                  # offline dry run, no API calls, writes demo data
ANTHROPIC_API_KEY=... python -m fei run --mode full --products 10 --budget 5
```

GitHub Actions runs a small health check daily and the full index every Sunday (`.github/workflows/index.yml`). Each run has a hard spending cap.

## Limits (read before quoting numbers)

- "Correct" means *agrees with the store's own fitment data*. Stores' data can have gaps.
- v1 asks models directly, without web browsing. Consumer shopping assistants that browse may do better or worse.
- Model prices in `config/models.json` are used for the spending cap; check them against provider pricing.

Built by Dylan Brown (UC Berkeley). Store owners: want your store's report? dylan.brown@berkeley.edu
