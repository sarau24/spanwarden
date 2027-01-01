# Origin and credits

SpanWarden grew out of a defender task (D28, "RAG knowledge base theft") in a
university course on AI security. The idea of combining a retrieval filter, a
hardened prompt and a 12-token output filter, the 0.60 leak threshold, and the
method names in `spanwarden/adapters/d28.py` come from that task.

The code in this repository was newly written for this project. The course files
(data set, attacker, baseline defence, evaluation scripts, recorded replies) belong
to their authors and are not included.

The code, tests and documentation were written with the help of an AI assistant
(Claude Opus 5.6, Anthropic). The sample corpus is invented.

There are no third-party runtime dependencies.
