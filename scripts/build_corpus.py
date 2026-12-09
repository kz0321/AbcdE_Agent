"""Snapshot complete source-page families and produce locally citable paragraphs."""

import argparse
import gzip
import hashlib
import json
import os
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parents[1]
API = "https://zh.wikisource.org/w/api.php"
BOOKS = [
    "黃帝內經",
    "難經",
    "神農本草經",
    "傷寒論",
    "金匱要略",
    "脈經",
    "溫病條辨",
    "本草綱目",
]
HEADERS = {
    "User-Agent": "AbcdE/1.0 (https://github.com/kz0321/AbcdE_Agent; literary corpus)"
}


def api(**params):
    for attempt in range(5):
        try:
            r = requests.get(
                API,
                headers=HEADERS,
                params=dict(format="json", formatversion=2, **params),
                timeout=50,
            )
            r.raise_for_status()
            obj = r.json()
            if "error" in obj:
                raise ValueError(str(obj["error"]))
            return obj
        except (requests.RequestException, ValueError):
            if attempt == 4:
                raise
            time.sleep(2**attempt)


def discover():
    result = []
    for book in BOOKS:
        query = {
            "action": "query",
            "list": "allpages",
            "apprefix": book + "/",
            "aplimit": 500,
        }
        titles = [book]
        while True:
            reply = api(**query)
            titles.extend(row["title"] for row in reply["query"]["allpages"])
            if "continue" not in reply:
                break
            query.update(reply["continue"])
        for offset in range(0, len(titles), 35):
            reply = api(
                action="query",
                titles="|".join(titles[offset : offset + 35]),
                prop="revisions",
                rvprop="ids",
            )
            for page in reply["query"]["pages"]:
                result.append(
                    {
                        "book": book,
                        "title": page["title"],
                        "pageid": page["pageid"],
                        "revision": page["revisions"][0]["revid"],
                    }
                )
    return sorted(result, key=lambda x: (BOOKS.index(x["book"]), x["title"]))


def extract(page):
    soup = BeautifulSoup(page["text"], "html.parser")
    root = soup.select_one(".mw-parser-output") or soup
    for node in root.select(
        ".ws-noexport,.ws-header,.noprint,.toc,.mw-editsection,.navbox,.licenseContainer,.sisterproject,.metadata,.navigation-not-searchable,.reference,.references,script,style"
    ):
        node.decompose()
    for br in root.find_all("br"):
        br.replace_with("\n")
    sections = {}
    grouped = []
    for node in root.find_all(
        ["h1", "h2", "h3", "h4", "h5", "h6", "p", "li", "dt", "dd", "pre", "td"]
    ):
        if node.name.startswith("h"):
            level = int(node.name[1])
            sections = {k: v for k, v in sections.items() if k < level}
            sections[level] = node.get_text("", strip=True)
            continue
        if node.find(["p", "li", "dt", "dd", "td"]):
            continue
        value = node.get_text("", strip=False).strip()
        if not value or (
            node.name == "li"
            and node.find("a")
            and value == node.find("a").get_text(strip=True)
        ):
            continue
        heading = " / ".join(sections.values())
        if heading in {"目錄", "目录", "參見", "參考資料", "外部連結"}:
            continue
        for line in value.splitlines():
            line = line.strip()
            if line:
                grouped.append((heading, line))
    # Preserve order and headings; never discard a short entry or the end of a long paragraph.
    passages = []
    for heading, line in grouped:
        for start in range(0, len(line), 520):
            part = line[start : start + 520]
            if (
                passages
                and passages[-1]["section"] == heading
                and len(passages[-1]["text"]) + len(part) < 370
            ):
                passages[-1]["text"] += "\n" + part
            else:
                passages.append({"section": heading, "text": part})
    return passages


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument(
        "--refresh",
        action="store_true",
        help="discover a new snapshot rather than use the lockfile",
    )
    args = ap.parse_args()
    data = ROOT / "data"
    data.mkdir(exist_ok=True)
    lock = data / "sources.json"
    pages = (
        discover()
        if args.refresh or not lock.exists()
        else json.loads(lock.read_text("utf8"))["pages"]
    )
    cache = Path(os.getenv("ABCDE_BUILD_CACHE", ".abcd/build"))
    cache.mkdir(parents=True, exist_ok=True)

    def fetch(row):
        path = cache / f"{row['revision']}.json"
        if not path.exists():
            page = api(
                action="parse", oldid=row["revision"], prop="text|wikitext|revid"
            )["parse"]
            if page["revid"] != row["revision"]:
                raise ValueError(row["title"])
            path.write_text(json.dumps(page, ensure_ascii=False), encoding="utf8")
        return json.loads(path.read_text("utf8"))

    with (
        ThreadPoolExecutor(3) as pool,
        (data / "passages.tmp").open("wb") as raw,
        (data / "originals.tmp").open("wb") as orig,
    ):
        with (
            gzip.GzipFile(filename="", fileobj=raw, mode="wb", mtime=0) as out,
            gzip.GzipFile(filename="", fileobj=orig, mode="wb", mtime=0) as sources,
        ):
            for row, page in zip(pages, pool.map(fetch, pages)):
                original = page["wikitext"]
                row["sha256"] = hashlib.sha256(original.encode()).hexdigest()
                row["source"] = (
                    f"https://zh.wikisource.org/w/index.php?oldid={row['revision']}"
                )
                sources.write(
                    (
                        json.dumps(
                            dict(revision=row["revision"], wikitext=original),
                            ensure_ascii=False,
                        )
                        + "\n"
                    ).encode()
                )
                passages = extract(page)
                row["passages"] = len(passages)
                for index, item in enumerate(passages, 1):
                    out.write(
                        (
                            json.dumps(
                                dict(
                                    id=f"{row['revision']}-{index}",
                                    book=row["book"],
                                    page=row["title"],
                                    **item,
                                ),
                                ensure_ascii=False,
                            )
                            + "\n"
                        ).encode()
                    )
    (data / "passages.tmp").replace(data / "passages.jsonl.gz")
    (data / "originals.tmp").replace(data / "originals.jsonl.gz")
    lock.write_text(
        json.dumps(
            dict(provider="Chinese Wikisource", license="CC-BY-SA-4.0", pages=pages),
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf8",
    )
    print(
        f"{len(BOOKS)} works, {len(pages)} source pages, {sum(p['passages'] for p in pages)} passages"
    )


if __name__ == "__main__":
    main()
