"""Long-only portfolio simulations using aligned MOEX closing prices."""

import numpy as np
from scipy.optimize import minimize

from .filings import read
from .sources import RU


def prices(t):
    if t not in RU:
        raise ValueError("Нет бумаги на TQBR")
    data = read("daily-" + t, {})
    if data.get("ticker") != t:
        raise ValueError("Нет дневного архива " + t)
    return {r[0]: r[2] for r in data["bars"]}


def optimize(cov, mu, method, target=None):
    n = len(mu)
    start = np.ones(n) / n
    if method == "equal":
        return start

    def objective(w):
        var = w @ cov @ w
        if method == "parity":
            part = w * (cov @ w) / max(var, 1e-14)
            return ((part - 1 / n) ** 2).sum()
        if method == "sharpe":
            return -(mu @ w) / np.sqrt(max(var, 1e-14))
        return var

    rules = [dict(type="eq", fun=lambda w: w.sum() - 1)]
    if target is not None:
        rules.append(dict(type="eq", fun=lambda w: mu @ w - target))
    sol = minimize(
        objective,
        start,
        method="SLSQP",
        bounds=[(0, 1)] * n,
        constraints=rules,
        options={"ftol": 1e-10, "maxiter": 250},
    )
    if not sol.success:
        raise ValueError("Оптимизация не сошлась. Измените период или набор бумаг.")
    return sol.x


def path(r, w, fee):
    # Buy at the initial close and restore target weights every 21 observations.
    holdings = w.copy() * (1 - fee)
    values = [1.0]
    costs = fee
    for i, ret in enumerate(r):
        if i and i % 21 == 0:
            wealth = holdings.sum()
            charge = np.abs(holdings - wealth * w).sum() * fee
            holdings = (wealth - charge) * w
            costs += charge
        holdings *= 1 + ret
        values.append(float(holdings.sum()))
    return np.array(values), float(costs * 100)


def stats(v):
    r = np.diff(v) / v[:-1]
    sigma = r.std()
    downside = np.sqrt(np.minimum(0, r).dot(np.minimum(0, r)) / len(r))
    q = np.quantile(r, 0.05)
    return dict(
        total=100 * (v[-1] - 1),
        vol=sigma * np.sqrt(252) * 100,
        sharpe=float(r.mean() * np.sqrt(252) / sigma) if sigma else None,
        sortino=float(r.mean() * np.sqrt(252) / downside) if downside else None,
        maxdd=100 * (v / np.maximum.accumulate(v) - 1).min(),
        var=-q * 100,
        cvar=-r[r <= q].mean() * 100,
    )


def garch(r):
    # Gaussian quasi-likelihood, stationary GARCH(1,1) with variance targeting.
    u = (r - r.mean()) * 100
    v = max(float(u.var()), 1e-9)

    def variance(params):
        a, b = params
        out = [v]
        for x in u:
            out.append(v * (1 - a - b) + a * x * x + b * out[-1])
        return np.maximum(out, 1e-9)

    def loss(params):
        s = variance(params)[:-1]
        return (np.log(s) + u * u / s).mean()

    fit = minimize(
        loss,
        [0.08, 0.88],
        bounds=[(0, 0.99), (0, 0.99)],
        constraints=[dict(type="ineq", fun=lambda z: 0.999 - sum(z))],
        method="SLSQP",
    )
    if not fit.success:
        return None
    return float(np.sqrt(252 * variance(fit.x)[-1]))


def simulate(symbols, weights, method, window, fee):
    if (
        len(set(symbols)) != len(symbols)
        or len(weights) != len(symbols)
        or sum(weights) <= 0
    ):
        raise ValueError("Нужны разные бумаги и положительная сумма весов")
    series = [prices(t) for t in symbols]
    dates = sorted(set.intersection(*(set(d) for d in series)))[-window - 1 :]
    if len(dates) < 180:
        raise ValueError("Нужно от 180 общих торговых дат")
    p = np.array([[d[k] for d in series] for k in dates], float)
    r = p[1:] / p[:-1] - 1
    split = int(0.7 * len(r))
    train, test = r[:split], r[split:]
    if (train.std(0) < 1e-8).any() or (p <= 0).any() or not np.isfinite(r).all():
        raise ValueError("Нет вариации цен или некорректная серия")
    mu = train.mean(0) * 252
    cov = np.cov(train.T) * 252 + np.eye(len(symbols)) * 1e-8
    w = (
        np.array(weights) / sum(weights)
        if method == "manual"
        else optimize(cov, mu, method)
    )
    frontier = []
    for target in np.linspace(mu @ optimize(cov, mu, "min"), mu.max(), 14):
        try:
            a = optimize(cov, mu, "min", target)
        except ValueError:
            continue
        frontier.append([float(np.sqrt(a @ cov @ a) * 100), float(a @ mu * 100)])
    nav, costs = path(test, w, fee / 10000)
    base, _ = path(test, np.ones_like(w) / len(w), fee / 10000)
    # Bootstrap joint returns in 5-session blocks to preserve cross-asset dependence.
    rng = np.random.default_rng(42)
    idx = (rng.integers(len(r), size=(3000, 4, 1)) + np.arange(5)) % len(r)
    sim = (1 + (r @ w)[idx]).prod(axis=(1, 2))
    return dict(
        symbols=symbols,
        weights=w.tolist(),
        start=dates[0],
        dates=dates[split:],
        nav=nav.tolist(),
        base=base.tolist(),
        stats=stats(nav),
        benchmark=stats(base),
        cov=np.corrcoef(train.T).tolist(),
        frontier=frontier,
        fees=costs,
        projection=((np.quantile(sim, [0.05, 0.5, 0.95]) - 1) * 100).tolist(),
        garch=garch(r @ w),
        point=[float(np.sqrt(w @ cov @ w) * 100), float(mu @ w * 100)],
    )
