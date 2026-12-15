"""Local Chinese BGE encoding and an atomic, corpus-bound document cache."""

import hashlib
import json
import os
import threading
import uuid
from pathlib import Path

import numpy as np
import torch
import requests
from transformers import AutoModel, AutoTokenizer

MODEL = "BAAI/bge-small-zh-v1.5"
PREFIX = "为这个句子生成表示以用于检索相关文章："
WEIGHTS = "354763b9b1357bc9c44f62c6be2276321081ed2567773608c0d0785b61d5a026"
CHECKSUMS = {
    "config.json": "3853a7979202c348751b753e36f579c41d8da7d36af617d3d907e1fc9b441f2a",
    "model.safetensors": "354763b9b1357bc9c44f62c6be2276321081ed2567773608c0d0785b61d5a026",
    "special_tokens_map.json": "b6d346be366a7d1d48332dbc9fdf3bf8960b5d879522b7799ddba59e76237ee3",
    "tokenizer.json": "48cea5d44424912a6fd1ea647bf4fe50b55ab8b1e5879c3275f80e339e8fae26",
    "tokenizer_config.json": "e6f3b96db926a37d4039995fbf5ad17de158dfb8f6343d607e4dbaad18d75f5a",
    "vocab.txt": "45bbac6b341c319adc98a532532882e91a9cefc0329aa57bac9ae761c27b291c",
}
MIRROR = "https://modelscope.cn/models/AI-ModelScope/bge-small-zh-v1.5/resolve/b7b841ce366cce9454e10934fd8ad91dd4e5913d/"


def model_files(cache_dir):
    directory = cache_dir / "models" / "bge-small-zh-v1.5"
    directory.mkdir(parents=True, exist_ok=True)
    for name, digest in CHECKSUMS.items():
        target = directory / name
        if target.is_file():
            with target.open("rb") as f:
                if hashlib.file_digest(f, "sha256").hexdigest() == digest:
                    continue
        tmp = directory / f"{name}.{uuid.uuid4().hex}.part"
        try:
            with requests.get(MIRROR + name, stream=True, timeout=(10, 90)) as response:
                response.raise_for_status()
                with tmp.open("wb") as f:
                    checksum = hashlib.sha256()
                    for block in response.iter_content(1024 * 1024):
                        f.write(block)
                        checksum.update(block)
            if checksum.hexdigest() != digest:
                raise ValueError(f"Invalid model artifact: {name}")
            tmp.replace(target)
        finally:
            tmp.unlink(missing_ok=True)
    return directory


class ChineseBGE:
    def __init__(self, docs, corpus_hash, cache_dir):
        location = os.environ.get("ABCDE_BGE_MODEL_DIR")
        base = Path(location) if location else model_files(cache_dir)
        hashes = {}
        for name in CHECKSUMS:
            with (base / name).open("rb") as f:
                hashes[name] = hashlib.file_digest(f, "sha256").hexdigest()
        if hashes["model.safetensors"] != WEIGHTS:
            raise ValueError(
                "Unexpected BGE weights. See ABCDE_BGE_MODEL_DIR in the README."
            )
        self.device = "cuda" if torch.cuda.is_available() else "cpu"
        if self.device == "cpu":
            torch.set_num_threads(min(6, torch.get_num_threads()))
        self.tokenizer = AutoTokenizer.from_pretrained(base, local_files_only=True)
        self.model = (
            AutoModel.from_pretrained(base, local_files_only=True, use_safetensors=True)
            .to(self.device)
            .eval()
        )
        self.lock = threading.Lock()
        self.signature = hashlib.sha256(
            json.dumps(hashes, sort_keys=True).encode()
        ).hexdigest()[:16]
        path = cache_dir / f"bge-cls512-v1-{corpus_hash}-{self.signature}.npy"
        dim = self.model.config.hidden_size
        if not path.exists():
            vectors = self.encode(docs)
            tmp = path.with_suffix(f".{uuid.uuid4().hex}.npy")
            try:
                np.save(tmp, vectors, allow_pickle=False)
                tmp.replace(path)
            finally:
                tmp.unlink(missing_ok=True)
        self.vectors = np.load(path, mmap_mode="r", allow_pickle=False)
        if self.vectors.shape != (len(docs), dim) or self.vectors.dtype != np.float32:
            raise ValueError(f"Invalid BGE cache: {path}")
        self.info = {
            "method": "BM25 + BGE-zh + RRF",
            "model": MODEL,
            "passages": len(docs),
            "dimensions": dim,
        }

    @torch.inference_mode()
    def encode(self, texts, *, batch_size=24, mixed_precision=False):
        order = sorted(range(len(texts)), key=lambda i: len(texts[i]))
        out = np.empty((len(texts), self.model.config.hidden_size), dtype="float32")
        with (
            self.lock,
            torch.autocast(
                device_type=self.device,
                enabled=mixed_precision and self.device == "cuda",
                dtype=torch.float16,
            ),
        ):
            for off in range(0, len(order), batch_size):
                batch = order[off : off + batch_size]
                inp = self.tokenizer(
                    [texts[i] for i in batch],
                    padding=True,
                    truncation=True,
                    max_length=512,
                    return_tensors="pt",
                ).to(self.device)
                vec = self.model(**inp).last_hidden_state[:, 0].float()
                out[batch] = torch.nn.functional.normalize(vec, dim=1).cpu().numpy()
                if len(texts) > 4096 and off % 1920 == 0:
                    print(f"BGE index: {off}/{len(texts)}", flush=True)
        return out

    def scores(self, query):
        return self.vectors @ self.embed_query(query)

    def embed_query(self, query):
        return self.encode([PREFIX + query])[0]
