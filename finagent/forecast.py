"""Reproducible, time-ordered risk forecasts. No trade instructions."""

import json
import math
from functools import lru_cache
from pathlib import Path

import numpy as np

MODEL = "walkforward-1.0"
HORIZON = 5


def features(close):
    """Features at close t, label through t+5. No return at t+1 enters X[t]."""
    c = np.asarray(close, dtype=float)
    if not np.all(np.isfinite(c)) or (c <= 0).any():
        raise ValueError()
    r = np.diff(np.log(c))
    view = np.lib.stride_tricks.sliding_window_view
    X = []
    for period in (5, 20, 60):
        windows = view(r, period)[60 - period :]
        X.extend(
            [
                windows.sum(1),
                windows.std(1),
                c[60:] / view(c, period)[61 - period :].max(1) - 1,
            ]
        )
    future = view(c[61:], HORIZON)
    drop = (future.min(1) / c[60:-HORIZON] <= 0.95).astype(float)
    vol = view(r[60:], HORIZON).std(1) * np.sqrt(252) * 100
    return np.column_stack(X), drop, vol


def fit(train, binary, vol, test):
    center = train.mean(0)
    scale = np.maximum(1e-6, train.std(0))

    def design(x):
        return np.c_[np.ones(len(x)), np.clip((x - center) / scale, -5, 5)]

    x, z = design(train), design(test)
    reg = 10 * np.eye(x.shape[1])
    reg[0, 0] = 1e-6

    def sigmoid(t):
        return 1 / (1 + np.exp(-np.clip(t, -25, 25)))

    w = np.zeros(x.shape[1])
    for _ in range(12):
        p = sigmoid(x @ w)
        h = x.T @ (x * (p * (1 - p))[:, None]) + reg
        step = np.linalg.solve(h, x.T @ (p - binary) + reg @ w)
        w -= step
        if np.max(abs(step)) < 1e-6:
            break
    b = np.linalg.solve(x.T @ x + reg, x.T @ vol)
    return sigmoid(z @ w), np.maximum(0, z @ b)


def brier(y, p):
    return float(np.mean((y - p) ** 2))


def market(rows):
    if len(rows) < 420:
        return {
            "available": False,
            "reason": "Для проверки нужно 420 закрытых дневных свечей.",
            "count": len(rows),
        }
    if any(a[0] >= b[0] for a, b in zip(rows, rows[1:])):
        raise ValueError("unsorted")
    x, y, v = features([r[2] for r in rows])
    n = len(y)
    split = int(0.6 * n)
    hold = int(0.8 * n)
    # Purge the five forward sessions between targets and the next segment.
    end = split - HORIZON
    if y[:end].sum() < 8 or y[:end].mean() >= 0.95:
        return {
            "available": False,
            "reason": "Недостаточно эпизодов просадки в обучении.",
            "count": len(rows),
        }
    a, b = fit(x[:end], y[:end], v[:end], x[split : hold - HORIZON])
    labels = y[split : hold - HORIZON]
    choose = brier(labels, a) < brier(labels, y[:end].mean())
    vol_sel = np.mean(abs(v[split : hold - HORIZON] - b)) < np.mean(
        abs(v[split : hold - HORIZON] - v[:end].mean())
    )
    end = hold - HORIZON
    p, est = fit(x[:end], y[:end], v[:end], x[hold:n])
    actual = y[hold:]
    baseline = brier(actual, y[:end].mean())
    trial = brier(actual, p)
    if not choose:
        p = np.full(len(p), y[:end].mean())
    if not vol_sel:
        est = np.full(len(est), v[:end].mean())
    current, vol = fit(x[:n], y, v, x[-1:])
    prob = float(current[0]) if choose else float(y.mean())
    sigma = float(vol[0]) if vol_sel else float(v.mean())
    errors = v[hold:] - est
    lo, hi = np.quantile(errors, [0.1, 0.9])
    drift = np.max(
        np.abs(x[-60:].mean(0) - x[:end].mean(0)) / np.maximum(1e-6, x[:end].std(0))
    )
    # Paired moving-block differences retain the dependence of adjacent targets.
    diff = (actual - p) ** 2 - (actual - y[:end].mean()) ** 2
    offsets = np.random.default_rng(42).integers(
        len(actual), size=(300, math.ceil(len(actual) / 10))
    )
    idx = ((offsets[:, :, None] + np.arange(10)) % len(actual)).reshape(300, -1)[
        :, : len(actual)
    ]
    ci = np.quantile(diff[idx].mean(1), [0.025, 0.975])
    return dict(
        available=True,
        version=MODEL,
        asof=rows[-1][0],
        horizon=HORIZON,
        count=len(rows),
        probability=round(prob, 5),
        volatility=round(sigma, 2),
        band=[round(max(0, sigma + float(e)), 2) for e in (lo, hi)],
        method="logistic" if choose else "frequency",
        volatility_method="ridge" if vol_sel else "mean",
        drift=round(float(drift), 3),
        drift_alarm=bool(drift > 1.5),
        validation=dict(
            start=rows[60 + hold][0],
            end=rows[-1][0],
            n=len(actual),
            events=int(actual.sum()),
            brier=round(brier(actual, p), 6),
            candidate=round(trial, 6),
            baseline=round(baseline, 6),
            better=bool(ci[1] < 0),
            interval=[round(float(t), 6) for t in ci],
            volatility_mae=round(float(np.abs(errors).mean()), 2),
            mean_probability=round(float(p.mean()), 5),
            frequency=round(float(actual.mean()), 5),
        ),
    )


@lru_cache(maxsize=384)
def from_file(filename, revision):
    data = json.loads(Path(filename).read_bytes())
    rows = data["bars"] if isinstance(data, dict) else data
    return market(rows)


def fundamentals(series):
    """Small-sample scenario, per standard. Use only consecutive annual reports."""
    if not series:
        return {}
    years = {r["year"]: r["values"] for r in series}
    last = max(years)
    scenarios = {}
    for k in ("revenue", "profit", "debt"):
        seq = {y: v[k] for y, v in years.items() if k in v}
        if last not in seq:
            continue
        transitions = [
            (seq[y] - seq[y - 1]) / abs(seq[y - 1])
            for y in sorted(seq)
            if y - 1 in seq and seq[y - 1] and (k == "profit" or seq[y - 1] > 0)
        ]
        if len(transitions) < 2:
            continue
        rates = np.asarray(transitions)
        current = seq[last]

        def predict(r, base=current):
            return round(float(base + abs(base) * r), 2)

        scenarios[k] = dict(
            value=predict(np.median(rates)),
            low=predict(rates.min()),
            high=predict(rates.max()),
            observations=len(rates),
            declines=int((rates < 0).sum()),
            from_year=last,
            year=last + 1,
        )
    return scenarios
