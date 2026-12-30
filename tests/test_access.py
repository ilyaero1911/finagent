import time
from types import SimpleNamespace

import pytest

from finagent.access import identity, required


def test_policy(monkeypatch):
    monkeypatch.setenv("LOCAL_LOGIN", "true")
    monkeypatch.setenv("VIEWER_PASSWORD", "sample")
    assert identity("Basic dmlld2VyOnNhbXBsZQ==") == ("viewer", "viewer")
    assert identity("Basic !!!!") is None
    monkeypatch.setenv("LOCAL_LOGIN", "false")
    assert identity("Basic dmlld2VyOnNhbXBsZQ==") is None
    assert required("/api/ask/") == "analyst"
    assert required("/metrics") == "admin"


def test_oidc(monkeypatch):
    jwt = pytest.importorskip("jwt")
    from cryptography.hazmat.primitives.asymmetric import rsa

    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    monkeypatch.setenv("OIDC_ISSUER", "https://id.test")
    monkeypatch.setenv("OIDC_JWKS", "https://id.test/jwks")
    monkeypatch.setenv("OIDC_AUDIENCE", "finagent")
    monkeypatch.setattr(
        "finagent.access.keys",
        lambda url: SimpleNamespace(
            get_signing_key_from_jwt=lambda token: SimpleNamespace(key=key.public_key())
        ),
    )
    now = int(time.time())

    def token(**kw):
        claims = dict(
            iss="https://id.test",
            aud="finagent",
            sub="analyst1",
            iat=now,
            exp=now + 120,
            roles=["finagent-analyst"],
        )
        return "Bearer " + jwt.encode({**claims, **kw}, key, algorithm="RS256")

    assert identity(token())[1] == "analyst"
    for changed in [
        dict(exp=now - 1),
        dict(roles=["admin"]),
        dict(aud="other"),
        dict(iss="https://other.test"),
    ]:
        assert identity(token(**changed)) is None


def test_feed_health(monkeypatch):
    from finagent import sources, status, quotes
    monkeypatch.setattr(quotes,"board",lambda:{"items":[]})

    state = {k: dict(mode="filing", checked=sources.now()) for k in ("AAPL", "MSFT")}
    state["news"] = dict(mode="feed", checked="2020-01-01T00:00:00+00:00")
    state["X5"] = dict(mode="archive", error="timeout", checked=sources.now())
    monkeypatch.setattr(status, "sources", lambda: state)
    assert status.feed_health() == dict(sec=True, moex=False, cbr=False)
