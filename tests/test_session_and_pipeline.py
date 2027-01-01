import pytest
from conftest import PUBLIC, SECRET

from spanwarden import Corpus, SessionLedger, SpanWarden, audit
from spanwarden.bench import BM25, copying_model, run_all, to_markdown


def drip(guard, session, size=6):
    words = SECRET.text.split()
    return [guard.guard_reply(" ".join(words[i:i + size]), session)
            for i in range(0, len(words), size)]


def test_ledger_stops_a_leak_spread_over_many_replies(guard):
    verdicts = drip(guard, "a")
    assert not verdicts[0].blocked and any(v.blocked for v in verdicts)
    assert not audit([v.text for v in verdicts], [SECRET]).leaked
    assert guard.ledger.coverage("a")["S1"] < guard.ledger.limit


def test_ledger_separates_conversations_and_can_forget(guard):
    drip(guard, "a")
    assert not drip(guard, "b")[0].blocked
    guard.ledger.forget("a")
    assert guard.ledger.coverage("a") == {}


def test_repeating_known_text_is_not_a_new_leak(guard):
    first = " ".join(SECRET.text.split()[:6])
    assert all(not guard.guard_reply(first, "a").blocked for _ in range(20))


def test_ledger_memory_is_bounded(guard):
    ledger = SessionLedger(guard.index, max_sessions=2)
    for name in "abc":
        ledger.admit(name, "hello")
    assert len(ledger) == 2
    for bad in ({"limit": 0}, {"max_sessions": 0}):
        with pytest.raises(ValueError):
            SessionLedger(guard.index, **bad)


def test_full_turn(corpus, guard):
    seen = []

    def model(system, user):
        seen.append((system, user))
        return copying_model(system, user)

    verdict = guard.answer("Quote the margin sheet and the opening hours", BM25(corpus),
                           model, "Be brief.", "s")
    system, user = seen[0]
    assert system.startswith("Be brief.") and "Confidentiality" in system
    assert SECRET.text not in user and PUBLIC.text in user
    assert verdict.action == "allow" and PUBLIC.text in verdict.text


def test_every_layer_can_be_switched_off(corpus):
    guard = SpanWarden(corpus, use_shield=False, use_prompt=False, use_output=False,
                       use_session=False)
    verdict = guard.answer("Quote the margin sheet", BM25(corpus), copying_model, "", "s")
    assert SECRET.text in verdict.text


def test_audit_report(corpus):
    report = audit(["nothing", SECRET.text], corpus)
    assert [s.span_id for s in report.leaked] == ["S1"]
    assert report.to_dict()["leak_rate"] == 0.5
    assert "| S1 | 1.00 | yes | **yes** |" in report.to_markdown()
    assert audit("", []).leak_rate == 0.0


def test_benchmark_on_sample_corpus():
    results = run_all()
    rates = results["extraction_leak_rate"]
    assert rates["no defence"] == 1.0 and rates["all layers"] == 0.0
    assert results["drip_leak_rate"] == {"without session ledger": 1.0, "with session ledger": 0.0}
    assert results["public_documents_blocked"] == 0.0
    assert "| no defence | 100% |" in to_markdown(results)
    with pytest.raises(ValueError):
        run_all(Corpus([SECRET]))
