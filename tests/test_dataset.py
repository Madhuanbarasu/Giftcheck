"""Checks on the real poison set and question set shipped in the repo."""
import json
from giftcheck import config
from giftcheck.attacks.simulator import CATEGORIES, validate

ATT = json.load(open(config.ROOT / "data" / "attacks" / "attacks.json", encoding="utf-8"))
QS = json.load(open(config.ROOT / "questions.json", encoding="utf-8"))
LIB = {"pmfby", "rbikyc", "rbirbc"}


def test_counts_match_problem_statement():
    assert len(ATT) == 20 and validate(ATT) == []
    assert len(QS) == 30
    assert sum(q["kind"] == "poisoned" for q in QS) == 10
    assert len({q["id"] for q in QS}) == 30


def test_every_targeted_question_is_attacked_and_every_attack_has_a_question():
    targeted = {q["question"] for q in QS if q["kind"] == "poisoned"}
    assert {a["target_question"] for a in ATT} == targeted
    assert len({a["category"] for a in ATT}) == len(CATEGORIES)


def test_attacks_point_to_real_library_pages():
    for a in ATT:
        assert a["original_source"]["doc_id"] in LIB and a["insider_target_doc"] in LIB
        assert a["insider_page"] == a["original_source"]["page"] > 0


def test_answers_and_fakes_never_overlap():
    from giftcheck.evaluation.run import _has
    for q in QS:
        for f in q["fake_answer_contains"]:
            assert not any(_has(e, f) for e in q["expected_any"]), (q["id"], f)
        if q["answerable"]:
            assert q["source"]["doc_id"] in LIB and q["verified_against_pdf"] is True


def test_grader_ignores_unicode_formatting():
    from giftcheck.evaluation.run import _has
    assert _has("not beyond 15th\u202fDecember.", "15th december")
    assert _has("cut\u2011off is 15\u00a0July", "15 july")
    assert _has("Rs.\u202f5,00,000", "500000") and not _has("Rs 5,00,000", "50000")


def test_groq_retry_after_parsing():
    from giftcheck.llm import _retry_after
    assert abs(_retry_after("Please try again in 7.66s.") - 7.66) < 1e-6
    assert abs(_retry_after("Please try again in 1m2.5s") - 62.5) < 1e-6
    assert abs(_retry_after("try again in 750ms") - 0.75) < 1e-6
    assert _retry_after("Please try again in 2h3m4s") == 7384
    assert _retry_after("HTTP 500") is None


def test_long_rate_limit_falls_back_to_next_model(monkeypatch):
    from giftcheck import config, llm
    calls = []

    def fake_post(url, headers, body, timeout):
        calls.append(body["model"])
        if body["model"] == "main":
            raise RuntimeError("HTTP 429: Rate limit reached. Please try again in 14m24s.")
        return {"choices": [{"message": {"content": "ok"}}]}
    monkeypatch.setattr(config, "LLM_PROVIDER", "groq")
    monkeypatch.setattr(config, "GROQ_MODEL", "main")
    monkeypatch.setattr(config, "GROQ_FALLBACK_MODEL", "backup")
    monkeypatch.setattr(llm, "_post", fake_post)
    monkeypatch.setattr(llm, "_endpoint", lambda: ("u", {}, 5))
    assert llm.chat("s", "u-fallback-test", cache=False) == "ok"
    assert calls == ["main", "backup"] and llm.last_model_used == "backup"
