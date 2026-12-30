"""Rebuild empty storage services in a disposable, uniquely named Compose project."""

import secrets
import subprocess
import sys
from pathlib import Path

from recovery import verify

base = Path(sys.argv[1]).resolve()
verify(base)
prefix = ["docker", "compose", "-p", "finagent-dr-" + secrets.token_hex(8)]


def compose(*args):
    subprocess.run(prefix + list(args), check=True)


try:
    compose(
        "up", "--no-build", "-d", "--wait", "warehouse", "objects", "vectors", "cache"
    )
    compose("run", "--rm", "--no-deps", "grants")
    compose(
        "run",
        "--no-deps",
        "--rm",
        "-v",
        f"{base}:/app/.cache:ro",
        "jobs",
        "python",
        "-c",
        """
from finagent.publish import publish
from finagent.search import Search
import json
a=publish()
if a['documents']!=6 or a['vectors']!=4404 or a['statements']!=56:raise ValueError(a)
s=Search()
if not s.rank('расходы на персонал',s.items[0]['doc'])['rerank']:raise ValueError('Retrieval failed')
print('Restored and queried',a)
""",
    )
finally:
    compose("down", "--volumes")
