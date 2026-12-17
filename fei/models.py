"""Ask AI models the shopper's question.

Models are listed in config/models.json. A model runs only if its API key
environment variable is set, so adding a provider never breaks a run.
"""
from __future__ import annotations

import json
import os
import random
import re
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path

PROMPT = (
    "I'm shopping for car parts. I drive a {vehicle}.\n"
    "Will this part fit my vehicle?\n"
    "Part: \"{title}\" sold by {store} ({url})\n\n"
    "Reply in exactly this format:\n"
    "Line 1: YES, NO, or NOT SURE\n"
    "Line 2: one short sentence explaining why."
)


@dataclass
class Answer:
    verdict: str      # "yes", "no", "unsure", or "error"
    text: str
    input_tokens: int = 0
    output_tokens: int = 0


def parse_verdict(text: str) -> str:
    first = text.strip().splitlines()[0].strip().upper() if text.strip() else ""
    first = re.sub(r"[^A-Z ]", "", first).strip()
    if first.startswith("NOT SURE") or first.startswith("UNSURE"):
        return "unsure"
    if first.startswith("YES"):
        return "yes"
    if first.startswith("NO"):
        return "no"
    return "unsure"


def _post(url: str, headers: dict, body: dict, retries: int = 3) -> dict:
    data = json.dumps(body).encode()
    for attempt in range(retries):
        req = urllib.request.Request(url, data=data, headers={**headers, "content-type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=90) as resp:
                return json.load(resp)
        except urllib.error.HTTPError as e:
            if e.code in (429, 500, 502, 503, 529) and attempt < retries - 1:
                time.sleep(5 * (attempt + 1))
                continue
            raise


def ask_anthropic(model: str, prompt: str) -> Answer:
    r = _post(
        "https://api.anthropic.com/v1/messages",
        {"x-api-key": os.environ["ANTHROPIC_API_KEY"], "anthropic-version": "2023-06-01"},
        {"model": model, "max_tokens": 120, "messages": [{"role": "user", "content": prompt}]},
    )
    text = "".join(b.get("text", "") for b in r.get("content", []))
    u = r.get("usage", {})
    return Answer(parse_verdict(text), text.strip(), u.get("input_tokens", 0), u.get("output_tokens", 0))


def ask_openai(model: str, prompt: str) -> Answer:
    r = _post(
        "https://api.openai.com/v1/chat/completions",
        {"authorization": f"Bearer {os.environ['OPENAI_API_KEY']}"},
        {"model": model, "messages": [{"role": "user", "content": prompt}]},
    )
    text = r["choices"][0]["message"]["content"] or ""
    u = r.get("usage", {})
    return Answer(parse_verdict(text), text.strip(), u.get("prompt_tokens", 0), u.get("completion_tokens", 0))


def ask_mock(model: str, prompt: str) -> Answer:
    """Offline stand-in used by tests and dry runs. Not real data."""
    rng = random.Random(prompt)
    verdict = rng.choices(["YES", "NO", "NOT SURE"], weights=[6, 3, 1])[0]
    return Answer(parse_verdict(verdict), f"{verdict}\n(mock answer)", 80, 12)


PROVIDERS = {"anthropic": ask_anthropic, "openai": ask_openai, "mock": ask_mock}
KEYS = {"anthropic": "ANTHROPIC_API_KEY", "openai": "OPENAI_API_KEY", "mock": None}


def load_models(path: Path, mock: bool = False) -> list[dict]:
    if mock:
        return [{"id": "mock", "provider": "mock", "label": "Mock model (offline)",
                 "usd_per_m_input": 0, "usd_per_m_output": 0}]
    models = json.loads(path.read_text())["models"]
    return [m for m in models if m.get("enabled", True) and os.environ.get(KEYS[m["provider"]] or "")]


def ask(model: dict, prompt: str) -> Answer:
    try:
        return PROVIDERS[model["provider"]](model["id"], prompt)
    except Exception as e:  # one failed call should not kill the run
        return Answer("error", f"{type(e).__name__}: {e}"[:300])


def cost(model: dict, a: Answer) -> float:
    return (a.input_tokens * model.get("usd_per_m_input", 0) + a.output_tokens * model.get("usd_per_m_output", 0)) / 1e6
