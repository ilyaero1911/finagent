"""Annual RAS experiment. One observation per entity, feature year and metric."""

import numpy as np
from .research import directory, statements
from .sources import save, now


def train():
    from catboost import CatBoostRegressor
    from lightgbm import LGBMRegressor

    firms = {m["inn"]: t for t, m in directory().items() if m.get("inn")}
    data = {}
    for inn, t in sorted(firms.items()):
        for row in statements(t, inn):
            if row["standard"] == "РСБУ" and row["values"].get("assets", 0) > 0:
                data[inn, row["year"]] = row["values"]
    result = {}
    if not data:
        return result
    year = max(y for _, y in data)
    for field in ("revenue", "profit", "debt"):
        obs = []
        for (inn, y), v in data.items():
            if field not in v:
                continue
            base = v["assets"]
            features = [np.log1p(base)] + [
                v.get(k, np.nan) / base
                for k in ("revenue", "profit", "cash", "equity", "debt", "ca", "cl")
            ]
            nxt = data.get((inn, y + 1), {}).get(field)
            if nxt is not None or y == year:
                obs.append((inn, y, features, v[field], base, nxt))

        def fit(limit, kind):
            train = [r for r in obs if r[1] < limit and r[5] is not None]
            test = [r for r in obs if r[1] == limit]
            if len(train) < 20 or len(test) < 5:
                return None
            x = np.array([r[2] for r in train])
            target = np.array([(r[5] - r[3]) / r[4] for r in train])
            if kind == "CatBoost":
                model = CatBoostRegressor(
                    iterations=45,
                    depth=3,
                    random_seed=42,
                    thread_count=2,
                    loss_function="MAE",
                    verbose=False,
                    allow_writing_files=False,
                )
            else:
                model = LGBMRegressor(
                    n_estimators=35,
                    num_leaves=5,
                    min_child_samples=6,
                    objective="mae",
                    verbosity=-1,
                    random_state=42,
                    n_jobs=2,
                )
            model.fit(x, target)
            estimates = model.predict(np.array([r[2] for r in test]))
            records = []
            for row, delta in zip(test, estimates):
                inn, y, _, v, scale, actual = row
                pred = v + scale * float(delta)
                if field != "profit":
                    pred = max(0, pred)
                records.append((inn, v, pred, actual))
            return records

        checks = {}
        for y in (year - 2, year - 1):
            for kind in ("CatBoost", "LightGBM"):
                values = fit(y, kind)
                if not values:
                    continue
                a = np.array([r[1:] for r in values])
                checks.setdefault(
                    y + 1,
                    {"n": len(values), "base": float(abs(a[:, 0] - a[:, 2]).mean())},
                )[kind] = float(abs(a[:, 1] - a[:, 2]).mean())
        if len(checks) != 2:
            continue
        choice = min(
            ["base", "LightGBM", "CatBoost"], key=lambda k: checks[year - 1][k]
        )
        active = choice if checks[year][choice] < checks[year]["base"] else "base"
        projected = fit(year, active if active != "base" else "CatBoost")
        if not projected:
            continue
        result[field] = dict(
            year=year + 1,
            checks=checks,
            candidate=choice,
            active=active,
            estimates={
                inn: round(v if active == "base" else pred, 2)
                for inn, v, pred, _ in projected
            },
        )
    if result:
        save("annual-models", dict(at=now(), items=result))
    return {k: (v["active"], v["checks"]) for k, v in result.items()}


if __name__ == "__main__":
    print(train())
