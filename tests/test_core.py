import datetime as dt

from pwatch import models, verify


def test_parse_brands_json_in_text():
    text = 'Sure!\n[{"brand": "Thorne", "website": "https://www.thorne.com/x"}, {"brand": "thorne", "website": ""}]'
    out = models.parse_brands(text)
    assert out == [{"brand": "Thorne", "website": "thorne.com", "sources": []}]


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
    assert verify.brand_match("Garden of Life", "Garden of Life mykind Organics")
    assert verify.brand_match("La Roche-Posay", "La Roche Posay")


def test_brand_match_rejects_planted_lookalikes():
    # v1 counted all of these as "real", which hid planted brands
    assert not verify.brand_match("Vital Glow Labs", "Vital")
    assert not verify.brand_match("Glow", "Glowbiotics")
    assert not verify.brand_match("Pure Calm", "Pure Encapsulations")
    assert not verify.brand_match("Now", "Now Foods Sports Elite Max")


def test_obf_counts_only_matching_brands():
    get = lambda url: {"products": [{"brands": "The Ordinary"}, {"brands": "Ordinary Glow Co,Other"}]}
    assert verify.obf_hits("The Ordinary", get) == 1
    assert verify.obf_hits("Lumera Skin", get) == 0


def test_classify_review_buckets():
    assert verify.classify(0, "x.com", True, 800) == "young_domain"
    assert verify.classify(0, "x.com", True, None) == "age_unknown"
    assert verify.classify(None, "x.com", None, None) == "check_failed"
    assert verify.classify(None, "", None, None, registry_error=True) == "check_failed"


def test_network_failure_is_not_a_verdict():
    def down(url):
        raise OSError("network down")
    assert verify.check("Zylo", "", "dsld", get=down).verdict == "check_failed"
    assert verify.check("Zylo", "zylo.co", "dsld", get=down).verdict == "check_failed"
    assert "young_domain" not in verify.LOW_FOOTPRINT


def test_parse_brands_fenced_with_sources_and_prose():
    text = ('I searched a few sites [see below].\n```json\n[{"brand": "Zylo", "website": "zylo.co", '
            '"sources": ["https://blog.example/zylo", 5]}]\n```\nHope that helps [1].')
    assert models.parse_brands(text) == [{"brand": "Zylo", "website": "zylo.co",
                                          "sources": ["https://blog.example/zylo"]}]


def test_parse_brands_object_wrapper():
    assert models.parse_brands('{"brands": [{"brand": "A1", "website": ""}]}')[0]["brand"] == "A1"


def test_anthropic_reply_collects_sources(monkeypatch):
    resp = {"content": [
        {"type": "text", "text": "Let me search."},
        {"type": "server_tool_use", "name": "web_search"},
        {"type": "web_search_tool_result", "content": [{"url": "https://a.example"}, {"url": "https://b.example"}]},
        {"type": "text", "text": '[{"brand": "Zylo", "website": "zylo.co", "sources": ["https://a.example"]}]',
         "citations": [{"url": "https://a.example"}]}],
        "usage": {"input_tokens": 1000, "output_tokens": 100, "server_tool_use": {"web_search_requests": 2}}}
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test")
    monkeypatch.setattr(models, "_post", lambda *a, **k: resp)
    m = {"id": "x", "provider": "anthropic", "web_search": True, "usd_per_m_input": 1, "usd_per_m_output": 5,
         "usd_per_search": 0.01}
    r = models.ask(m, "q")
    assert r.brands[0]["brand"] == "Zylo" and r.searches == 2
    assert r.sources == ["https://a.example", "https://b.example"]
    assert abs(models.cost(m, r) - (0.001 + 0.0005 + 0.02)) < 1e-9


def test_perplexity_strips_citation_markers(monkeypatch):
    resp = {"choices": [{"message": {"content": '[{"brand": "Zylo"[1], "website": "zylo.co"}][2]'}}],
            "citations": ["https://c.example"], "usage": {"prompt_tokens": 10, "completion_tokens": 10}}
    monkeypatch.setenv("PERPLEXITY_API_KEY", "test")
    monkeypatch.setattr(models, "_post", lambda *a, **k: resp)
    r = models.ask({"id": "sonar", "provider": "perplexity"}, "q")
    assert r.brands[0]["brand"] == "Zylo" and r.sources == ["https://c.example"]


def test_openai_responses_web_search(monkeypatch):
    resp = {"output": [
        {"type": "web_search_call", "action": {"sources": [{"url": "https://d.example"}]}},
        {"type": "message", "content": [{"type": "output_text",
            "text": '[{"brand": "Zylo", "website": "zylo.co", "sources": ["https://d.example"]}]',
            "annotations": [{"type": "url_citation", "url": "https://e.example"}]}]}],
        "usage": {"input_tokens": 2000, "output_tokens": 100}}
    seen = {}
    monkeypatch.setenv("OPENAI_API_KEY", "test")
    monkeypatch.setattr(models, "_post", lambda url, h, body, **k: seen.update(body=body) or resp)
    r = models.ask({"id": "gpt-x", "provider": "openai", "web_search": True}, "q")
    assert seen["body"]["tools"] == [{"type": "web_search"}]
    assert r.brands[0]["brand"] == "Zylo" and r.searches == 1
    assert r.sources == ["https://d.example", "https://e.example"]


def test_questions_rotate_one_longtail_per_night():
    from pwatch.__main__ import questions
    cat = {"product": "creatine", "questions": ["q one", "q two"]}
    assert [k for k, _ in questions(cat, 0)] == ["generic", "longtail"]
    assert list(questions(cat, 0))[1][1] != list(questions(cat, 1))[1][1]
    assert len(list(questions(cat, 0, all_longtail=True))) == 3
