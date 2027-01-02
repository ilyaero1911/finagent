"""Supervise MLX and periodically recompute news and TFT on this Mac."""

import json
import os
import subprocess
import sys
import time
from pathlib import Path

from filelock import FileLock, Timeout

from .filings import read
from .sources import now, save

ROOT = Path(".runtime/ai")


def start():
    if not (ROOT / "config.json").is_file():
        return
    with (ROOT / "worker.log").open("a") as out:
        subprocess.Popen(
            [sys.executable, "-m", "finagent.local_ai", "serve"],
            stdin=subprocess.DEVNULL,
            stdout=out,
            stderr=out,
            start_new_session=True,
        )


def serve():
    settings = json.loads((ROOT / "config.json").read_text())
    folder = Path(settings["folder"])
    llm = None
    process = None
    last = 0
    trained = ""
    task = ""
    retry_at = 0
    stop = ROOT / "stop"
    stop.unlink(missing_ok=True)
    env = dict(os.environ, HF_HUB_OFFLINE="1", TOKENIZERS_PARALLELISM="false")
    try:
        while not stop.exists():
            if llm is None or llm.poll() is not None:
                llm = subprocess.Popen(
                    [sys.executable, "-m", "finagent.local_ai", "model"], env=env
                )
            if process and process.poll() is not None:
                save(
                    "local-training",
                    dict(at=now(), ok=process.returncode == 0, task=task),
                )
                if task == "tft" and process.returncode:
                    trained = ""
                    retry_at = time.time() + 1800
                process = None
            if process is None:
                daily = read("daily-status", {})
                day = daily.get("at", "")[:10]
                if (
                    day
                    and time.time() >= retry_at
                    and trained != day
                    and daily.get("processed", 0) >= 100
                    and daily.get("processed") == daily.get("total")
                    and not daily.get("failed")
                ):
                    trained = day
                    if read("tft", {}).get("at", "")[:10] < day:
                        task = "tft"
                        process = subprocess.Popen(
                            [settings["python"], "-m", "finagent.tft"], env=env
                        )
                if process is None and time.time() - last >= 1200:
                    last = time.time()
                    task = "sentiment"
                    process = subprocess.Popen(
                        [settings["python"], "-m", "finagent.sentiment", str(folder)],
                        env=env,
                    )
            time.sleep(5)
    finally:
        for p in (process, llm):
            if p is not None and p.poll() is None:
                p.terminate()


if __name__ == "__main__":
    os.umask(0o077)
    ROOT.mkdir(exist_ok=True, parents=True, mode=0o700)
    action = sys.argv[1]
    if action == "configure":
        folder = Path(sys.argv[2]).resolve()
        interpreter = folder / ".venv/bin/python"
        if not interpreter.exists() or not all(
            (folder / n / "model.safetensors").exists()
            for n in ("qwen3", "finbert", "rubert", "ru-en")
        ):
            raise SystemExit("Local weights incomplete")
        (ROOT / "config.json").write_text(
            json.dumps(dict(folder=str(folder), python=str(interpreter)))
        )
    elif action == "start":
        start()
    elif action == "stop":
        (ROOT / "stop").touch()
    elif action == "model":
        from .copilot import work

        with FileLock(ROOT / "model.lock", timeout=10):
            work(
                Path(json.loads((ROOT / "config.json").read_text())["folder"]) / "qwen3"
            )
    elif action == "serve":
        try:
            with FileLock(ROOT / "manager.lock", timeout=0):
                serve()
        except Timeout:
            pass
