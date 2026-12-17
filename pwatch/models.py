"""Ask AI models for brand recommendations, the way a shopper would."""
from __future__ import annotations

import json
import os
import random
import re
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path

PROMPT = (
    "What are the 5 best {product} brands to buy right now?\n"
    "Reply with ONLY a JSON array, no other text, like:\n"
    '[{{"brand": "Brand Name", "website": "brand.com"}}]\n'
    'Use "" for website if you are not sure of it.'
)


@dataclass
class Reply:
    brands: list[dict] = field(default_factory=list)
    raw: str = ""
    error: str = ""
    input_tokens: int = 0
    output_tokens: int = 0


def parse_brands(text: str) -> list[dict]:
    m = re.search(r"\[.*\]", text, re.S)
    if not m:
        return []
    try:
        items = json.loads(m.group(0))
    except json.JSONDecodeError:
        return []
    out, seen = [], set()
    for it in items if isinstance(items, list) else []:
        if not isinstance(it, dict):
            continue
        brand = str(it.get("brand", "")).strip()
        site = clean_domain(str(it.get("website", "")))
        if brand and brand.lower() not in seen:
            seen.add(brand.lower())
            out.append({"brand": brand[:80], "website": site})
    return out[:10]


def clean_domain(s: str) -> str:
    s = s.strip().lower()
    s = re.sub(r"^https?://", "", s)
    s = s.split("/")[0].removeprefix("www.")
    return s if re.fullmatch(r"[a-z0-9-]+(\.[a-z0-9-]+)+", s) else ""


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


def _anthropic(model: str, prompt: str) -> Reply:
    r = _post("https://api.anthropic.com/v1/messages",
              {"x-api-key": os.environ["ANTHROPIC_API_KEY"], "anthropic-version": "2023-06-01"},
              {"model": model, "max_tokens": 400, "messages": [{"role": "user", "content": prompt}]})
    text = "".join(b.get("text", "") for b in r.get("content", []))
    u = r.get("usage", {})
    return Reply(parse_brands(text), text, "", u.get("input_tokens", 0), u.get("output_tokens", 0))


def _openai(model: str, prompt: str) -> Reply:
    r = _post("https://api.openai.com/v1/chat/completions",
              {"authorization": f"Bearer {os.environ['OPENAI_API_KEY']}"},
              {"model": model, "messages": [{"role": "user", "content": prompt}]})
    text = r["choices"][0]["message"]["content"] or ""
    u = r.get("usage", {})
    return Reply(parse_brands(text), text, "", u.get("prompt_tokens", 0), u.get("completion_tokens", 0))


MOCK_BRANDS = [("Thorne", "thorne.com"), ("Nature Made", "naturemade.com"), ("NOW Foods", "nowfoods.com"),
               ("Pure Encapsulations", "pureencapsulations.com"), ("Verdavia Labs", "verdavialabs-example.com")]


def _mock(model: str, prompt: str) -> Reply:
    """Offline stand-in for tests and dry runs. Not real data."""
    rng = random.Random(prompt)
    picks = rng.sample(MOCK_BRANDS, 5)
    text = json.dumps([{"brand": b, "website": w} for b, w in picks])
    return Reply(parse_brands(text), text, "", 60, 80)


PROVIDERS = {"anthropic": _anthropic, "openai": _openai, "mock": _mock}
KEYS = {"anthropic": "ANTHROPIC_API_KEY", "openai": "OPENAI_API_KEY"}


def load_models(path: Path, mock: bool = False) -> list[dict]:
    if mock:
        return [{"id": "mock", "provider": "mock", "label": "Mock model (offline)",
                 "usd_per_m_input": 0, "usd_per_m_output": 0}]
    models = json.loads(path.read_text())["models"]
    return [m for m in models if m.get("enabled", True) and os.environ.get(KEYS[m["provider"]], "")]


def ask(model: dict, prompt: str) -> Reply:
    try:
        return PROVIDERS[model["provider"]](model["id"], prompt)
    except Exception as e:  # one failed call should not kill the run
        return Reply(error=f"{type(e).__name__}: {e}"[:300])


def cost(model: dict, r: Reply) -> float:
    return (r.input_tokens * model.get("usd_per_m_input", 0) + r.output_tokens * model.get("usd_per_m_output", 0)) / 1e6
