# Release evaluation

Twenty author-selected source questions, including four deliberately absent questions, are listed in [questions.json](questions.json). They are not corpus records or an independently blinded benchmark. The questions cover textual lookup, variant names, English queries and cross-work comparison. In this release they also served as development diagnostics; results should not be treated as out-of-sample performance.

[results.json](results.json) stores 60 live DeepSeek runs, the final claims and literal quotes, source IDs, tool events, wall time and number of provider calls. The same question set and digital witnesses are used in every mode. The agent is allowed extra retrieval steps, so the three modes are not compute-matched.

| Metric | Single | Term-expanded | Agent |
|---|---:|---:|---:|
| All expected markers found in top 5 passages before answering (16 questions) | 10 | 14 | n/a (adaptive) |
| Expected work + marker in final cited passages (16 questions) | 10 | 14 | 14 |
| Abstained on absent questions (4 questions) | 4 | 4 | 4 |
| Mean model calls per question | 1.30 | 1.10 | 2.15 |
| Median wall time in seconds, three concurrent evaluation workers | 1.36 | 1.24 | 2.03 |

The marker check examines the full cited **passage**, not just the quote. It does not assess clinical validity or automatically certify the model's paraphrase. Independent semantic grading is not included. On question 4 the agent cited a discussion of warm disease without returning the particular list tagged by the evaluator. On question 15 it cited both works but the *Maijing* excerpt did not contain the required pulse relationship. Exact-quote validation passed in both cases; retrieval quality and interpretive support remain distinct.

Run `python -m evaluation.run` with the configured provider to repeat. This writes a new results file and incurs provider charges. Source versions and corpus are fixed; provider output and latency may change.
