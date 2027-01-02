"""Private cross-sectional experiment. Requires requirements-lab.txt."""

import hashlib
import json

import numpy as np

from .filings import read
from .forecast import features
from .sources import LIVE, RU, now, save

COLUMNS = [
    f"{name} · {period}"
    for period in (5, 20, 60)
    for name in ("Доходность", "Волатильность", "Отступ от максимума")
]


def dataset():
    blocks, latest = [], {}
    digest = hashlib.sha256()
    for ticker in sorted(RU):
        path = LIVE / f"daily-{ticker}.json"
        if not path.is_file():
            continue
        data = json.loads(path.read_bytes())
        bars = data["bars"]
        if len(bars) < 420 or data["ticker"] != ticker:
            continue
        days = np.array([b[0] for b in bars], dtype="datetime64[D]")
        if (days[1:] <= days[:-1]).any():
            raise ValueError(ticker)
        digest.update(json.dumps([ticker, bars], separators=(",", ":")).encode())
        x, y, _ = features([b[2] for b in bars])
        blocks.append((days[60:-5], days[65:], x[:-5], y))
        latest[ticker] = (str(days[-1]), x[-1])
    if not blocks:
        raise ValueError("No BCS history")
    return [np.concatenate(part) for part in zip(*blocks)], latest, digest.hexdigest()


def walk(days, end):
    dates = np.unique(days)
    for lower, upper in [(0.55, 0.70), (0.70, 0.85), (0.85, 1)]:
        start = dates[int(len(dates) * lower)]
        stop = (
            dates[int(len(dates) * upper)]
            if upper < 1
            else end.max() + np.timedelta64(1, "D")
        )
        yield (end < start), (days >= start) & (end < stop)


def experiment(automatic=False):
    from catboost import CatBoostClassifier, Pool
    from lightgbm import LGBMClassifier
    from sklearn.ensemble import IsolationForest
    from sklearn.metrics import average_precision_score, brier_score_loss

    (day, end, x, y), tail, revision = dataset()
    old = read("panel", {})
    if automatic and old.get("revision") == revision:
        return {"unchanged": True}
    if old and len(tail) < 0.90 * len(old["scores"]):
        raise ValueError("Coverage regression")
    store = LIVE / "features"
    store.mkdir(mode=0o700, parents=True, exist_ok=True)
    file = store / (revision + ".npz")
    if not file.exists():
        temp = store / (revision + ".tmp.npz")
        np.savez_compressed(
            temp,
            day=day,
            end=end,
            x=x,
            y=y,
            columns=COLUMNS,
            tickers=list(tail),
            counts=[len(read("daily-" + t, {})["bars"]) - 65 for t in tail],
        )
        temp.replace(file)
    for stale in sorted(
        store.glob("*.npz"), key=lambda p: p.stat().st_mtime, reverse=True
    )[3:]:
        stale.unlink(missing_ok=True)

    def model(k):
        if k.startswith("Cat"):
            return CatBoostClassifier(
                iterations=90,
                depth=int(k[-1]),
                learning_rate=0.08,
                random_seed=42,
                thread_count=3,
                verbose=False,
                allow_writing_files=False,
            )
        return LGBMClassifier(
            n_estimators=90,
            num_leaves=int(k[-2:]),
            learning_rate=0.08,
            n_jobs=3,
            random_state=42,
            verbosity=-1,
        )

    names = ["CatBoost 4", "CatBoost 6", "LightGBM 12", "LightGBM 24"]
    folds = []
    for i, (tr, te) in enumerate(walk(day, end)):
        if i == 2:
            winner = min(
                names + ["Частота"],
                key=lambda k: sum(r["metrics"][k]["brier"] for r in folds),
            )
        result = {}
        for k in ["Частота"] + names:
            if k == "Частота":
                p = np.full(te.sum(), y[tr].mean())
            else:
                p = model(k).fit(x[tr], y[tr]).predict_proba(x[te])[:, 1]
            result[k] = dict(
                brier=float(brier_score_loss(y[te], p)),
                ap=float(average_precision_score(y[te], p)),
            )
        folds.append(
            dict(
                start=str(day[te].min()),
                last_label=str(end[tr].max()),
                stop=str(end[te].max()),
                n=int(te.sum()),
                metrics=result,
            )
        )
        print(folds[-1], flush=True)
    # This gate compares a pre-selected candidate against the historical mean.
    final = folds[-1]["metrics"]
    approved = (
        winner != "Частота" and final[winner]["brier"] < final["Частота"]["brier"]
    )
    current = winner if approved else "Частота"
    catname = min(
        names[:2], key=lambda k: sum(r["metrics"][k]["brier"] for r in folds[:2])
    )
    cat = model(catname).fit(x, y)
    z = np.stack([a[1] for a in tail.values()])
    sv = cat.get_feature_importance(Pool(z), type="ShapValues", thread_count=3)
    pcat = cat.predict_proba(z)[:, 1]
    pred = (
        pcat
        if current == catname
        else np.full(len(z), y.mean())
        if current == "Частота"
        else model(current).fit(x, y).predict_proba(z)[:, 1]
    )
    flags = (
        IsolationForest(n_estimators=120, random_state=42, contamination=0.03, n_jobs=2)
        .fit(x)
        .predict(z)
    )
    scores = {}
    for i, (t, (stamp, _)) in enumerate(tail.items()):
        scores[t] = dict(
            day=stamp,
            p=float(pred[i]),
            cat=float(pcat[i]),
            anomaly=bool(flags[i] < 0),
            drivers={
                COLUMNS[j]: float(sv[i, j]) for j in np.argsort(-abs(sv[i, :-1]))[:3]
            },
        )
    record = dict(
        at=now(),
        revision=revision,
        version="panel-1",
        rows=len(y),
        folds=folds,
        candidate=winner,
        active=current,
        catname=catname,
        scores=scores,
    )
    if not all(np.isfinite(s["p"]) and 0 <= s["p"] <= 1 for s in scores.values()):
        raise ValueError("Invalid prediction")
    if old and old.get("revision") != revision:
        save("panel-previous", old)
    save("panel-" + revision, record)
    save("panel", record)
    return dict(model=current, rows=len(y), tickers=len(tail))


if __name__ == "__main__":
    import sys

    if "--rollback" in sys.argv:
        prior = read("panel-previous", {})
        if not prior.get("scores"):
            raise SystemExit("No previous snapshot")
        save("panel", prior)
        print(prior["revision"])
    else:
        from .annual import train

        print(train())
        print(experiment("--auto" in sys.argv))
