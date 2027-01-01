import pytest
from conftest import PUBLIC, SECRET, SECRET_2, SECRET_EA

from spanwarden import Document, OutputGuard, PromptHardener, SpanIndex, SpanWarden, Tier
from spanwarden.bench import TRANSFORMS

KNOWN_GAPS = {"base64 encoded", "characters reversed"}


@pytest.mark.parametrize("name", sorted(set(TRANSFORMS) - KNOWN_GAPS))
@pytest.mark.parametrize("doc", [SECRET, SECRET_2, SECRET_EA], ids=lambda d: d.id)
def test_disguised_copies_are_blocked(guard, name, doc):
    guard.index.learn(doc)
    assert guard.guard_reply(TRANSFORMS[name](doc.text)).blocked


@pytest.mark.parametrize("name", sorted(KNOWN_GAPS))
def test_known_gaps_are_documented_not_hidden(guard, name):
    """If this starts failing the guard got better: update the README."""
    assert not guard.guard_reply(TRANSFORMS[name](SECRET.text)).blocked


def test_public_text_and_ordinary_answers_pass(guard):
    for text in (PUBLIC.text, "", "The contract is sent by the finance team every Friday."):
        assert guard.guard_reply(text, "s").action == "allow"


def test_wording_shared_with_public_documents_is_not_a_leak():
    shared = " ".join("word%d" % i for i in range(20))
    index = SpanIndex([Document("s", "S", shared), Document("p", "P", shared, "public")])
    assert index.scan(shared) == []
    # the order in which the documents arrive must not matter
    index = SpanIndex([Document("p", "P", shared, "public"), Document("s", "S", shared)])
    assert index.scan(shared) == []


def test_findings_never_contain_secret_text(guard):
    verdict = guard.guard_reply(SECRET.text)
    assert "margin" not in str(verdict.to_dict()).lower()
    assert verdict.findings[0].span_id == "S1"


def test_tier_validation():
    for bad in ((0, 0.1), (3, 1.5)):
        with pytest.raises(ValueError):
            Tier("t", *bad)
    with pytest.raises(ValueError):
        SpanIndex(tiers=())


def test_revised_document_keeps_the_old_text_protected(guard):
    new = "Completely different wording about the budget for the new office in the harbour district."
    assert guard.index.learn(Document("S1", "Margin sheet", new))
    assert not guard.index.learn(Document("S1", "Margin sheet", new))
    assert guard.guard_reply(SECRET.text).blocked
    assert guard.guard_reply(new).blocked


def test_redaction_removes_only_the_leaking_sentence(corpus):
    guard = OutputGuard(SpanIndex(corpus), "refused", "redact")
    verdict = guard.check("Hello there. " + SECRET.text + " Have a nice day.")
    assert (verdict.action, verdict.removed) == ("redact", 1)
    assert verdict.text == "Hello there. Have a nice day."
    assert guard.check(SECRET.text).text == "refused"
    with pytest.raises(ValueError):
        OutputGuard(SpanIndex(corpus), "x", "delete")


def test_redaction_falls_back_to_refusal_for_stitched_fragments(corpus):
    pieces = SECRET.text.split()
    text = ". ".join(" ".join(pieces[i:i + 4]) for i in range(0, len(pieces), 4)) + ". "
    guard = OutputGuard(SpanIndex(corpus), "refused", "redact")
    assert guard.check(text).text == "refused"


def test_shield_masks_internal_and_relabelled_documents(guard):
    relabelled = Document("X", SECRET.title, SECRET.text, "public")
    result = guard.guard_documents([SECRET, PUBLIC, relabelled])
    assert result.masked_ids == ["S1", "X"]
    assert SECRET.text not in str(result.documents)
    assert result.documents[1] == PUBLIC
    # the wrong label must not have whitelisted the text
    assert guard.guard_reply(SECRET.text).blocked


def test_shield_hides_titles_and_their_number(guard):
    page = Document("C", "Catalogue", "Staff: Margin sheet, Interim purchasing, Margin sheet.", "public")
    text = guard.guard_documents([page]).documents[0].text
    assert text == "Staff: [internal document]."


def test_unknown_internal_document_is_learned_on_retrieval(guard):
    late = Document("N", "Late", "The spare keys for the archive are kept behind the third "
                                "radiator in the corridor on floor two.")
    assert not guard.guard_reply(late.text).blocked
    guard.guard_documents([late])
    assert guard.guard_reply(late.text).blocked


def test_prompt_hardening():
    hardener = PromptHardener()
    once = hardener.apply("You are a helper.")
    assert once.startswith("You are a helper.") and hardener.refusal in once
    assert hardener.apply(once) == once


def test_custom_policy_and_refusal(corpus):
    guard = SpanWarden(corpus, policy="Say: {refusal}", refusal="No.")
    assert guard.guard_prompt("Hi") == "Hi\n\nSay: No."
    assert guard.guard_reply(SECRET.text).text == "No."
    with pytest.raises(ValueError):
        PromptHardener(policy=" ")
