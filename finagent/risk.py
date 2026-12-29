"""Cross-security panel. Predict next five sessions' close-to-close downside."""

import hashlib
import io
import json
import sys
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd
from catboost import CatBoostClassifier, Pool
from sklearn.ensemble import IsolationForest
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, brier_score_loss, roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

REV = "fd2589ae2229c0ebab93717cae32382e80d4100d"


def panel(df, ticker):
    df = df.sort_values("datetime_utc")
    if df.datetime_utc.duplicated().any() or (df.close <= 0).any():
        raise ValueError(ticker)
    c = df.close
    r = c.pct_change()
    z = pd.DataFrame(dict(day=df.datetime_utc.str[:10], ticker=ticker, close=c))
    for n in [5, 10, 20, 60]:
        z[f"return_{n}"] = c.pct_change(n)
        z[f"vol_{n}"] = r.rolling(n).std()
        z[f"drawdown_{n}"] = c / c.rolling(n).max() - 1
    z["range"] = (df.high - df.low) / c
    z["volume_rel"] = df.volume / df.volume.rolling(20).mean().replace(0, np.nan)
    z["change"] = r
    z["end"] = z.day.shift(-5)
    z["target"] = (
        pd.concat([c.shift(-i) for i in range(1, 6)], axis=1).min(axis=1) / c <= 0.95
    ).astype(int)
    return z.iloc[60:].dropna(subset=["volume_rel"])


def split(d, start, stop):
    return d[d.end < start], d[(d.day >= start) & (d.end < stop)]


def metrics(y, p):
    return dict(
        ap=average_precision_score(y, p),
        auc=roc_auc_score(y, p),
        brier=brier_score_loss(y, p),
    )


def main(path=None):
    if not path:
        import requests

        res = requests.get(
            f"https://codeload.github.com/vitalio1895/moex-candles/zip/{REV}",
            timeout=120,
        )
        res.raise_for_status()
        path = io.BytesIO(res.content)
    with zipfile.ZipFile(path) as a:
        files = sorted(
            f for f in a.namelist() if "/data/1d_daily/" in f and f.endswith(".csv")
        )
        d = pd.concat(
            [panel(pd.read_csv(a.open(f)), Path(f).stem) for f in files],
            ignore_index=True,
        )
        digest = hashlib.sha256(b"".join(a.read(f) for f in files)).hexdigest()
    features = list(d.columns[3:-2])
    folds = []
    for start, stop in [
        ("2025-01-01", "2025-07-01"),
        ("2025-07-01", "2026-01-01"),
        ("2026-01-01", "2026-09-08"),
    ]:
        train, test = split(d, start, stop)
        x, y = train[features], train.target
        models = {
            "logit": make_pipeline(StandardScaler(), LogisticRegression(max_iter=500)),
            "catboost": CatBoostClassifier(
                iterations=160,
                depth=5,
                learning_rate=0.05,
                random_seed=42,
                verbose=False,
                allow_writing_files=False,
                thread_count=4,
            ),
        }
        fold = dict(
            start=start,
            stop=stop,
            train=len(train),
            test=len(test),
            positive=float(test.target.mean()),
            last_label=train.end.max(),
            models={},
        )
        for name, model in models.items():
            model.fit(x, y)
            p = model.predict_proba(test[features])[:, 1]
            fold["models"][name] = metrics(test.target, p)
        fold["models"]["vol20"] = {
            "ap": average_precision_score(test.target, test.vol_20),
            "auc": roc_auc_score(test.target, test.vol_20),
        }
        folds.append(fold)
    cat = models["catboost"]
    tail = d.sort_values("day").groupby("ticker").tail(1)
    iso = IsolationForest(random_state=42, contamination=0.03).fit(x)
    shap = cat.get_feature_importance(Pool(tail[features]), type="ShapValues")[:, :-1]
    scores = []
    for (_, s), prob, anom, sv in zip(
        tail.iterrows(),
        cat.predict_proba(tail[features])[:, 1],
        iso.predict(tail[features]),
        shap,
    ):
        scores.append(
            dict(
                ticker=s.ticker,
                day=s.day,
                score=float(prob),
                anomaly=bool(anom < 0),
                drivers={
                    features[j]: round(float(sv[j]), 4)
                    for j in np.argsort(-abs(sv))[:3]
                },
                trend=[
                    round(float(v) * 100, 2)
                    for v in d[d.ticker == s.ticker].tail(45).drawdown_20
                ],
            )
        )
    out = dict(
        revision=REV,
        sha256=digest,
        features=features,
        rows=len(d),
        folds=folds,
        scores=sorted(scores, key=lambda a: -a["score"]),
    )
    Path("reports/risk.json").write_text(json.dumps(out, indent=2))
    Path(".cache").mkdir(exist_ok=True)
    cat.save_model(".cache/downside.cbm")
    print(folds)
    if __import__("os").getenv("MLFLOW_TRACKING_URI"):
        import mlflow

        with mlflow.start_run():
            mlflow.log_params(dict(revision=REV, depth=5, iterations=160))
            mlflow.log_metrics(fold["models"]["catboost"])
            mlflow.log_artifacts("reports")
            mlflow.log_artifact(".cache/downside.cbm")


if __name__ == "__main__":
    main(*sys.argv[1:])
