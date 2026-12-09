"""Run A/B/C on identical corpus and questions. No fixtures or synthetic model output."""

import json
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from abcde.agent import research
from abcde.library import Library, norm

BASE = Path(__file__).resolve().parent
QUESTIONS = json.loads((BASE / "questions.json").read_text("utf8"))


def main():
    lib = Library()

    def one(pair):
        q, mode = pair
        events = []
        start = time.monotonic()
        result = research(
            lib, q["question"], events.append, threading.Event(), mode=mode
        )
        texts = [
            (c["evidence"]["book"], c["evidence"]["text"])
            for c in result.get("claims", [])
        ]
        gold = q["markers"]
        passed = (
            all(
                any(book == b and marker in text for book, text in texts)
                for b, marker in gold
            )
            if gold
            else result["status"] == "abstained"
        )
        return {
            "id": q["id"],
            "kind": q["kind"],
            "mode": mode,
            "status": result["status"],
            "expected_source_match": passed,
            "model_calls": sum(e["tool"] == "model" for e in events),
            "seconds": round(time.monotonic() - start, 2),
            "claims": [
                {"claim": c["claim"], "id": c["evidence"]["id"], "quote": c["quote"]}
                for c in result.get("claims", [])
            ],
            "message": result.get("message"),
            "tools": events,
        }

    rows = []
    with ThreadPoolExecutor(max_workers=3) as pool:
        for row in pool.map(
            one, [(q, m) for q in QUESTIONS for m in ("single", "expanded", "agent")]
        ):
            rows.append(row)
            print(row["id"], row["mode"], row["status"], flush=True)
    meta = {"model": os.getenv("DEEPSEEK_MODEL", "deepseek-flash"), "rows": rows}
    for mode in ("single", "expanded", "agent"):
        counts = []
        for q in QUESTIONS:
            if not q["markers"]:
                continue
            names = [b for b in lib.books if norm(b) in norm(q["question"])]
            hits = lib.search(
                q["question"],
                5,
                expand=mode == "expanded",
                book=names[0] if len(names) == 1 else None,
            )
            counts.append(
                all(
                    any(r["book"] == b and substr in r["text"] for r in hits)
                    for b, substr in q["markers"]
                )
            )
        if mode != "agent":
            meta[mode + "_retrieval_all_markers_at_5"] = sum(counts)
    (BASE / "results.json").write_text(
        json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf8"
    )


if __name__ == "__main__":
    main()
