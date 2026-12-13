#!/usr/bin/env python3
"""Fetch the SenseVoiceSmall int8 model and its tokens into a directory.

The hub's speech recogniser needs two files. Both come from the model
repository the sherpa-onnx maintainer publishes on Hugging Face. This script
downloads them in parallel byte ranges and checks each one against the size
and the SHA-256 that the repository records for it.

    python3 fetch_sensevoice.py <target_dir> [--proxy URL] [--mirror HOST]

--proxy makes curl and the metadata call go through that proxy, which is
what a machine needs whose only fast route is the system proxy.
--mirror defaults to hf-mirror.com. Use huggingface.co outside mainland China.
"""

from __future__ import annotations

import argparse
import concurrent.futures
import hashlib
import json
import pathlib
import shutil
import subprocess

REPO = "csukuangfj/sherpa-onnx-sense-voice-zh-en-ja-ko-yue-2024-07-17"
WANTED = ("model.int8.onnx", "tokens.txt")
PARTS = 8
ATTEMPTS = 60


def sha256_of(path: pathlib.Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def expected(mirror: str, proxy: str | None) -> dict[str, tuple[int, str | None]]:
    """File name -> (size, sha256 or None), as the repository records it."""
    cmd = ["curl", "-sS", "-L", "--fail", "--max-time", "30"]
    if proxy:
        cmd += ["-x", proxy]
    cmd.append(f"https://{mirror}/api/models/{REPO}/tree/main")
    tree = json.loads(subprocess.run(cmd, check=True, capture_output=True).stdout)
    out = {}
    for item in tree:
        name = item.get("path")
        if name in WANTED:
            out[name] = (int(item["size"]), (item.get("lfs") or {}).get("oid"))
    missing = [name for name in WANTED if name not in out]
    if missing:
        raise SystemExit(f"the repository metadata does not list {missing}")
    return out


def fetch(
    name: str, size: int, digest: str | None, target: pathlib.Path, mirror: str, proxy: str | None
) -> None:
    final = target / name
    if (
        final.exists()
        and final.stat().st_size == size
        and (digest is None or sha256_of(final) == digest)
    ):
        print(f"{name}: already present and verified", flush=True)
        return
    url = f"https://{mirror}/{REPO}/resolve/main/{name}"
    step = -(-size // PARTS)
    ranges = [
        (i, start, min(start + step, size) - 1) for i, start in enumerate(range(0, size, step))
    ]

    def get(part: tuple[int, int, int]) -> pathlib.Path:
        # A flaky route cuts long responses, so each attempt asks only for what
        # the part is still missing and appends it. The size is the verdict;
        # curl's exit code is not.
        index, start, end = part
        path = target / f"{name}.part{index}"
        tail = target / f"{name}.part{index}.tail"
        want = end - start + 1
        for _ in range(ATTEMPTS):
            have = path.stat().st_size if path.exists() else 0
            if have == want:
                return path
            if have > want:
                path.unlink()
                continue
            tail.unlink(missing_ok=True)
            cmd = ["curl", "-sS", "-L", "--fail", "--max-time", "120"]
            if proxy:
                cmd += ["-x", proxy]
            cmd += ["-r", f"{start + have}-{end}", "-o", str(tail), url]
            subprocess.run(cmd, check=False)
            got = tail.stat().st_size if tail.exists() else 0
            if 0 < got <= want - have:
                with path.open("ab") as out, tail.open("rb") as source:
                    shutil.copyfileobj(source, out)
            tail.unlink(missing_ok=True)
        have = path.stat().st_size if path.exists() else 0
        raise RuntimeError(
            f"{name} part {index} stopped at {have} of {want} bytes after {ATTEMPTS} attempts"
        )

    with concurrent.futures.ThreadPoolExecutor(max_workers=PARTS) as pool:
        parts = list(pool.map(get, ranges))
    joined = target / f"{name}.tmp"
    with joined.open("wb") as out:
        for path in parts:
            with path.open("rb") as source:
                shutil.copyfileobj(source, out, 1 << 20)
    got = sha256_of(joined)
    if joined.stat().st_size != size or (digest is not None and got != digest):
        joined.unlink(missing_ok=True)
        for path in parts:
            path.unlink(missing_ok=True)
        size = joined.stat().st_size if joined.exists() else 0
        raise RuntimeError(f"{name} failed verification: size {size}, sha256 {got}")
    joined.replace(final)
    for path in parts:
        path.unlink(missing_ok=True)
    print(f"{name}: {size} bytes, sha256 {got}", flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Fetch the SenseVoiceSmall int8 model and its tokens"
    )
    parser.add_argument(
        "target", type=pathlib.Path, help="directory that will hold model.int8.onnx and tokens.txt"
    )
    parser.add_argument("--proxy", default=None, help="proxy URL for curl and the metadata call")
    parser.add_argument(
        "--mirror", default="hf-mirror.com", help="Hugging Face host to download from"
    )
    args = parser.parse_args()
    args.target.mkdir(parents=True, exist_ok=True)
    for name, (size, digest) in expected(args.mirror, args.proxy).items():
        fetch(name, size, digest, args.target, args.mirror, args.proxy)


if __name__ == "__main__":
    main()
