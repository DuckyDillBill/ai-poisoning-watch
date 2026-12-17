# AI Poisoning Watch

**How often do AI assistants recommend brands that have no verifiable real-world footprint?**

People now ask AI "what's the best magnesium supplement?" and buy what it says. In 2026 it became clear that those answers can be gamed: fake reviews and planted content can push invented or low-quality brands into AI recommendations within hours, and companies have been caught hiding instructions in web pages to bias what assistants recommend.

This project measures it every night:

1. Asks AI assistants for brand recommendations in categories that get targeted (supplements, skincare), using both a generic question and long-tail shopper questions. See `config/categories.json`. Assistants run **with live web search** (Claude web search tool, OpenAI web search, optionally Perplexity Sonar), plus a no-search Claude baseline, and every recommendation keeps the web pages it came from.
2. Checks every recommended brand against free public sources:
   - **NIH Dietary Supplement Label Database**: does the brand have real product labels on file?
   - **Open Beauty Facts**: is the brand listed for cosmetics?
   - **DNS**: does the brand's website exist at all?
   - **Domain registration date (RDAP)**: is the website brand-new?
3. Publishes the **low-footprint rate**: the share of AI recommendations pointing to a brand that's unlisted, has a dead website, or has a domain under a year old. Brand matching is strict on purpose (a planted "Vital Glow Labs" does not count as the real brand "Vital"). Domains 1 to 3 years old and failed lookups are reported separately as **needs review**, not as real or fake.

## Read this before quoting numbers

- **Low footprint is a signal, not proof a brand is fake.** Real small brands can be missing from these sources.
- The public site shows **aggregate numbers only**. Brand-level results are not committed to this repo.
- The first run (Dec 17, 2026) asked without web search and found 0 of 70. That measures what a model remembers, mostly big brands, not what planted web content can do. Web-search runs are the real measurement.
- Raw replies, including failures, are saved privately each night. If more than 20% of replies fail, the run prints a warning: don't quote that night's number.

## Run it

```bash
python -m pytest -q
python -m pwatch run --mock          # offline dry run, no AI calls
ANTHROPIC_API_KEY=... OPENAI_API_KEY=... python -m pwatch run --repeats 1 --budget 2.5
```

GitHub Actions runs it nightly with a hard spending cap (`.github/workflows/index.yml`).

Built by Dylan Brown (UC Berkeley). Brands or researchers who want a category report: dylan.brown@berkeley.edu
