"""Access policies for the HTTPS deployment."""

import base64
import hashlib
import json
import logging
import os
import secrets
import time
from functools import lru_cache

from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool

roles = ("viewer", "analyst", "admin")
log = logging.getLogger("uvicorn.error")


@lru_cache(maxsize=1)
def keys(url):
    import ssl

    import certifi
    import jwt

    return jwt.PyJWKClient(
        url,
        timeout=4,
        lifespan=300,
        ssl_context=ssl.create_default_context(cafile=certifi.where()),
    )


def identity(header):
    scheme, _, value = header.partition(" ")
    if scheme.lower() == "basic" and os.getenv("LOCAL_LOGIN") == "true":
        try:
            user, _, password = (
                base64.b64decode(value, validate=True).decode("ascii").partition(":")
            )
            if (
                user in roles
                and password
                and secrets.compare_digest(
                    password, os.environ.get(user.upper() + "_PASSWORD", "")
                )
            ):
                return user, user
        except ValueError:
            pass
    if scheme.lower() == "bearer" and len(value) <= 8192:
        import jwt

        issuer = os.getenv("OIDC_ISSUER", "")
        url = os.getenv("OIDC_JWKS", "")
        audience = os.getenv("OIDC_AUDIENCE", "")
        if (
            not issuer.startswith("https://")
            or not url.startswith("https://")
            or not audience
        ):
            return
        try:
            if jwt.get_unverified_header(value).get("alg") != "RS256":
                return
            key = keys(url).get_signing_key_from_jwt(value).key
            claims = jwt.decode(
                value,
                key,
                algorithms=["RS256"],
                issuer=issuer,
                audience=audience,
                options={"require": ["exp", "iat", "sub", "aud", "iss"]},
            )
            groups = claims.get("roles", [])
            if isinstance(groups, list) and claims["sub"]:
                for role in reversed(roles):
                    if "finagent-" + role in groups:
                        return hashlib.sha256(claims["sub"].encode()).hexdigest()[
                            :16
                        ], role
        except (jwt.PyJWTError, ValueError, TypeError):
            pass


def required(path):
    if path in (
        "/api/admin",
        "/api/audit",
        "/metrics",
        "/docs",
        "/redoc",
        "/openapi.json",
        "/docs/oauth2-redirect",
    ):
        return "admin"
    if path.startswith(("/api/live/", "/api/ask", "/api/company", "/api/studio")):
        return "analyst"
    return "viewer"


async def authorize(request, call_next):
    path = request.url.path
    if path in ("/api/health", "/api/ready"):
        return await call_next(request)
    if path == "/metrics" and os.getenv("SCRAPE_PASSWORD"):
        value = (
            "Basic "
            + base64.b64encode(
                ("scrape:" + os.environ["SCRAPE_PASSWORD"]).encode()
            ).decode()
        )
        if secrets.compare_digest(
            request.headers.get("authorization", "").encode(), value.encode()
        ):
            return await call_next(request)
    if path in ("/sso/start", "/sso/return"):
        response = await call_next(request)
        response.headers.update(
            {"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"}
        )
        return response
    if not request.headers.get("authorization") and os.getenv("SSO_PORT"):
        from .sso import COOKIE, resolve

        result = await run_in_threadpool(
            resolve, request.app.state.cache, request.cookies.get(COOKIE)
        )
    else:
        result = await run_in_threadpool(
            identity, request.headers.get("authorization", "")
        )
    who, role = result or ("anonymous", "none")
    origin = request.headers.get("origin")
    if not result:
        response = JSONResponse(
            {"detail": "Login required"},
            401,
            headers={
                "WWW-Authenticate": 'Basic realm="FinAgent"'
                if os.getenv("LOCAL_LOGIN") == "true"
                else "Bearer"
            },
        )
    elif (
        roles.index(role) < roles.index(required(path))
        or (origin and origin != str(request.base_url).rstrip("/"))
        or request.headers.get("sec-fetch-site") == "cross-site"
    ):
        response = JSONResponse({"detail": "Forbidden"}, 403)
    else:
        request.state.principal=who
        response = await call_next(request)
    if (
        (path.startswith("/api/studio/") and request.method == "POST")
        or path.startswith("/api/")
        and path.split("/")[2]
        in (
            "ask",
            "company",
            "research",
            "admin",
            "live",
        )
    ):
        from .operations import audit

        try:
            await run_in_threadpool(
                audit,
                who,
                role,
                request.method,
                path.split("/")[2],
                response.status_code,
            )
        except OSError:
            log.error("audit write unavailable")
    response.headers.update(
        {
            "X-Content-Type-Options": "nosniff",
            "X-Frame-Options": "DENY",
            "Referrer-Policy": "no-referrer",
            "Cache-Control": "private, no-store",
        }
    )
    log.info(
        json.dumps(
            dict(
                event="authorization",
                ts=int(time.time()),
                principal=who,
                role=role,
                method=request.method,
                resource=path.split("/")[:3],
                status=response.status_code,
            )
        )
    )
    return response
