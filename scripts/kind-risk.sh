#!/bin/bash
set -euo pipefail
: "${KUBECONFIG:?Use a dedicated local kubeconfig}"
if ! kind get clusters | grep -Fxq finagent; then
  kind create cluster --name finagent --kubeconfig "$KUBECONFIG" --wait 150s
fi
k(){ kubectl --context kind-finagent "$@"; }
mkdir -p .runtime/risk-secret
chmod 700 .runtime/risk-secret
python3 - <<'PY'
from pathlib import Path
import secrets
key=Path(".runtime/risk-secret/token")
if not key.exists():
    with key.open("x") as f:f.write(secrets.token_hex(32))
key.chmod(0o444)
PY
docker build -q -f infra/k8s/Dockerfile -t finagent-risk:r1 .
kind load docker-image finagent-risk:r1 --name finagent
k create namespace finagent --dry-run=client -o yaml | k apply -f -
k -n finagent create secret generic risk-key --from-file=token=.runtime/risk-secret/token --dry-run=client -o yaml | k apply -f -
k apply -f infra/k8s/risk.yaml
k -n finagent rollout status deployment/risk --timeout=100s
k -n finagent get pods
