"""Cross-sectional bankruptcy-label ranking. No identifiers, model pickle or dates inferred."""

import bisect
import json
import math
from pathlib import Path

MODEL = Path(__file__).with_name("distress.json")
LABELS = [
    "Доля капитала",
    "Чистая прибыль / активы",
    "Выручка / активы",
    "Краткосрочные обязательства / активы",
    "Оборотные активы / активы",
    "Денежные средства / активы",
]
CODES = [1300, 2400, 2110, 1500, 1200, 1250]


def rank(values, model=None):
    if model is None:
        model = json.loads(MODEL.read_bytes())
    if len(values) != 6 or not all(
        type(v) in (float, int) and math.isfinite(v) for v in values
    ):
        raise ValueError()
    drivers = []
    outside = []
    for label, v, (lo, hi, center, scale, w) in zip(
        LABELS, values, model["params"], strict=True
    ):
        if not lo <= v <= hi:
            outside.append(label)
        drivers.append(
            {"name": label, "impact": w * (min(hi, max(lo, v)) - center) / scale}
        )
    score = sum(x["impact"] for x in drivers)
    pos = bisect.bisect_right(model["thresholds"], score)
    return dict(
        percentile=pos if len(outside) < 2 else None,
        outside=outside,
        drivers=sorted(drivers, key=lambda x: -abs(x["impact"]))[:3],
        metrics=model["metrics"],
        version=model["version"],
    )


def train(source):
    import csv
    import hashlib
    import io
    import zipfile

    import numpy as np
    from sklearn.linear_model import LogisticRegression
    from sklearn.metrics import average_precision_score, brier_score_loss, roc_auc_score
    from sklearn.model_selection import StratifiedKFold

    digests = {
        "bankruptcy_labels": "0431989b1c99aa64f72205b519883f5a9fc0b5b3dbf6a7e178de05352159c950",
        "financial_statements_2023": "62dea4dc4ec583bbb7819c480cd8cb8b813fbce8bb45ae93fd44835530f127de",
    }
    with zipfile.ZipFile(source) as archive:

        def rows(name):
            (entry,) = [
                f
                for f in archive.infolist()
                if f.filename.endswith("/data/raw/" + name + ".csv")
            ]
            if entry.file_size > 8_000_000:
                raise ValueError("Unexpected data size")
            raw = archive.read(entry)
            if hashlib.sha256(raw).hexdigest() != digests[name]:
                raise ValueError("Expected Kharitonova 2026 dataset, revision fa85df3")
            return list(csv.DictReader(io.StringIO(raw.decode("utf-8-sig"))))

        labels = {r["inn"]: int(r["bankrupt"]) for r in rows("bankruptcy_labels")}
        table = rows("financial_statements_2023")
        if len(table) != len(labels) or {r["inn"] for r in table} != labels.keys():
            raise ValueError("Invalid labels")
        samples = []
        target = []
        for r in table:
            a = float(r["line_1600"] or 0)
            if a <= 0:
                continue
            samples.append([float(r[f"line_{k}"] or "nan") / a for k in CODES])
            target.append(labels[r["inn"]])
    x = np.array(samples)
    y = np.array(target)

    def fit(idx):
        m = x[idx]
        lo, median, hi = np.nanquantile(m, [0.005, 0.5, 0.995], axis=0)
        clean = lambda v: np.clip(np.where(np.isnan(v), median, v), lo, hi)
        mean = clean(m).mean(0)
        scale = clean(m).std(0)
        z = (clean(x) - mean) / scale
        clf = LogisticRegression(alpha=10, max_iter=500).fit(z[idx], y[idx])
        return (
            clf.predict_proba(z)[:, 1],
            np.column_stack((lo, hi, mean, scale, clf.coef_[0])).tolist(),
            z @ clf.coef_[0],
        )

    p = np.zeros(len(y))
    for tr, te in StratifiedKFold(5, shuffle=True, random_state=42).split(x, y):
        p[te] = fit(tr)[0][te]
    metrics = dict(
        n=len(y),
        cases=int(y.sum()),
        auroc=float(roc_auc_score(y, p)),
        ap=float(average_precision_score(y, p)),
        base=float(y.mean()),
        brier=float(brier_score_loss(y, p)),
    )
    _, params, linear = fit(np.arange(len(y)))
    MODEL.write_text(
        json.dumps(
            dict(
                version="RFSD-2023-v1",
                source="https://github.com/miiidved/russian-bankruptcy-dataset/tree/fa85df3b990842f7382cf974587da293db84f192",
                attribution="Milana Kharitonova (2026), RFSD, CC BY 4.0. Logistic coefficients estimated by FinAgent.",
                metrics=metrics,
                params=params,
                thresholds=np.percentile(linear, np.arange(1, 100)).tolist(),
            ),
            indent=2,
        )
        + "\n"
    )
    print(metrics)


if __name__ == "__main__":
    import sys

    train(sys.argv[1])
