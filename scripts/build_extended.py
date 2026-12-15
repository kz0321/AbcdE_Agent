"""Build both full source collections into an atomic, local SQLite archive.

Usage: python scripts/build_extended.py --tcmoc PATH_TO_CHECKOUT --modern PATH_TO_JSON
"""

import argparse
import hashlib
import json
import os
import re
import sqlite3
import subprocess
import sys
from pathlib import Path
from urllib.parse import quote

import ijson
from opencc import OpenCC

PIN = "b56eb4a6ba92a863833af2062a2013a4b8777d5c"
MODERN = "https://www.modelscope.cn/datasets/joshuaHe/tcm_pretrain_corpus"
SHA = "0e6021b2ef6b18d7a1c5d391806a8c8ddfcd97bf4955eebdc49b881c4ff4fcd7"
ROOT = Path(__file__).resolve().parents[1]
HAN = re.compile(r"[\u3400-\u9fff]+|[a-z0-9]+")
cc = OpenCC("t2s")


class Mapping(dict):
    def __missing__(self, char):
        self[char] = cc.convert(chr(char)) if char >= 128 else chr(char).lower()
        return self[char]


mapping = Mapping()


def keywords(value):
    output = []
    for word in HAN.findall(value.translate(mapping)):
        if word.isascii() or len(word) == 1:
            output.append(word)
        else:
            output.extend(word[i : i + 2] for i in range(len(word) - 1))
    return " ".join(output)


def pages(text):
    # Cut first at natural line boundaries, then split oversized paragraphs.
    block = []
    count = 0
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        for start in range(0, len(line), 800):
            part = line[start : start + 800]
            if count + len(part) > 800 and block:
                yield "\n".join(block)
                block, count = [], 0
            block.append(part)
            count += len(part) + 1
    if block:
        yield "\n".join(block)


def build(args):
    locked = json.loads((ROOT / "data/tcmoc-lock.json").read_text("utf8"))["files"]
    with args.modern.open("rb") as file:
        if hashlib.file_digest(file, "sha256").hexdigest() != SHA:
            raise ValueError("ModelScope source checksum mismatch")
    args.home.mkdir(parents=True, exist_ok=True)
    tmp = args.home / f"extended-{os.getpid()}.building"
    db = sqlite3.connect(tmp)
    stats = {}
    try:
        db.executescript("""
        PRAGMA journal_mode=OFF;
        PRAGMA synchronous=OFF;
        CREATE TABLE passages(collection TEXT,title TEXT,section TEXT,text TEXT,source TEXT);
        CREATE VIRTUAL TABLE ix USING fts5(terms,content='',detail=none,columnsize=0);
        CREATE TABLE stats(name TEXT PRIMARY KEY,documents INTEGER,passages INTEGER);
        """)

        def ingest(coll, title, sec, source, body):
            n = 0
            for n, part in enumerate(pages(body), 1):
                cur = db.execute(
                    "INSERT INTO passages VALUES(?,?,?,?,?)",
                    (coll, title, f"{sec} §{n}", part, source),
                )
                db.execute(
                    "INSERT INTO ix(rowid,terms) VALUES(?,?)",
                    (cur.lastrowid, keywords(title + " " + part)),
                )
            stats.setdefault(coll, [0, 0])
            stats[coll][0] += 1
            stats[coll][1] += n

        paths = sorted(
            p
            for p in (args.tcmoc / "books").rglob("*")
            if p.suffix.lower() in {".txt", ".md"}
        )
        if not paths:
            raise ValueError("TCMOC source tree is empty")
        if set(locked) != {p.relative_to(args.tcmoc).as_posix() for p in paths}:
            raise ValueError("TCMOC file inventory differs from the pinned revision")
        for p in paths:
            raw = p.read_bytes()
            rel = p.relative_to(args.tcmoc).as_posix()
            blob_hash = lambda b: hashlib.sha1(
                f"blob {len(b)}\0".encode() + b
            ).hexdigest()
            if blob_hash(raw) != locked[rel]:
                raw = raw.replace(b"\r\n", b"\n")
                if blob_hash(raw) != locked[rel]:
                    raise ValueError("TCMOC hash mismatch: " + rel)
            try:
                body = raw.decode("utf-8-sig")
            except UnicodeDecodeError:
                body = raw.decode("gb18030")
            title = re.search("《([^》]+)》", p.stem)
            ingest(
                "TCMOC",
                title[1] if title else p.stem,
                "全文",
                "https://github.com/lab99x/tcmoc/blob/" + PIN + "/" + quote(rel),
                body,
            )
        print("TCMOC:", stats, flush=True)
        with args.modern.open("rb") as f:
            for i, record in enumerate(ijson.items(f, "item"), 1):
                body = record["text"].replace("\\n", "\n")
                title = (body.splitlines() or [""])[0][:75] or "现代语料"
                ingest("ModelScope", title, f"记录 {i}", MODERN, body)
        for name, (docs, parts) in stats.items():
            db.execute("INSERT INTO stats VALUES(?,?,?)", (name, docs, parts))
        db.commit()
        print(json.dumps(stats, ensure_ascii=False), flush=True)
    except BaseException:
        db.close()
        tmp.unlink(missing_ok=True)
        raise
    db.close()
    tmp.replace(args.home / "extended.sqlite")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--tcmoc", type=Path, required=True)
    ap.add_argument("--modern", type=Path, required=True)
    ap.add_argument(
        "--home", type=Path, default=Path(os.getenv("ABCDE_HOME", ROOT / ".abcd"))
    )
    args = ap.parse_args()
    build(args)
    subprocess.run(
        [sys.executable, "-m", "abcde.extended"],
        cwd=ROOT,
        env={**os.environ, "ABCDE_HOME": str(args.home.resolve())},
        check=True,
    )
