"""Run a verified private snapshot at most weekly on local Enterprise startup."""

import subprocess
import sys
import time
from pathlib import Path
from filelock import FileLock, Timeout

root = Path(".runtime").resolve()
marker = root / "last-backup"


def due():
    return not marker.exists() or time.time() - marker.stat().st_mtime > 604800


if __name__ == "__main__" and due():
    if "--background" in sys.argv:
        with (root / "backup.log").open("a") as log:
            subprocess.Popen(
                [sys.executable, __file__],
                stdin=subprocess.DEVNULL,
                stdout=log,
                stderr=log,
                start_new_session=True,
            )
    else:
        try:
            with FileLock(str(marker) + ".lock", timeout=0):
                if due():
                    subprocess.run(
                        [sys.executable, "scripts/encrypted.py"],
                        check=True,
                        timeout=3600,
                    )
                    marker.touch(mode=0o600)
        except Timeout:
            pass
