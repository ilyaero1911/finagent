"""Local-only inference over the latest public feed, with explicit model disagreement."""

import hashlib
import sys
from pathlib import Path

from .filings import read
from .sources import now, save


def key(title):
    return hashlib.sha256(title.encode()).hexdigest()


def analyze(folder):
    import torch
    from transformers import (
        AutoModelForSequenceClassification,
        AutoTokenizer,
        MarianMTModel,
        MarianTokenizer,
    )

    torch.set_num_threads(3)
    revisions = {
        k: (folder / k / "revision").read_text().strip()
        for k in ("finbert", "rubert", "ru-en")
    }
    rows = read("headlines", {}).get("items", []) + read("news", {}).get("news", [])
    existing = read("semantic-news", {})
    cache = existing.get("items", {}) if revisions == existing.get("revisions") else {}
    titles = {key(x["title"]): x["title"] for x in rows if x.get("title")}
    pending = [v for k, v in titles.items() if k not in cache]
    if not pending:
        return
    cache = {k: v for k, v in cache.items() if k in titles}

    def classify(name):
        tokenizer = AutoTokenizer.from_pretrained(folder / name, local_files_only=True)
        model = AutoModelForSequenceClassification.from_pretrained(
            folder / name, local_files_only=True, use_safetensors=True
        ).eval()

        def infer(texts):
            data = tokenizer(
                texts,
                return_tensors="pt",
                truncation=True,
                max_length=128,
                padding=True,
            )
            probs = model(**data).logits.softmax(-1)
            result = []
            for row in probs:
                best = int(row.argmax())
                result.append(
                    {
                        "label": model.config.id2label[best].lower(),
                        "score": round(float(row[best]), 4),
                    }
                )
            return result

        return infer

    ru = classify("rubert")
    en = classify("finbert")
    tok = MarianTokenizer.from_pretrained(folder / "ru-en", local_files_only=True)
    trans = MarianMTModel.from_pretrained(
        folder / "ru-en", local_files_only=True, use_safetensors=True, weights_only=True
    ).eval()
    with torch.inference_mode():
        for i in range(0, len(pending), 12):
            batch = pending[i : i + 12]
            data = tok(
                batch, return_tensors="pt", truncation=True, max_length=96, padding=True
            )
            translated = tok.batch_decode(
                trans.generate(**data, num_beams=1, max_new_tokens=84),
                skip_special_tokens=True,
            )
            for title, english, a, b in zip(
                batch, translated, ru(batch), en(translated), strict=True
            ):
                agreed = a["label"] == b["label"] and min(a["score"], b["score"]) >= 0.6
                cache[key(title)] = dict(
                    translation=english,
                    finbert=b,
                    rubert=a,
                    consensus=a["label"] if agreed else None,
                )
            save("semantic-news", dict(at=now(), items=cache, revisions=revisions))
            print(len(cache), flush=True)


if __name__ == "__main__":
    analyze(Path(sys.argv[1]))
