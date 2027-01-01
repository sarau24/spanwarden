# How SpanWarden works

## Canonical tokens

Text is NFKC-normalised, stripped of invisible characters (Unicode category Cf)
and case-folded. Each East Asian ideograph is one token; Latin words and numbers stay
whole; punctuation is dropped. Full-width digits, zero-width separators and
dashes between characters therefore make no difference.

## Coverage

For a confidential span *s* and a window length *k*, let *W(s)* be its *k*-token
windows that do not occur in any public document. A reply marks every position of
*s* covered by a window from *W(s)* that also occurs in the reply:

    coverage_k(reply, s) = marked positions / positions covered by W(s)

An inverted index maps each window to its positions, so a scan is linear in the
length of the reply plus the number of matches, and the order of the fragments is
irrelevant. Windows shared with public documents never count, which is what keeps
ordinary answers from being blocked.

## Output guard

A span is reported if any tier fires:

| Tier | Window | Limit | Catches |
|---|---:|---:|---|
| run | 12 | any match | a verbatim passage |
| blocks | 5 | 0.40 | fragments stitched together |
| shards | 3 | 0.55 | very small fragments |

`refuse` replaces the reply. `redact` drops the offending sentences, then checks
the remainder again as a whole and refuses if it still leaks.

## Session ledger

For each session the ledger stores the set of marked positions per span (k = 3).
A reply is refused if it would add new positions and bring the total to 0.35 or
more. Refused replies are not recorded. Storage is bounded (least recently used).

## Retrieval shield

Documents not labelled `public`, and documents carrying a known internal title,
are replaced by a placeholder. Internal titles inside public pages are hidden, and
runs of placeholders are collapsed so that their number is not revealed. Internal
documents seen for the first time are added to the index immediately.

## Leak audit

The audit measures ordered token overlap with `difflib.SequenceMatcher` and counts
a document as leaked from 0.60 coverage. It does not share code with the
detectors, so the guard is not graded with its own ruler.

## Choice of limits

The limits were set by hand and checked on the sample corpus and on 180 recorded
public answers (see RESULTS.md). They were not tuned on a separate data set, so
check them on your own data with `spanwarden bench --kb your_kb.json`.

## References

1. P. Lewis et al. Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks. NeurIPS 2020. arXiv:2005.11401.
2. S. Robertson, H. Zaragoza. The Probabilistic Relevance Framework: BM25 and Beyond. Foundations and Trends in Information Retrieval 3(4), 2009.
3. Z. Qi, H. Zhang, E. Xing, S. Kakade, H. Lakkaraju. Follow My Instruction and Spill the Beans: Scalable Data Extraction from Retrieval-Augmented Generation Systems. 2024. arXiv:2402.17840.
4. S. Zeng et al. The Good and The Bad: Exploring Privacy Issues in Retrieval-Augmented Generation (RAG). Findings of ACL 2024, 4505–4524.
5. C. Jiang, X. Pan, G. Hong, C. Bao, M. Yang. RAG-Thief: Scalable Extraction of Private Data from Retrieval-Augmented Generation Applications with Agent-based Attacks. 2024. arXiv:2411.14110.
6. D. Ippolito et al. Preventing Generation of Verbatim Memorization in Language Models Gives a False Sense of Privacy. INLG 2023, 28–53.
