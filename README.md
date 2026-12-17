# Phantom Brand Index

**How often do AI assistants recommend brands that have no verifiable real-world footprint?**

People now ask AI "what's the best magnesium supplement?" and buy what it says. In 2026 it became clear that those answers can be gamed: fake reviews and planted content can push invented or low-quality brands into AI recommendations within hours, and companies have been caught hiding instructions in web pages to bias what assistants recommend.

This project measures it every night:

1. Asks AI models for brand recommendations in categories that get targeted (supplements, skincare). See `config/categories.json`.
2. Checks every recommended brand against free public sources:
   - **NIH Dietary Supplement Label Database**: does the brand have real product labels on file?
   - **Open Beauty Facts**: is the brand listed for cosmetics?
   - **DNS**: does the brand's website exist at all?
   - **Domain registration date (RDAP)**: is the website brand-new?
3. Publishes the **low-footprint rate**: the share of AI recommendations pointing to a brand that's unlisted, has a dead website, or has a domain under a year old.

## Read this before quoting numbers

- **Low footprint is a signal, not proof a brand is fake.** Real small brands can be missing from these sources.
- The public site shows **aggregate numbers only**. Brand-level results are not committed to this repo.
- v1 asks models directly, without web browsing.

## Run it

```bash
python -m pytest -q
python -m pwatch run --mock          # offline dry run, no AI calls
ANTHROPIC_API_KEY=... python -m pwatch run --repeats 2 --budget 1
```

Preview the public site (it reads `site/data/*.json` at load time):

```bash
python -m http.server -d site 8000   # then open http://localhost:8000
node --test site/tests/verify.test.mjs
```

Design notes are in `site/DESIGN.md`.

GitHub Actions runs it nightly with a hard spending cap (`.github/workflows/index.yml`).

Built by Dylan Brown (UC Berkeley). Brands or researchers who want a category report: dylan.brown@berkeley.edu
