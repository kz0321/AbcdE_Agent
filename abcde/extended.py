"""Build and search BM25 and BGE indexes for an existing extended corpus."""

import json
import sqlite3
from contextlib import closing
from itertools import islice

import numpy as np

from .library import RANK_DEPTH, dense_rank, fts_query, norm, reciprocal_rank, tokens

CHUNK_SIZE = 2048


def index_dir(source, encoder):
    stat = source.stat()
    return source.with_name(
        f"extended-hybrid-v1-{stat.st_size}-{stat.st_mtime_ns}-{encoder.signature}"
    )


def read_only(path):
    return closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True))


def write_json(path, data):
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(data), encoding="utf8")
    temporary.replace(path)


def build_bm25(db, target):
    if target.is_file():
        return
    temporary = target.with_suffix(".building")
    temporary.unlink(missing_ok=True)
    with closing(sqlite3.connect(temporary)) as index:
        index.executescript("""
            PRAGMA journal_mode=OFF;
            PRAGMA synchronous=OFF;
            CREATE VIRTUAL TABLE idx USING fts5(content, content='');
        """)
        rows = db.execute("SELECT rowid,title,text FROM passages ORDER BY rowid")
        while batch := list(islice(rows, 8192)):
            index.executemany(
                "INSERT INTO idx(rowid,content) VALUES(?,?)",
                (
                    (rowid, " ".join(tokens(norm(title + " " + text))))
                    for rowid, title, text in batch
                ),
            )
            index.commit()
    temporary.replace(target)


def build_bge(db, directory, encoder, passages):
    shape = (passages, encoder.info["dimensions"])
    progress = directory / "progress.json"
    data = directory / "bge.npy"
    written = json.loads(progress.read_text("utf8")) if progress.is_file() else 0
    vectors = (
        np.load(data, mmap_mode="r+", allow_pickle=False)
        if written
        else np.lib.format.open_memmap(data, mode="w+", dtype="float32", shape=shape)
    )
    if (
        vectors.shape != shape
        or vectors.dtype != np.float32
        or not 0 <= written <= passages
    ):
        raise ValueError("Extended BGE checkpoint is invalid")
    batch_size = 48 if encoder.device == "cuda" else 24
    print(f"Encoding on {encoder.device}: {written:,}/{passages:,}", flush=True)
    while written < passages:
        end = min(written + CHUNK_SIZE, passages)
        rows = db.execute(
            "SELECT title,section,text FROM passages WHERE rowid BETWEEN ? AND ? ORDER BY rowid",
            (written + 1, end),
        )
        texts = [
            norm(title + " " + section + " " + text) for title, section, text in rows
        ]
        vectors[written:end] = encoder.encode(
            texts, batch_size=batch_size, mixed_precision=True
        )
        vectors.flush()
        written = end
        write_json(progress, written)
        print(f"Extended BGE: {written:,}/{passages:,}", flush=True)
    del vectors


def build(source, encoder):
    if not source.is_file():
        raise FileNotFoundError(f"Build the extended corpus first: {source}")
    directory = index_dir(source, encoder)
    directory.mkdir(parents=True, exist_ok=True)
    ready = directory / "ready.json"
    with closing(sqlite3.connect(directory / "build.sqlite", timeout=1)) as lock:
        lock.execute("BEGIN EXCLUSIVE")
        if ready.is_file():
            print(f"Extended hybrid index ready: {directory}", flush=True)
            return directory
        with read_only(source) as db:
            totals = dict(db.execute("SELECT name,passages FROM stats"))
            ranges = {}
            last = 0
            for name, low, high, count in db.execute(
                "SELECT collection,min(rowid),max(rowid),count(*) FROM passages "
                "GROUP BY collection ORDER BY min(rowid)"
            ):
                if (
                    low != last + 1
                    or high - low + 1 != count
                    or totals.get(name) != count
                ):
                    raise ValueError("Extended corpus row IDs or stats do not match")
                ranges[name] = (low, high)
                last = high
            if not last or set(ranges) != set(totals):
                raise ValueError("Extended corpus is incomplete")

            print(f"Building BM25 for {last:,} extended passages", flush=True)
            build_bm25(db, directory / "bm25.sqlite")
            print("Extended BM25 index ready", flush=True)

            build_bge(db, directory, encoder, last)
        if directory != index_dir(source, encoder):
            raise ValueError("Extended corpus changed during indexing")
        write_json(ready, {"ranges": ranges, "passages": last})
    print(f"Extended hybrid index ready: {directory}", flush=True)
    return directory


class ExtendedIndex:
    def __init__(self, source, directory, encoder):
        self.source = source
        self.directory = directory
        self.encoder = encoder
        manifest = json.loads((directory / "ready.json").read_text("utf8"))
        self.ranges = manifest["ranges"]
        self.passages = manifest["passages"]
        self.vectors = np.load(directory / "bge.npy", mmap_mode="r", allow_pickle=False)
        if (
            self.vectors.shape != (self.passages, encoder.info["dimensions"])
            or self.vectors.dtype != np.float32
        ):
            raise ValueError("Extended BGE index does not match its manifest")

    def search(self, query, limit, collection=None, dense_query=None):
        query = norm(query).strip()
        semantic_query = norm(dense_query or query).strip()
        if not semantic_query or limit <= 0:
            return []
        low, high = self.ranges.get(collection, (1, self.passages))
        phrase = fts_query(tokens(query)[:100])
        lexical = []
        if phrase:
            with read_only(self.directory / "bm25.sqlite") as db:
                lexical = [
                    n
                    for (n,) in db.execute(
                        "SELECT rowid FROM idx WHERE idx MATCH ? AND rowid BETWEEN ? AND ? "
                        "ORDER BY rank LIMIT ?",
                        (phrase, low, high, RANK_DEPTH),
                    )
                ]
        query_vector = self.encoder.embed_query(semantic_query)
        scores = np.einsum("ij,j->i", self.vectors[low - 1 : high], query_vector)
        ids = reciprocal_rank(lexical, (i + low for i in dense_rank(scores)), limit)
        if not ids:
            return []
        with read_only(self.source) as db:
            rows = db.execute(
                "SELECT rowid,collection,title,section,text,source FROM passages "
                f"WHERE rowid IN ({','.join('?' for _ in ids)})",
                ids,
            )
            by_id = {row[0]: row for row in rows}
        if self.directory != index_dir(self.source, self.encoder):
            return []
        return [by_id[i] for i in ids]


if __name__ == "__main__":
    from .library import Library

    library = Library()
    build(library.external, library.encoder)
