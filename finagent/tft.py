"""Compact Temporal Fusion Transformer for price-return quantiles, trained offline."""

import hashlib
import json

import numpy as np

from .sources import LIVE, now, save

L = 24
H = 10
Q = [0.1, 0.5, 0.9]


def samples(bars):
    a = np.asarray([r[1:5] for r in bars], dtype=np.float64)
    if not np.isfinite(a).all() or a.min() <= 0:
        raise ValueError("Invalid price")
    if np.any(a[:, 2] > np.min(a[:, :2], axis=1)) or np.any(
        a[:, 3] < np.max(a[:, :2], axis=1)
    ):
        raise ValueError("Invalid candle")
    dates = np.asarray([r[0] for r in bars], dtype="datetime64[D]")
    if np.isnat(dates).any() or np.any(np.diff(dates) <= np.timedelta64(0, "D")):
        raise ValueError("Unsorted")
    c = a[:, 1]
    change = np.diff(np.log(c)) * 100
    feats = np.stack(
        [
            change,
            abs(change),
            100 * np.log(a[1:, 3] / a[1:, 2]),
            100 * np.log(a[1:, 0] / c[:-1]),
        ],
        1,
    ).clip(-20, 20)
    x = np.lib.stride_tricks.sliding_window_view(feats, L, axis=0).transpose(0, 2, 1)
    target = 100 * (
        np.lib.stride_tricks.sliding_window_view(c[L + 1 :], H) / c[L:-H, None] - 1
    )
    return dates[L:-H], dates[L + H :], x[:-H], target, x[-1]


def architecture(width=16):
    import torch
    from torch import nn

    class GRN(nn.Module):
        def __init__(self):
            super().__init__()
            self.net = nn.Sequential(
                nn.Linear(width, width),
                nn.ELU(),
                nn.Linear(width, 2 * width),
                nn.Dropout(0.08),
                nn.GLU(),
            )
            self.norm = nn.LayerNorm(width)

        def forward(self, x):
            return self.norm(x + self.net(x))

    class TFT(nn.Module):
        def __init__(self):
            super().__init__()
            self.static = nn.Embedding(64, width)
            self.selection = nn.Sequential(
                nn.Linear(4 + width, width), GRN(), nn.Linear(width, 4), nn.Softmax(-1)
            )
            self.embed = nn.ModuleList(
                nn.Sequential(nn.Linear(1, width), GRN()) for _ in range(4)
            )
            self.future = nn.Embedding(H, width)
            self.encoder = nn.LSTM(width, width, batch_first=True)
            self.decoder = nn.LSTM(width, width, batch_first=True)
            self.local = nn.Sequential(nn.Linear(width, 2 * width), nn.GLU())
            self.context = GRN()
            self.attn = nn.MultiheadAttention(width, 1, batch_first=True)
            self.fuse = GRN()
            self.head = nn.Linear(width, 3)
            self.register_buffer(
                "mask",
                torch.triu(torch.ones(H, L + H, dtype=torch.bool), diagonal=L + 1),
            )

        def forward(self, x, s):
            static = self.static(s)[:, None, :]
            select = self.selection(torch.cat([x, static.expand(-1, L, -1)], 2))
            past = sum(
                layer(x[:, :, i : i + 1]) * select[:, :, i : i + 1]
                for i, layer in enumerate(self.embed)
            )
            future = self.future.weight.unsqueeze(0).expand(len(x), -1, -1)
            enc, state = self.encoder(past)
            dec, _ = self.decoder(future, state)
            z = self.context(
                self.local(torch.cat([enc, dec], 1))
                + torch.cat([past, future], 1)
                + static
            )
            attention, _ = self.attn(
                z[:, L:], z, z, attn_mask=self.mask, need_weights=False
            )
            raw = self.head(self.fuse(attention + z[:, L:]))
            m = raw[:, :, 1]
            return torch.stack(
                [
                    m - nn.functional.softplus(raw[:, :, 0]),
                    m,
                    m + nn.functional.softplus(raw[:, :, 2]),
                ],
                -1,
            )

    return TFT()


def cut(days, end):
    dates = np.unique(days)
    a, b = dates[int(0.70 * len(dates))], dates[int(0.85 * len(dates))]
    return end < a, (days >= a) & (end < b), days >= b


def train():
    import copy

    import torch
    from safetensors.torch import save_file

    torch.manual_seed(47)
    torch.set_num_threads(3)
    rng = np.random.default_rng(47)
    names = json.loads((LIVE / "tqbr.json").read_bytes())["items"]
    sectors = sorted(set(x.get("sector") or "?" for x in names.values()))
    blocks = []
    latest = []
    digest = hashlib.sha256()
    for t, meta in sorted(names.items()):
        f = LIVE / f"daily-{t}.json"
        if not f.exists():
            continue
        d = json.loads(f.read_bytes())
        bars = d["bars"]
        if d["ticker"] != t or len(bars) < 420:
            continue
        sect = sectors.index(meta.get("sector") or "?")
        digest.update(json.dumps([t, sect, bars]).encode())
        days, end, x, y, last = samples(bars)
        # Keep a deterministic sample of origins for a bounded CPU training run.
        idx = np.arange(int(rng.integers(12)), len(x), 12)
        blocks.append((days[idx], end[idx], x[idx], y[idx], np.full(len(idx), sect)))
        latest.append((t, bars[-1][0], last, sect))
    days, end, x, y, s = [np.concatenate(col) for col in zip(*blocks)]
    tr, va, te = cut(days, end)
    if min(tr.sum(), va.sum(), te.sum()) < 100:
        raise ValueError("Not enough dates")
    print("Origins", tr.sum(), va.sum(), te.sum(), flush=True)
    net = architecture()
    opt = torch.optim.AdamW(net.parameters(), lr=0.004)
    q = torch.tensor(Q)
    xx = torch.tensor(x, dtype=torch.float32)
    ss = torch.tensor(s, dtype=torch.long)
    yy = torch.tensor(y, dtype=torch.float32)

    def loss(a, b):
        e = a.unsqueeze(-1) - b
        return torch.maximum(q * e, (q - 1) * e).mean()

    @torch.no_grad()
    def predict(idx):
        net.eval()
        return torch.cat(
            [net(xx[i], ss[i]) for i in np.array_split(idx, max(1, len(idx) // 256))]
        )

    best = float("inf")
    for epoch in range(5):
        net.train()
        order = rng.permutation(np.flatnonzero(tr))
        for start in range(0, len(order), 256):
            i = order[start : start + 256]
            opt.zero_grad()
            err = loss(yy[i], net(xx[i], ss[i]))
            err.backward()
            torch.nn.utils.clip_grad_norm_(net.parameters(), 1.0)
            opt.step()
        valid = loss(yy[va], predict(np.flatnonzero(va))).item()
        print(epoch, valid, flush=True)
        if valid < best:
            best = valid
            state = copy.deepcopy(net.state_dict())
    net.load_state_dict(state)
    pred = predict(np.flatnonzero(te))
    baseline = torch.quantile(yy[tr], q, dim=0).T
    test = loss(yy[te], pred).item()
    ref = loss(yy[te], baseline).item()
    if not np.isfinite(test):
        raise ValueError("Non-finite test")
    horizons = [1, 5, 10]
    metrics = {}
    for h in horizons:
        obs = yy[te, h - 1]
        est = pred[:, h - 1]
        metrics[h] = dict(
            coverage=float(((obs >= est[:, 0]) & (obs <= est[:, 2])).float().mean()),
            loss=loss(obs, est).item(),
            base=loss(obs, baseline[h - 1]).item(),
        )
    with torch.no_grad():
        final = net(
            torch.tensor(np.stack([v[2] for v in latest]), dtype=torch.float32),
            torch.tensor([v[3] for v in latest]),
        ).numpy()
    scores = {
        t: dict(day=d, bands={h: final[i, h - 1].round(4).tolist() for h in horizons})
        for i, (t, d, _, _) in enumerate(latest)
    }
    from .filings import read

    previous = read("tft", {})
    if len(scores) < max(1, 0.9 * len(previous.get("scores", {}))):
        raise ValueError("TFT coverage dropped by more than ten percent")
    rev = digest.hexdigest()
    folder = LIVE / "tft-weights"
    folder.mkdir(exist_ok=True, mode=0o700)
    save_file(
        state,
        str(folder / (rev + ".safetensors")),
        metadata={"sectors": json.dumps(sectors)},
    )
    result = dict(
        at=now(),
        revision=rev,
        train=int(tr.sum()),
        validation=int(va.sum()),
        test=int(te.sum()),
        start=str(days[te].min()),
        end=str(end[te].max()),
        loss=test,
        base=ref,
        horizons=metrics,
        scores=scores,
    )
    if previous.get("revision") and previous["revision"] != rev:
        save("tft-previous", previous)
    save("tft", result)
    for older in sorted(
        folder.glob("*.safetensors"), key=lambda p: p.stat().st_mtime, reverse=True
    )[3:]:
        older.unlink(missing_ok=True)
    print({k: v for k, v in result.items() if k != "scores"})


if __name__ == "__main__":
    train()
