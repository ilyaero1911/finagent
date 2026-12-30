"""Loopback-only Keycloak login check, including authorization and logout."""

import html
import re
from pathlib import Path
from urllib.parse import urlparse

import requests

env = dict(x.split("=", 1) for x in Path(".env").read_text().splitlines() if "=" in x)
base = "https://127.0.0.1:" + env.get("API_PORT", "8765")
s = requests.Session()
s.verify = ".runtime/tls/ca.crt"
s.trust_env = False


def call(method, url, expected, **kwargs):
    p = urlparse(url)
    if (
        p.scheme != "https"
        or p.hostname != "127.0.0.1"
        or p.port not in (8443, urlparse(base).port)
    ):
        raise RuntimeError("Unexpected redirect")
    r = s.request(method, url, allow_redirects=False, timeout=15, **kwargs)
    if r.status_code not in expected:
        raise RuntimeError(f"{p.path} returned {r.status_code}")
    return r


r = call("GET", base + "/sso/start", [303])
r = call("GET", r.headers["Location"], [200])
url = html.unescape(re.search(r'<form[^>]*action="([^"]+)"', r.text).group(1))
if urlparse(url).port != 8443:
    raise RuntimeError("Invalid identity provider")
r = call(
    "POST",
    url,
    [302, 303],
    data={
        "username": "researcher",
        "password": Path(".runtime/sso-password").read_text(),
    },
)
r = call("GET", r.headers["Location"], [303])
call("GET", base + "/api/data", [200])
call("GET", base + "/api/admin", [403])
call("POST", base + "/sso/logout", [204])
call("GET", base + "/api/data", [401])
print("PASS Keycloak PKCE, analyst access, admin denied and local logout")
