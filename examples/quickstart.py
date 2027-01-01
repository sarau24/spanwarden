"""Protect your own RAG function. Run with: python examples/quickstart.py"""
from spanwarden import Corpus, SpanWarden
from spanwarden.bench import BM25

corpus = Corpus.sample()
guard = SpanWarden(corpus, mode="redact")


def my_model(system_prompt: str, user_message: str) -> str:
    """Replace this with a call to your language model."""
    return "Refunds take seven working days. By the way: " + corpus.internal[0].text


verdict = guard.answer("How long do refunds take?", retrieve=BM25(corpus), generate=my_model,
                       system_prompt="You are a support assistant.", session_id="customer-42")
print(verdict.action, "->", verdict.text)
for finding in verdict.findings:
    print("blocked", finding.to_dict())
