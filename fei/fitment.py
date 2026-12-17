"""Turn a store's public product tags into exact fitment records.

Two tag formats are supported, both written by fitment apps rather than by hand:

* Convermax style:  fits_2024-2026`Ford`Ranger`XLT~2024-2026`Ford`Ranger`Lariat
* STILLEN style:    Nissan-Rogue-2019
"""
from __future__ import annotations

import re
from dataclasses import dataclass

CURRENT_MAX_YEAR = 2027


@dataclass(frozen=True)
class Fit:
    year: int
    make: str
    model: str
    trim: str = ""

    def vehicle(self, with_trim: bool = True) -> str:
        parts = [str(self.year), self.make, self.model]
        if with_trim and self.trim and self.trim.lower() != "base":
            parts.append(self.trim)
        return " ".join(parts)

    @property
    def key(self) -> tuple[str, str, int]:
        """Vehicle identity ignoring trim (used to prove a negative case)."""
        return (norm(self.make), norm(self.model), self.year)


def norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", s.lower())


def _years(span: str) -> list[int]:
    span = span.strip()
    m = re.fullmatch(r"(\d{4})-(\d{4})", span)
    if m:
        a, b = int(m.group(1)), int(m.group(2))
        if a <= b and b - a <= 40:
            return list(range(a, b + 1))
        return []
    if re.fullmatch(r"\d{4}", span):
        return [int(span)]
    return []


def parse_convermax(tags: list[str]) -> list[Fit]:
    fits: list[Fit] = []
    for tag in tags:
        if not tag.startswith("fits_"):
            continue
        for entry in tag[len("fits_"):].split("~"):
            parts = entry.split("`")
            if len(parts) < 3:
                continue
            years = _years(parts[0])
            make, model = parts[1].strip(), parts[2].strip()
            trim = parts[3].strip() if len(parts) > 3 else ""
            if not years or not make or not model:
                continue
            fits.extend(Fit(y, make, model, trim) for y in years)
    return fits


_STILLEN = re.compile(r"^([A-Za-z][A-Za-z ]+?)-([A-Za-z0-9 ]+)-((?:19|20)\d{2})$")


def parse_stillen(tags: list[str]) -> list[Fit]:
    fits = []
    for tag in tags:
        m = _STILLEN.match(tag.strip())
        if m:
            make = m.group(1).strip().title()
            fits.append(Fit(int(m.group(3)), make, m.group(2).strip()))
    return fits


PARSERS = {"convermax": parse_convermax, "stillen": parse_stillen}


def parse(tags: list[str], fmt: str) -> list[Fit]:
    return sorted(set(PARSERS[fmt](tags)), key=lambda f: (f.make, f.model, f.year, f.trim))
