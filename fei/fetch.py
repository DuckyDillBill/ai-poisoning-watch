"""Polite reader for a store's public Shopify product feed."""
from __future__ import annotations

import json
import time
import urllib.request

USER_AGENT = "FitmentErrorIndex/1.0 (+https://github.com/DuckyDillBill/fitment-error-index)"


def fetch_products(domain: str, max_pages: int = 4, pause: float = 1.0) -> list[dict]:
    products: list[dict] = []
    for page in range(1, max_pages + 1):
        url = f"https://{domain}/products.json?limit=250&page={page}"
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(req, timeout=30) as resp:
            batch = json.load(resp).get("products", [])
        products.extend(batch)
        if len(batch) < 250:
            break
        time.sleep(pause)
    return products
