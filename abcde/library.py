import gzip
import hashlib
import json
import math
import os
import re
import sqlite3
import threading
from pathlib import Path

import numpy as np
from opencc import OpenCC
from sklearn.decomposition import TruncatedSVD
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.preprocessing import normalize
from threadpoolctl import threadpool_limits

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
CACHE = Path(os.environ.get("ABCDE_HOME", ROOT / ".abcd"))
CONVERT = OpenCC("t2s")
WORDS = re.compile(r"[\u3400-\u9fff]+|[a-z0-9]+")
STOP = {
    "什么",
    "哪些",
    "哪一",
    "里面",
    "如何",
    "记载",
    "原文",
    "指出",
    "提到",
    "请问",
    "中的",
    "怎么",
    "关于",
    "出处",
    "文献",
    "引用",
}


def norm(text):
    return CONVERT.convert(text).lower()


def tokens(text):
    output = []
    for word in WORDS.findall(text):
        if word.isascii() or len(word) == 1:
            output.append(word)
        else:
            output.extend(word[i : i + 2] for i in range(len(word) - 1))
    return output


def fts_query(words):
    return " OR ".join(
        '"' + word + '"' for word in dict.fromkeys(words) if word not in STOP
    )


class Library:
    def __init__(self, *, benchmark_lsa=False):
        CACHE.mkdir(parents=True, exist_ok=True)
        path = DATA / "passages.jsonl.gz"
        self.rows = [
            json.loads(line) for line in gzip.open(path, "rt", encoding="utf8")
        ]
        self.by_id = {row["id"]: i for i, row in enumerate(self.rows)}
        self.sources = {
            str(p["revision"]): p
            for p in json.loads((DATA / "sources.json").read_text("utf8"))["pages"]
        }
        self.books = list(dict.fromkeys(row["book"] for row in self.rows))
        self.aliases = [
            line.split("\t")
            for line in (DATA / "terms.tsv").read_text("utf8").splitlines()[1:]
            if line
        ]
        self.external = CACHE / "extended.sqlite"
        self.lock = threading.Lock()
        self.db = sqlite3.connect(":memory:", check_same_thread=False)
        self.db.execute("CREATE VIRTUAL TABLE idx USING fts5(content,book UNINDEXED)")
        docs = [
            norm(row["book"] + " " + row["section"] + " " + row["text"])
            for row in self.rows
        ]
        self.db.executemany(
            "INSERT INTO idx(rowid,content,book) VALUES(?,?,?)",
            (
                (i + 1, " ".join(tokens(doc)), self.rows[i]["book"])
                for i, doc in enumerate(docs)
            ),
        )
        self.db.commit()
        fingerprint = hashlib.sha256(path.read_bytes()).hexdigest()[:16]
        self.encoder = None
        if benchmark_lsa:
            self._fit_lsa(docs, fingerprint)
        else:
            from .embedding import ChineseBGE

            self.encoder = ChineseBGE(docs, fingerprint, CACHE)

    def _fit_lsa(self, docs, fingerprint):
        # A shared vocabulary makes the lexical/latent comparison reproducible without model downloads.
        self.vectorizer = TfidfVectorizer(
            analyzer=tokens, min_df=2, max_features=32000, sublinear_tf=True
        )
        tfidf = self.vectorizer.fit_transform(docs)
        cache = CACHE / ("lsa-v1-" + fingerprint + ".npz")
        self.svd = TruncatedSVD(n_components=96, n_iter=5, random_state=42)
        if cache.exists():
            with np.load(cache, allow_pickle=False) as arrays:
                self.components = arrays["components"]
                self.vectors = arrays["vectors"]
        else:
            with threadpool_limits(limits=2):
                self.vectors = normalize(self.svd.fit_transform(tfidf)).astype(
                    "float32"
                )
            self.components = self.svd.components_.astype("float32")
            temp = cache.with_name(cache.stem + f"-{os.getpid()}.npz")
            np.savez(temp, components=self.components, vectors=self.vectors)
            temp.replace(cache)

    def lookup(self, query):
        query = norm(query)
        return [
            {"term": term, "modern": modern, "english": english, "note": note}
            for term, modern, english, note in self.aliases
            if any(norm(v) in query for v in (term, modern, english) if v)
        ]

    def describe(self, idx):
        row = self.rows[idx]
        src = self.sources[row["id"].split("-")[0]]
        return {**row, "source": src["source"], "collection": "古籍原文"}

    def search(self, query, limit=6, expand=False, book=None, dense_query=None):
        terms = self.lookup(query) if expand else []
        query = norm(
            query + " " + " ".join(v["term"] + " " + v["modern"] for v in terms)
        )
        # Book metadata is a scope restriction. Repeating the book title in the
        # retrieval query otherwise promotes tables of contents and navigation.
        for title in self.books:
            query = query.replace(norm(title), " ")
        if not query.strip(" 《》?？"):
            return []
        words = tokens(query)
        phrase = fts_query(words[:100])
        if not phrase:
            return []
        if book:
            book = next((b for b in self.books if norm(b) == norm(book)), book)
        with self.lock:
            candidates = self.db.execute(
                "SELECT rowid FROM idx WHERE idx MATCH ? AND (? IS NULL OR book=?) ORDER BY rank LIMIT 160",
                (phrase, book, book),
            ).fetchall()
        if self.encoder is not None:
            dense = self.encoder.scores(norm(dense_query or query).strip())
        else:
            q = self.vectorizer.transform([query]) @ self.components.T
            dense = self.vectors @ normalize(q).ravel() if np.any(q) else None
        scores = np.zeros(len(self.rows))
        for rank, (n,) in enumerate(candidates):
            scores[n - 1] = 1 / (61 + rank)
        if dense is not None:
            if book:
                dense[[r["book"] != book for r in self.rows]] = -1
            for rank, i in enumerate(np.argsort(-dense, kind="stable")[:160]):
                if dense[i] > 0:
                    scores[i] += 1 / (61 + rank)
        indices = np.argsort(-scores, kind="stable")
        return [
            self.describe(int(i))
            for i in indices
            if scores[i] > 0 and (not book or self.rows[i]["book"] == book)
        ][:limit]

    def read(self, pid):
        if pid.startswith("x-"):
            if not self.external.exists():
                return []
            with sqlite3.connect(self.external) as db:
                row = db.execute(
                    "SELECT rowid,collection,title,section,text,source FROM passages WHERE rowid=?",
                    (int(pid[2:]),),
                ).fetchone()
            return [self.external_row(row)] if row else []
        i = self.by_id.get(pid)
        if i is None:
            return []
        page = self.rows[i]["page"]
        return [
            self.describe(j)
            for j in range(max(0, i - 1), min(len(self.rows), i + 2))
            if self.rows[j]["page"] == page
        ]

    @staticmethod
    def external_row(row):
        n, coll, title, section, text, source = row
        return dict(
            id=f"x-{n}",
            collection=coll,
            book=title,
            page=title,
            section=section,
            text=text,
            source=source,
        )

    def extended_search(self, query, limit=5, collection=None):
        if not self.external.exists():
            return []
        query = norm(query)
        words = list(dict.fromkeys(w for w in tokens(query)[:24] if w not in STOP))
        if not words:
            return []
        with sqlite3.connect(self.external) as db:
            # The compact posting index stores membership rather than positions.
            # Rank the candidate passages explicitly, using actual document frequencies.
            db.execute("CREATE VIRTUAL TABLE temp.freq USING fts5vocab(main,ix,row)")
            placeholders = ",".join("?" for _ in words)
            vocab = db.execute(
                f"SELECT term,doc FROM freq WHERE term IN ({placeholders}) ORDER BY doc",
                words,
            ).fetchall()
            if not vocab:
                return []
            size = db.execute("SELECT sum(passages) FROM stats").fetchone()[0]
            weights = {term: math.log1p(size / df) for term, df in vocab}
            ranked = {}
            queries = [(list(weights)[:4], " AND ")] + [
                ([w], " AND ") for w in list(weights)[:4]
            ]
            sources = (
                [collection]
                if collection in ("ModelScope", "TCMOC")
                else ["ModelScope", "TCMOC"]
            )
            for source in sources:
                for parts, joiner in queries:
                    match = joiner.join('"' + p + '"' for p in parts)
                    rows = db.execute(
                        "SELECT p.rowid,p.collection,p.title,p.section,p.text,p.source FROM ix JOIN passages p ON p.rowid=ix.rowid WHERE ix MATCH ? AND p.collection=? LIMIT 36",
                        (match, source),
                    )
                    for row in rows:
                        if row[0] in ranked:
                            continue
                        title = norm(row[2])
                        body = norm(row[4])
                        weight = sum(
                            v * ((term in body) + 1.8 * (term in title))
                            for term, v in weights.items()
                        )
                        weight += sum(weights.values()) * (
                            (query in body) + 1.5 * (query in title)
                        )
                        ranked[row[0]] = (weight, row)
        return [
            self.external_row(row)
            for _, row in sorted(ranked.values(), key=lambda x: -x[0])[:limit]
        ]
