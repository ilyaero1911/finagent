"""Loopback Keycloak login with authorization code + PKCE, shared Redis sessions."""

import base64
import hashlib
import json
import os
import secrets
import ssl
import time
from functools import lru_cache
from urllib.parse import urlencode

import jwt
import requests
from fastapi import HTTPException, Request
from fastapi.responses import RedirectResponse

ISSUER = "https://127.0.0.1:8443/realms/finagent"
INTERNAL = "https://identity:8443/realms/finagent/protocol/openid-connect/"
CA = "/ca.crt"
STATE = "__Host-fa-state"
COOKIE = "__Host-fa-session"


@lru_cache(maxsize=1)
def signer():
    return jwt.PyJWKClient(
        INTERNAL + "certs", ssl_context=ssl.create_default_context(cafile=CA), timeout=6
    )


def role(token, nonce):
    claims = jwt.decode(
        token,
        signer().get_signing_key_from_jwt(token).key,
        algorithms=["RS256"],
        issuer=ISSUER,
        audience="terminal",
        options={"require": ["exp", "iat", "sub", "nonce", "roles"]},
    )
    if (
        claims["nonce"] != nonce
        or not isinstance(claims["roles"], list)
        or claims.get("azp", "terminal") != "terminal"
    ):
        raise ValueError()
    for name in ["admin", "analyst", "viewer"]:
        if "finagent-" + name in claims["roles"]:
            return [hashlib.sha256(claims["sub"].encode()).hexdigest()[:16], name], min(
                900, int(claims["exp"] - time.time())
            )
    raise ValueError()


def resolve(cache, cookie):
    if not cookie or len(cookie) > 80:
        return None
    data = cache.get("session:" + cookie)
    return json.loads(data) if data else None


def register(app, cache):
    callback = "https://127.0.0.1:" + os.environ["SSO_PORT"] + "/sso/return"

    @app.get("/sso/start", include_in_schema=False)
    def start():
        state, nonce, verifier = [secrets.token_urlsafe(40) for _ in range(3)]
        challenge = (
            base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest())
            .decode()
            .rstrip("=")
        )
        cache.setex("login:" + state, 300, json.dumps([nonce, verifier]))
        params = dict(
            response_type="code",
            scope="openid",
            client_id="terminal",
            redirect_uri=callback,
            state=state,
            nonce=nonce,
            code_challenge=challenge,
            code_challenge_method="S256",
        )
        r = RedirectResponse(
            ISSUER + "/protocol/openid-connect/auth?" + urlencode(params), 303
        )
        r.set_cookie(
            STATE, state, secure=True, httponly=True, samesite="lax", max_age=300
        )
        return r

    @app.get("/sso/return", include_in_schema=False)
    def finish(request: Request, state: str, code: str):
        if not secrets.compare_digest(
            request.cookies.get(STATE, "").encode(), state.encode()
        ):
            raise HTTPException(403)
        pending = cache.getdel("login:" + state)
        if not pending:
            raise HTTPException(403)
        nonce, verifier = json.loads(pending)
        try:
            response = requests.post(
                INTERNAL + "token",
                data=dict(
                    grant_type="authorization_code",
                    code=code,
                    code_verifier=verifier,
                    client_id="terminal",
                    redirect_uri=callback,
                ),
                verify=CA,
                timeout=8,
                allow_redirects=False,
            )
            response.raise_for_status()
            principal, ttl = role(response.json()["id_token"], nonce)
            if ttl <= 0:
                raise ValueError()
        except (
            requests.RequestException,
            jwt.PyJWTError,
            ValueError,
            KeyError,
            TypeError,
        ):
            raise HTTPException(403, "SSO denied") from None
        session = secrets.token_urlsafe(40)
        cache.setex("session:" + session, ttl, json.dumps(principal))
        r = RedirectResponse("/", 303)
        r.delete_cookie(STATE, secure=True)
        r.set_cookie(
            COOKIE, session, secure=True, httponly=True, samesite="lax", max_age=ttl
        )
        return r

    @app.post("/sso/logout", include_in_schema=False)
    def logout(request: Request):
        from fastapi.responses import Response

        cache.delete("session:" + request.cookies.get(COOKIE, ""))
        r = Response(status_code=204)
        r.delete_cookie(COOKIE, secure=True)
        return r
