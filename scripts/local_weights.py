"""Acquire only pinned artifacts with local SHA-256 verification. Run outside Docker."""

import argparse
import hashlib
import json
from pathlib import Path
import requests


def matches(path, expected):
    if not path.is_file():
        return False
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest() == expected


def install(root, offline):
    models = json.loads(Path(__file__).with_name("weights.json").read_bytes())
    for name, spec in models.items():
        folder = root / name
        folder.mkdir(parents=True, exist_ok=True)
        for file, expected in spec["files"].items():
            dest = folder / file
            if matches(dest, expected):
                continue
            if offline:
                raise ValueError(f"Missing or invalid {name}/{file}")
            url = "https://huggingface.co/{}/resolve/{}/{}".format(
                spec["repo"], spec["revision"], file
            )
            tmp = dest.with_suffix(dest.suffix + ".partial")
            offset = tmp.stat().st_size if tmp.exists() else 0
            with requests.get(
                url,
                timeout=(15, 120),
                stream=True,
                headers={"Range": f"bytes={offset}-", "Accept-Encoding": "identity"},
            ) as response:
                if response.status_code == 416:
                    tmp.unlink(missing_ok=True)
                response.raise_for_status()
                if response.status_code == 206 and not response.headers.get(
                    "Content-Range", ""
                ).startswith(f"bytes {offset}-"):
                    raise ValueError(f"Invalid range for {file}")
                with tmp.open("ab" if response.status_code == 206 else "wb") as stream:
                    for part in response.iter_content(1024 * 1024):
                        stream.write(part)
            if not matches(tmp, expected):
                tmp.unlink()
                raise ValueError(f"Checksum mismatch for {file}")
            tmp.replace(dest)
        if not offline:
            (folder / "revision").write_text(spec["revision"])
        if (folder / "revision").read_text().strip() != spec["revision"]:
            raise ValueError(f"Revision mismatch for {name}")
        print(name, "OK", flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("folder", type=Path)
    p.add_argument("--offline", action="store_true")
    args = p.parse_args()
    install(args.folder, args.offline)
