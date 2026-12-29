import json
import math
from pathlib import Path

from .search import Search


def evaluate(size):
    engine = Search(size)
    results = {}
    for line in Path("data/questions.tsv").read_text().splitlines():
        doc, page, q = line.split("\t")
        for method, hits in engine.rank(q, doc).items():
            pages = list(dict.fromkeys(x["page"] for x in hits))[:5]
            results.setdefault(method, []).append(
                pages.index(int(page)) + 1 if int(page) in pages else 0
            )
    return {
        k: dict(
            n=len(v),
            recall5=sum(bool(i) for i in v) / len(v),
            mrr5=sum(1 / i for i in v if i) / len(v),
            ndcg5=sum(1 / math.log2(i + 1) for i in v if i) / len(v),
            ranks=v,
        )
        for k, v in results.items()
    }


if __name__ == "__main__":
    report = {size: evaluate(size) for size in (56, 96)}
    Path("reports/retrieval.json").write_text(json.dumps(report, indent=2))
