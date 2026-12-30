"""Generate a private, loopback-only Keycloak realm and OAuth public client."""

import json
import os
import secrets
from pathlib import Path

root = Path(".runtime")
env = dict(x.split("=", 1) for x in Path(".env").read_text().splitlines() if "=" in x)
port = int(env.get("API_PORT", 8765))
realm = root / "realm.json"
pwd = root / "sso-password"
if not pwd.exists():
    with pwd.open("x") as f:
        os.chmod(pwd, 0o600)
        f.write(secrets.token_urlsafe(27))
if not realm.exists():
    doc = dict(
        realm="finagent",
        enabled=True,
        sslRequired="all",
        bruteForceProtected=True,
        registrationAllowed=False,
        roles={
            "realm": [
                {"name": "finagent-" + role} for role in ["viewer", "analyst", "admin"]
            ]
        },
        users=[
            dict(
                username="researcher",
                enabled=True,
                emailVerified=True,
                firstName="Local",
                lastName="Analyst",
                email="researcher@example.invalid",
                realmRoles=["finagent-analyst"],
                credentials=[
                    dict(type="password", value=pwd.read_text(), temporary=False)
                ],
            )
        ],
        clients=[
            dict(
                clientId="terminal",
                enabled=True,
                publicClient=True,
                protocol="openid-connect",
                standardFlowEnabled=True,
                directAccessGrantsEnabled=False,
                redirectUris=[f"https://127.0.0.1:{port}/sso/return"],
                attributes={"pkce.code.challenge.method": "S256"},
                protocolMappers=[
                    {
                        "name": "finagent roles",
                        "protocol": "openid-connect",
                        "protocolMapper": "oidc-usermodel-realm-role-mapper",
                        "config": {
                            "multivalued": "true",
                            "claim.name": "roles",
                            "jsonType.label": "String",
                            "id.token.claim": "true",
                            "access.token.claim": "true",
                        },
                    }
                ],
            )
        ],
    )
    realm.write_text(json.dumps(doc))
