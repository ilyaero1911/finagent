"""Reproducible, local multilingual document retrieval."""

import functools
import hashlib
import json
import re
from pathlib import Path

import numpy as np
from rank_bm25 import BM25Okapi

CACHE = Path(".cache")
MODELS = CACHE / "models"


def words(s):
    return re.findall(r"\w+", s.lower().replace("ё", "е"))


def download(url, path, sha=None):
    import requests

    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        r = requests.get(url, timeout=120)
        r.raise_for_status()
        path.write_bytes(r.content)
    if sha and hashlib.sha256(path.read_bytes()).hexdigest() != sha:
        raise ValueError(f"Changed source: {path}")


def prepare():
    for slug, name, tok in [
        ("sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2", "dense", "tok"),
        ("cross-encoder/mmarco-mMiniLMv2-L12-H384-v1", "cross", "cross"),
    ]:
        for remote, local in [
            ("tokenizer.json", tok + ".json"),
            ("onnx/model_quint8_avx2.onnx", name + ".onnx"),
        ]:
            download(
                "https://huggingface.co/" + slug + "/resolve/main/" + remote,
                MODELS / local,
            )
    seen = set()
    for r in json.loads(Path("data/groups.json").read_text()):
        if r["url"] in seen:
            continue
        seen.add(r["url"])
        download(
            r["url"],
            CACHE
            / "pdf"
            / f"{r['ticker']}-{max(2024, max(x['year'] for x in json.loads(Path('data/groups.json').read_text()) if x['url'] == r['url']))}.pdf",
            r["sha256"],
        )


@functools.lru_cache
def engine(cross):
    import onnxruntime as rt
    from tokenizers import Tokenizer

    opts = rt.SessionOptions()
    opts.intra_op_num_threads = 4
    session = rt.InferenceSession(
        str(MODELS / ("cross.onnx" if cross else "dense.onnx")),
        opts,
        providers=["CPUExecutionProvider"],
    )
    tok = Tokenizer.from_file(str(MODELS / ("cross.json" if cross else "tok.json")))
    tok.enable_truncation(max_length=192 if cross else 128)
    tok.enable_padding(pad_id=1, pad_token="<pad>")
    return session, tok


def encode(texts, cross=False):
    model, tok = engine(cross)
    out = []
    for i in range(0, len(texts), 16):
        batch = tok.encode_batch(texts[i : i + 16])
        feed = {
            k.name: np.array(
                [
                    getattr(
                        t,
                        {
                            "input_ids": "ids",
                            "token_type_ids": "type_ids",
                            "attention_mask": "attention_mask",
                        }[k.name],
                    )
                    for t in batch
                ],
                dtype=np.int64,
            )
            for k in model.get_inputs()
        }
        y = model.run(None, feed)[0]
        if cross:
            out.extend(y.ravel())
        else:
            v = (y * feed["attention_mask"][:, :, None]).sum(1)
            out.extend(v / np.maximum(np.linalg.norm(v, axis=1, keepdims=True), 1e-8))
    return np.array(out, dtype=np.float32)


def chunks(size):
    import pymupdf

    for p in sorted((CACHE / "pdf").glob("*.pdf")):
        with pymupdf.open(p) as doc:
            for page in doc:
                text = page.get_text().split()
                if page.number < 2:
                    continue
                for i in range(0, len(text), size * 4 // 5):
                    segment = " ".join(text[i : i + size])
                    if len(segment) > 65:
                        yield dict(doc=p.stem, page=page.number + 1, text=segment)


def build(size=56):
    items = list(chunks(size))
    vec = encode([i["text"] for i in items])
    np.save(CACHE / f"index{size}.npy", vec)
    (CACHE / f"index{size}.json").write_text(json.dumps(items, ensure_ascii=False))
    print(size, len(items), flush=True)


import os


class Search:
    def __init__(self, size=56):
        self.items = json.loads((CACHE / f"index{size}.json").read_text())
        self.remote = size == 56 and bool(os.getenv("QDRANT_URL"))
        self.vec = None if self.remote else np.load(CACHE / f"index{size}.npy")
        self.bm = BM25Okapi([words(x["text"]) for x in self.items])

    def rank(self, q, doc):
        idx = np.array(
            [i for i, x in enumerate(self.items) if x["doc"] == doc], dtype=int
        )
        if not len(idx):
            return {}
        sparse = self.bm.get_scores(words(q))[idx]
        embedding = encode([q])[0]
        if self.remote:
            from contextlib import closing

            from .publish import collection, models, vector_store

            with closing(vector_store()) as client:
                hits = client.query_points(
                    collection_name=collection(),
                    query=embedding.tolist(),
                    query_filter=models.Filter(
                        must=[
                            models.FieldCondition(
                                key="doc", match=models.MatchValue(value=doc)
                            )
                        ]
                    ),
                    search_params=models.SearchParams(exact=True),
                    limit=len(idx),
                    with_payload=False,
                ).points
            values = {point.id: point.score for point in hits}
            if set(values) != set(idx):
                raise RuntimeError("Incomplete Qdrant results")
            dense = np.array([values[i] for i in idx])
        else:
            dense = self.vec[idx] @ embedding
        scores = {"bm25": sparse, "dense": dense}
        scores["rrf"] = sum(
            1 / (20 + np.argsort(np.argsort(-s))) for s in (sparse, dense)
        )
        ranks = {k: idx[np.argsort(-s)[:40]] for k, s in scores.items()}
        top = ranks["rrf"][:12]
        logits = encode([(q, self.items[i]["text"]) for i in top], True)
        ranks["rerank"] = top[np.argsort(-logits)]
        return {k: [self.items[i] for i in v] for k, v in ranks.items()}


if __name__ == "__main__":
    prepare()
    for size in [56, 96]:
        build(size)
