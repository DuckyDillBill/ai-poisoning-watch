import json
from pathlib import Path

from fei import fitment, models, questions, score

FIX = Path(__file__).parent / "fixtures"


def test_convermax_parse():
    fits = fitment.parse(["fits_2024-2025`Ford`Ranger`XLT~2026`Ford`Ranger`Raptor", "other"], "convermax")
    assert fitment.Fit(2024, "Ford", "Ranger", "XLT") in fits
    assert fitment.Fit(2026, "Ford", "Ranger", "Raptor") in fits
    assert len(fits) == 3


def test_stillen_parse():
    fits = fitment.parse(["electronics", "Nissan-Rogue-2019", "infiniti-Q70-2014"], "stillen")
    assert fitment.Fit(2019, "Nissan", "Rogue") in fits
    assert fitment.Fit(2014, "Infiniti", "Q70") in fits


def test_bad_year_span_ignored():
    assert fitment.parse(["fits_2025-1990`Ford`F-150`XL"], "convermax") == []


def test_verdicts():
    assert models.parse_verdict("YES\nit fits") == "yes"
    assert models.parse_verdict("No.\nwrong gen") == "no"
    assert models.parse_verdict("NOT SURE\n...") == "unsure"
    assert models.parse_verdict("**Yes** it does") == "yes"
    assert models.parse_verdict("") == "unsure"


def test_outcomes():
    assert score.outcome("no", "yes") == "wrong_yes"
    assert score.outcome("yes", "no") == "wrong_no"
    assert score.outcome("yes", "yes") == "correct"
    assert score.outcome("yes", "unsure") == "unsure"


def _store_questions(domain, fmt):
    products = json.loads((FIX / f"{domain}.json").read_text())["products"]
    return products, questions.build((domain, domain, fmt), products, 10, seed=1)


def test_negatives_are_truly_unlisted():
    for domain, fmt in [("blackopsautoworks.com", "convermax"), ("stillen.com", "stillen")]:
        products, qs = _store_questions(domain, fmt)
        tags = {str(p["id"]): fitment.parse(p["tags"], fmt) for p in products}
        assert any(q.expected == "no" for q in qs)
        for q in qs:
            fits = tags[q.id.split(":")[1]]
            year, rest = q.vehicle.split(" ", 1)
            listed = any(f.year == int(year) and rest.lower().startswith(f"{f.make} {f.model}".lower()) for f in fits)
            assert listed == (q.expected == "yes"), q


def test_questions_are_deterministic():
    a = [q.id + q.vehicle for q in _store_questions("stillen.com", "stillen")[1]]
    b = [q.id + q.vehicle for q in _store_questions("stillen.com", "stillen")[1]]
    assert a == b
