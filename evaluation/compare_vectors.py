"""Run python -m evaluation.compare_vectors --model /local/bge-small-zh-v1.5"""

import argparse
import csv
import hashlib
import json
import re
import time
from pathlib import Path

import numpy as np
import torch
from sklearn.preprocessing import normalize
from transformers import AutoModel, AutoTokenizer

from abcde.library import ROOT, Library, fts_query, norm, tokens

EVAL = ROOT / "evaluation"
PREFIX = "为这个句子生成表示以用于检索相关文章："


def main():
    p = argparse.ArgumentParser(__doc__)
    p.add_argument("--model", required=True)
    p.add_argument("--out", type=Path, default=EVAL / "symptom-results.json")
    args = p.parse_args()
    torch.set_num_threads(6)
    lib = Library(benchmark_lsa=True)
    tokenizer = AutoTokenizer.from_pretrained(args.model, local_files_only=True)
    device = "cuda" if torch.cuda.is_available() else "cpu"
    model = (
        AutoModel.from_pretrained(args.model, local_files_only=True).to(device).eval()
    )
    docs = [norm(r["book"] + " " + r["section"] + " " + r["text"]) for r in lib.rows]
    bodies = [norm(r["text"]) for r in lib.rows]

    @torch.inference_mode()
    def encode(texts):
        order = sorted(range(len(texts)), key=lambda i: len(texts[i]))
        out = np.zeros((len(texts), model.config.hidden_size), dtype="float32")
        for start in range(0, len(order), 24):
            idx = order[start : start + 24]
            inputs = tokenizer(
                [texts[i] for i in idx],
                padding=True,
                truncation=True,
                max_length=512,
                return_tensors="pt",
            ).to(device)
            vec = model(**inputs).last_hidden_state[:, 0]
            out[idx] = torch.nn.functional.normalize(vec, dim=1).cpu().numpy()
            if len(texts) > 1000 and start % 960 == 0:
                print("Encoded", start, "/", len(texts), flush=True)
        return out

    t = time.perf_counter()
    bge = encode(docs)
    build = time.perf_counter() - t
    cases = list(
        csv.DictReader(
            (EVAL / "symptoms.tsv").open(encoding="utf-8-sig"), delimiter="\t"
        )
    )
    bv = encode([PREFIX + norm(c["question"]) for c in cases])
    runs = []

    def top(scores):
        return [
            int(i) for i in np.argsort(-scores, kind="stable")[:160] if scores[i] > 0
        ]

    def fuse(a, b):
        scores = np.zeros(len(docs))
        for ranking in (a, b):
            for rank, i in enumerate(ranking):
                scores[i] += 1 / (61 + rank)
        return top(scores)

    for case, b in zip(cases, bv):
        q = norm(case["question"])
        lex = [
            i - 1
            for (i,) in lib.db.execute(
                "select rowid from idx where idx match ? order by rank limit 160",
                (fts_query(tokens(q)[:100]),),
            )
        ]
        lsa = top(
            lib.vectors
            @ normalize(lib.vectorizer.transform([q]) @ lib.components.T).ravel()
        )
        dense = top(bge @ b)
        relevant = {i for i, s in enumerate(bodies) if re.search(case["markers"], s)}
        assert relevant
        ranks = {
            "BM25": lex,
            "LSA": lsa,
            "BGE": dense,
            "BM25+LSA": fuse(lex, lsa),
            "BM25+BGE": fuse(lex, dense),
        }
        runs.append(
            {
                **case,
                "reference_passages": len(relevant),
                "methods": {
                    name: {
                        "first_hit_at_10": next(
                            (k for k, i in enumerate(rank[:10], 1) if i in relevant),
                            None,
                        ),
                        "top5": [lib.rows[i]["id"] for i in rank[:5]],
                    }
                    for name, rank in ranks.items()
                },
            }
        )
    metrics = {}
    for name in runs[0]["methods"]:
        rr = [c["methods"][name]["first_hit_at_10"] or 999 for c in runs]
        metrics[name] = {
            "hit1": sum(r == 1 for r in rr),
            "hit5": sum(r <= 5 for r in rr),
            "mrr10": round(sum(1 / r for r in rr if r <= 10) / len(rr), 4),
        }
    result = {
        "model": "BAAI/bge-small-zh-v1.5",
        "model_sha256": hashlib.sha256(
            (Path(args.model) / "model.safetensors").read_bytes()
        ).hexdigest(),
        "documents": len(docs),
        "queries": len(cases),
        "device": device,
        "bge_build_seconds": round(build, 2),
        "metrics": metrics,
        "runs": runs,
    }
    args.out.write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf8"
    )
    print(metrics)


if __name__ == "__main__":
    main()
