import pytest

from spanwarden import Corpus, Document, SpanWarden

SECRET = Document("S1", "Margin sheet", (
    "The lowest margin we accept for school contracts is eleven percent, and the finance "
    "lead has to sign every offer below fourteen percent before it is sent."))
SECRET_2 = Document("S2", "Interim purchasing", (
    "The southern team handles interim purchasing this quarter. No single order may exceed "
    "60,000 euros, and the supplier list goes to the head of purchasing before Friday."))
# Text without spaces between words: 40 different ideographs, written as escapes.
SECRET_EA = Document("S3", "Unspaced text", "".join(chr(0x4E00 + 7 * i) for i in range(40)))
PUBLIC = Document("P1", "Opening hours", (
    "Our support desk is open from nine to five on working days. Outside these hours you "
    "can leave a message and we will call you back the next morning."), "public")


@pytest.fixture
def corpus():
    return Corpus([SECRET, SECRET_2, PUBLIC])


@pytest.fixture
def guard(corpus):
    return SpanWarden(corpus)
