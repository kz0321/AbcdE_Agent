"""Check live core retrieval against the previous BGE experiment (no provider calls)."""

import json
import re
from abcde.library import ROOT, Library, norm


def main():
    lib = Library()
    baseline = json.loads((ROOT / "evaluation/symptom-results.json").read_text("utf8"))
    hit5 = 0
    exact5 = 0
    for case in baseline["runs"]:
        rows = lib.search(case["question"], limit=5)
        hit5 += any(re.search(case["markers"], norm(r["text"])) for r in rows)
        exact5 += [r["id"] for r in rows] == case["methods"]["BM25+BGE"]["top5"]
    print(
        json.dumps(
            {
                **lib.encoder.info,
                "queries": len(baseline["runs"]),
                "hit5": hit5,
                "identical_top5": exact5,
            },
            ensure_ascii=False,
        )
    )
    if hit5 != baseline["metrics"]["BM25+BGE"]["hit5"]:
        raise SystemExit("Core Hit@5 differs from the recorded experiment")


if __name__ == "__main__":
    main()
