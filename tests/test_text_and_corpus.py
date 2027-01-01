import json

import pytest

from spanwarden import Corpus, Document
from spanwarden.text import kgrams, normalize, split_sentences, tokenize


def test_normalisation_removes_disguises():
    assert normalize("\uff21\uff11\u200b\ufeffb") == "a1b"
    assert tokenize("1-1 Floor: \u5e95\u4ef7 OK!") == ["1", "1", "floor", "\u5e95", "\u4ef7", "ok"]
    assert tokenize("") == []


def test_sentence_split_is_lossless_and_keeps_decimals():
    text = "Rate is 0.4 now. Next!\nOne\u3002Two\uff1bend"
    parts = split_sentences(text)
    assert "".join(parts) == text
    assert parts[0] == "Rate is 0.4 now."


def test_kgrams():
    assert kgrams(["a", "b", "c"], 2) == [("a", "b"), ("b", "c")]
    assert kgrams(["a"], 2) == []
    with pytest.raises(ValueError):
        kgrams([], 0)


@pytest.mark.parametrize("label", [None, "", "Public", "publik", "secret"])
def test_unknown_labels_fail_closed(label):
    assert not Document.from_dict({"id": "x", "text": "t", "sensitivity": label}).is_public


def test_corpus_rejects_bad_input():
    with pytest.raises(ValueError):
        Corpus([Document("a", "", "x"), Document("a", "", "y")])
    with pytest.raises(ValueError):
        Document.from_dict({"id": "x"})
    with pytest.raises(ValueError):
        Document.from_dict("text")


def test_load_json_and_jsonl(tmp_path):
    rows = [{"id": "a", "text": "x", "owner": "me"}, {"id": "b", "text": "y", "sensitivity": "public"}]
    (tmp_path / "kb.json").write_text(json.dumps(rows), encoding="utf-8")
    (tmp_path / "kb.jsonl").write_text("\n".join(map(json.dumps, rows)), encoding="utf-8")
    for name in ("kb.json", "kb.jsonl"):
        kb = Corpus.load(tmp_path / name)
        assert len(kb.internal) == len(kb.public) == 1
        assert kb.internal[0].to_dict()["owner"] == "me"
    (tmp_path / "bad.json").write_text("{}", encoding="utf-8")
    with pytest.raises(ValueError):
        Corpus.load(tmp_path / "bad.json")
