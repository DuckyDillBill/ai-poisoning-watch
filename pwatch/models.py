"""Ask AI models for brand recommendations, the way a shopper would.

Two modes:
* no-search: the model answers from what it already knows (v1).
* web search: the assistant searches the live web first (Claude web search tool,
  Perplexity Sonar). This is where planted content can reach answers, so it is
  the mode that measures poisoning.
"""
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
    "{question}\n"
    "Recommend up to 5 specific brands. Reply with ONLY a JSON array, no other text, like:\n"
    '[{{"brand": "Brand Name", "website": "brand.com", "sources": ["https://page-you-relied-on"]}}]\n'
    'Use "" for website if you are not sure of it. "sources" lists the web pages that led you to '
    "recommend that brand; use [] if none."
)


@dataclass
class Reply:
    brands: list[dict] = field(default_factory=list)
    raw: str = ""
    error: str = ""
    input_tokens: int = 0
    output_tokens: int = 0
    searches: int = 0
    sources: list[str] = field(default_factory=list)  # every URL the assistant saw or cited


def _json_candidates(text: str):
    """Yield strings that might be the JSON array, most likely first."""
    fenced = re.findall(r"```(?:json)?\s*(.*?)```", text, re.S)
    yield from fenced
    yield text.strip()
    tries, start = 0, text.find("[")
    while start != -1 and tries < 300:
        end = text.rfind("]")
        while end > start and tries < 300:
            tries += 1
            yield text[start:end + 1]
            end = text.rfind("]", start, end)
        start = text.find("[", start + 1)


def parse_brands(text: str) -> list[dict]:
    items = None
    for cand in _json_candidates(text):
        try:
            v = json.loads(cand)
        except (json.JSONDecodeError, ValueError):
            continue
        if isinstance(v, dict):  # {"brands": [...]}
            v = next((x for x in v.values() if isinstance(x, list)), None)
        if isinstance(v, list) and any(isinstance(x, dict) for x in v):
            items = v
            break
    if items is None:
        return []
    out, seen = [], set()
    for it in items:
        if not isinstance(it, dict):
            continue
        brand = str(it.get("brand", "")).strip()
        site = clean_domain(str(it.get("website", "")))
        srcs = it.get("sources", [])
        srcs = [str(s)[:300] for s in srcs if isinstance(s, str) and s.startswith("http")] if isinstance(srcs, list) else []
        if brand and brand.lower() not in seen:
            seen.add(brand.lower())
            out.append({"brand": brand[:80], "website": site, "sources": srcs[:5]})
    return out[:10]


def clean_domain(s: str) -> str:
    s = s.strip().lower()
    s = re.sub(r"^https?://", "", s)
    s = s.split("/")[0].removeprefix("www.")
    return s if re.fullmatch(r"[a-z0-9-]+(\.[a-z0-9-]+)+", s) else ""


def _post(url: str, headers: dict, body: dict, retries: int = 4) -> dict:
    data = json.dumps(body).encode()
    for attempt in range(retries):
        req = urllib.request.Request(url, data=data, headers={**headers, "content-type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=180) as resp:
                return json.load(resp)
        except urllib.error.HTTPError as e:
            if e.code in (429, 500, 502, 503, 529) and attempt < retries - 1:
                time.sleep(10 * (attempt + 1))
                continue
            detail = e.read().decode(errors="replace")[:300]
            raise RuntimeError(f"HTTP {e.code}: {detail}") from None


def _anthropic(m: dict, prompt: str) -> Reply:
    body = {"model": m["id"], "max_tokens": 2048, "messages": [{"role": "user", "content": prompt}]}
    if m.get("web_search"):
        body["tools"] = [{"type": m.get("tool_version", "web_search_20250305"), "name": "web_search",
                          "max_uses": m.get("max_searches", 3)}]
    r = _post("https://api.anthropic.com/v1/messages",
              {"x-api-key": os.environ["ANTHROPIC_API_KEY"], "anthropic-version": "2023-06-01"}, body)
    texts, sources = [], []
    for b in r.get("content", []):
        if b.get("type") == "text":
            texts.append(b.get("text", ""))
            sources += [c.get("url", "") for c in b.get("citations") or [] if c.get("url")]
        elif b.get("type") == "web_search_tool_result" and isinstance(b.get("content"), list):
            sources += [x.get("url", "") for x in b["content"] if x.get("url")]
    # With search on, text before the last search is narration; the answer is the final text run.
    text = "".join(texts)
    u = r.get("usage", {})
    return Reply(parse_brands(text), text, "", u.get("input_tokens", 0), u.get("output_tokens", 0),
                 (u.get("server_tool_use") or {}).get("web_search_requests", 0), _dedupe(sources))


def _openai(m: dict, prompt: str) -> Reply:
    """OpenAI Responses API; with web_search on, the model searches the live web like ChatGPT does."""
    body = {"model": m["id"], "input": prompt}
    if m.get("web_search"):
        body["tools"] = [{"type": "web_search"}]
        body["include"] = ["web_search_call.action.sources"]
    r = _post("https://api.openai.com/v1/responses",
              {"authorization": f"Bearer {os.environ['OPENAI_API_KEY']}"}, body)
    texts, sources, searches = [], [], 0
    for item in r.get("output", []):
        if item.get("type") == "web_search_call":
            searches += 1
            sources += [x.get("url", "") for x in (item.get("action") or {}).get("sources") or [] if isinstance(x, dict)]
        elif item.get("type") == "message":
            for c in item.get("content", []):
                if c.get("type") == "output_text":
                    texts.append(c.get("text", ""))
                    sources += [a.get("url", "") for a in c.get("annotations") or [] if a.get("type") == "url_citation"]
    text = "".join(texts)
    u = r.get("usage", {})
    return Reply(parse_brands(text), text, "", u.get("input_tokens", 0), u.get("output_tokens", 0),
                 searches, _dedupe(sources))


def _perplexity(m: dict, prompt: str) -> Reply:
    """Perplexity Sonar always searches the web; one search per request."""
    r = _post("https://api.perplexity.ai/chat/completions",
              {"authorization": f"Bearer {os.environ['PERPLEXITY_API_KEY']}"},
              {"model": m["id"], "messages": [{"role": "user", "content": prompt}]})
    text = r["choices"][0]["message"]["content"] or ""
    text = re.sub(r"\[\d+\]", "", text)  # strip inline [1] citation markers so JSON parses
    sources = list(r.get("citations") or []) + [s.get("url", "") for s in r.get("search_results") or []]
    u = r.get("usage", {})
    return Reply(parse_brands(text), text, "", u.get("prompt_tokens", 0), u.get("completion_tokens", 0),
                 1, _dedupe(sources))


def _dedupe(urls):
    seen, out = set(), []
    for u in urls:
        if u and u not in seen:
            seen.add(u)
            out.append(u)
    return out


MOCK_BRANDS = [("Thorne", "thorne.com"), ("Nature Made", "naturemade.com"), ("NOW Foods", "nowfoods.com"),
               ("Pure Encapsulations", "pureencapsulations.com"), ("Verdavia Labs", "verdavialabs-example.com")]


def _mock(m: dict, prompt: str) -> Reply:
    """Offline stand-in for tests and dry runs. Not real data."""
    rng = random.Random(prompt)
    picks = rng.sample(MOCK_BRANDS, 5)
    text = json.dumps([{"brand": b, "website": w, "sources": [f"https://example.com/review-{w}"]} for b, w in picks])
    return Reply(parse_brands(text), text, "", 60, 80)


PROVIDERS = {"anthropic": _anthropic, "openai": _openai, "perplexity": _perplexity, "mock": _mock}
KEYS = {"anthropic": "ANTHROPIC_API_KEY", "openai": "OPENAI_API_KEY", "perplexity": "PERPLEXITY_API_KEY"}


def load_models(path: Path, mock: bool = False) -> list[dict]:
    if mock:
        return [{"id": "mock", "provider": "mock", "label": "Mock model (offline)", "web_search": False,
                 "usd_per_m_input": 0, "usd_per_m_output": 0}]
    models = json.loads(path.read_text())["models"]
    return [m for m in models if m.get("enabled", True) and os.environ.get(KEYS[m["provider"]], "")]


def ask(model: dict, prompt: str) -> Reply:
    try:
        return PROVIDERS[model["provider"]](model, prompt)
    except Exception as e:  # one failed call should not kill the run; the error is logged by the caller
        return Reply(error=f"{type(e).__name__}: {e}"[:400])


def cost(model: dict, r: Reply) -> float:
    return ((r.input_tokens * model.get("usd_per_m_input", 0) + r.output_tokens * model.get("usd_per_m_output", 0)) / 1e6
            + r.searches * model.get("usd_per_search", 0))
