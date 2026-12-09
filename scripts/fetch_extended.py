"""Fetch the two immutable upstream snapshots, then index every record locally."""

import argparse
import hashlib
import os
import subprocess
import sys
import tarfile
from pathlib import Path

import requests

from build_extended import PIN, SHA, ROOT


def download(url, path, sha=None):
    if path.exists() and sha:
        with path.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() == sha:
                return
    part = path.with_suffix(path.suffix + ".partial")
    offset = part.stat().st_size if part.exists() else 0
    with requests.get(
        url,
        headers={"Range": f"bytes={offset}-"} if offset else {},
        stream=True,
        timeout=(15, 120),
    ) as response:
        if response.status_code == 416 and offset:
            part.unlink()
            return download(url, path, sha)
        response.raise_for_status()
        append = bool(offset and response.status_code == 206)
        if append and not response.headers.get("Content-Range", "").startswith(
            f"bytes {offset}-"
        ):
            raise ValueError("Unexpected resume offset")
        with part.open("ab" if append else "wb") as stream:
            for block in response.iter_content(1 << 20):
                stream.write(block)
    if sha:
        with part.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != sha:
                part.unlink(missing_ok=True)
                raise ValueError(
                    "Downloaded file failed hash verification. Retry the command."
                )
    part.replace(path)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--home", type=Path, default=Path(os.getenv("ABCDE_HOME", ROOT / ".abcd"))
    )
    args = parser.parse_args()
    cache = args.home / "downloads"
    cache.mkdir(parents=True, exist_ok=True)
    archive = cache / "tcmoc.tar.gz"
    source = cache / ("tcmoc-" + PIN)
    if not source.exists():
        if not archive.exists():
            download("https://codeload.github.com/lab99x/tcmoc/tar.gz/" + PIN, archive)
        with tarfile.open(archive) as tar:
            tar.extractall(cache, filter="data")
    dataset = cache / "modern.json"
    download(
        "https://www.modelscope.cn/datasets/joshuaHe/tcm_pretrain_corpus/resolve/7ec2d9a96fc637b0494263749173d37a6bb492c2/tcm_pretrain_corpus_processed.json",
        dataset,
        SHA,
    )
    subprocess.run(
        [
            sys.executable,
            str(ROOT / "scripts/build_extended.py"),
            "--tcmoc",
            str(source),
            "--modern",
            str(dataset),
            "--home",
            str(args.home),
        ],
        check=True,
    )


if __name__ == "__main__":
    main()
