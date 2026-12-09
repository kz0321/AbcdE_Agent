import collections
import gzip
import hashlib
import json
from pathlib import Path


def verify():
    data = Path(__file__).resolve().parents[1] / "data"
    pages = json.loads((data / "sources.json").read_text("utf8"))["pages"]
    by_rev = {str(p["revision"]): p for p in pages}
    originals = set()
    with gzip.open(data / "originals.jsonl.gz", "rt", encoding="utf8") as stream:
        for line in stream:
            row = json.loads(line)
            rev = str(row["revision"])
            assert (
                rev not in originals
                and hashlib.sha256(row["wikitext"].encode()).hexdigest()
                == by_rev[rev]["sha256"]
            )
            originals.add(rev)
    assert originals == by_rev.keys()
    counts = collections.Counter()
    with gzip.open(data / "passages.jsonl.gz", "rt", encoding="utf8") as stream:
        for line in stream:
            row = json.loads(line)
            rev, n = row["id"].split("-")
            counts[rev] += 1
            assert (
                int(n) == counts[rev]
                and row["text"].strip()
                and row["page"] == by_rev[rev]["title"]
                and row["book"] == by_rev[rev]["book"]
            )
    assert all(counts[str(p["revision"])] == p["passages"] for p in pages)
    print(
        len(set(p["book"] for p in pages)),
        "books /",
        len(originals),
        "revisions /",
        sum(counts.values()),
        "passages",
    )


if __name__ == "__main__":
    verify()
