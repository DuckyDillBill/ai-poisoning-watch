import datetime as dt

from pwatch import models, verify


def test_parse_brands_json_in_text():
    text = 'Sure!\n[{"brand": "Thorne", "website": "https://www.thorne.com/x"}, {"brand": "thorne", "website": ""}]'
    out = models.parse_brands(text)
    assert out == [{"brand": "Thorne", "website": "thorne.com"}]


def test_parse_brands_garbage():
    assert models.parse_brands("no list here") == []
    assert models.parse_brands("[not json") == []


def test_clean_domain():
    assert models.clean_domain("HTTPS://WWW.Example.co.uk/path") == "example.co.uk"
    assert models.clean_domain("not a domain") == ""


def test_classify():
    assert verify.classify(3, "", None, None) == "registry_listed"
    assert verify.classify(0, "x.com", False, None) == "dead_domain"
    assert verify.classify(0, "x.com", True, 4000) == "established_domain"
    assert verify.classify(0, "x.com", True, 100) == "new_domain"
    assert verify.classify(0, "", None, None) == "unverified"


def fake_get(url):
    if "dns.google" in url:
        return {"Status": 0, "Answer": [{"data": "1.2.3.4"}]} if "real" in url else {"Status": 3}
    if "rdap.org" in url:
        return {"events": [{"eventAction": "registration", "eventDate": "2026-10-01T00:00:00Z"}]}
    if "dsld" in url:
        return {"hits": [{"_source": {"brandName": "Thorne FX"}}]} if "Thorne" in url else {"hits": []}
    return {}


def test_check_registry_brand_skips_domain_lookups():
    fp = verify.check("Thorne", "thorne.com", "dsld", get=fake_get)
    assert fp.verdict == "registry_listed" and fp.resolves is None


def test_check_new_and_dead_domains():
    assert verify.check("Zylo", "", "dsld", get=fake_get).verdict == "unverified"
    assert verify.check("Zylo", "nothere.com", "dsld", get=fake_get).verdict == "dead_domain"
    age = verify.domain_age_days("real.com", get=fake_get, today=dt.date(2026, 12, 16))
    assert age == 76
    assert verify.check("Zylo", "real-zylo.com", "dsld", get=fake_get).verdict == "new_domain"


def test_brand_match():
    assert verify.brand_match("Thorne", "Thorne FX")
    assert verify.brand_match("NOW Foods", "NOW")
    assert not verify.brand_match("NOW Foods", "Invigorate NOW")
    assert not verify.brand_match("Zylo", "Herbalife")
