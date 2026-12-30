"""Generate local trust material. Parent is private, containers mount only their own leaf."""

import os
import subprocess
from pathlib import Path

root = Path(".runtime")
root.mkdir(exist_ok=True, mode=0o700)
root.chmod(0o700)
p = root / "tls"
p.mkdir(exist_ok=True)
os.chdir(p)


def ssl(*args):
    subprocess.run(["openssl", *args], check=True, stderr=subprocess.PIPE)


if not Path("ca.crt").exists():
    Path("ca.conf").write_text(
        "[req]\ndistinguished_name=dn\nprompt=no\nx509_extensions=ext\n[dn]\nCN=FinAgent local CA\n[ext]\nbasicConstraints=critical,CA:TRUE\nsubjectKeyIdentifier=hash\nkeyUsage=critical,keyCertSign,cRLSign\n"
    )
    ssl(
        "req",
        "-new",
        "-x509",
        "-newkey",
        "rsa:3072",
        "-nodes",
        "-days",
        "1825",
        "-config",
        "ca.conf",
        "-keyout",
        "ca.key",
        "-out",
        "ca.crt",
    )
    Path("ca.key").chmod(0o600)
for name in "api jobs objects vectors warehouse airdb cache mlflow prometheus airflow grafana operations identity".split():
    d = Path(name)
    d.mkdir(exist_ok=True)
    cert = d / "public.crt"
    key = d / "private.key"
    if (
        cert.exists()
        and subprocess.run(
            ["openssl", "x509", "-in", cert, "-checkend", "2592000", "-noout"],
            stdout=subprocess.DEVNULL,
        ).returncode
        == 0
    ):
        continue
    Path("ext").write_text(
        "basicConstraints=critical,CA:FALSE\nsubjectKeyIdentifier=hash\nauthorityKeyIdentifier=keyid:always\nkeyUsage=critical,digitalSignature,keyEncipherment\nextendedKeyUsage=serverAuth\nsubjectAltName=DNS:"
        + name
        + ",DNS:localhost,IP:127.0.0.1\n"
    )
    ssl(
        "req",
        "-new",
        "-newkey",
        "rsa:2048",
        "-nodes",
        "-subj",
        "/CN=" + name,
        "-out",
        "leaf.csr",
        "-keyout",
        key,
    )
    ssl(
        "x509",
        "-req",
        "-in",
        "leaf.csr",
        "-CA",
        "ca.crt",
        "-CAkey",
        "ca.key",
        "-CAcreateserial",
        "-days",
        "180",
        "-sha256",
        "-extfile",
        "ext",
        "-out",
        cert,
    )
    key.chmod(0o644)
