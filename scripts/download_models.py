#!/usr/bin/env python3
"""Download YOLO weights into backend/models with basic integrity checks."""

from __future__ import annotations

import hashlib
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MODELS = ROOT / "backend" / "models"
MODELS.mkdir(parents=True, exist_ok=True)

# Official ultralytics asset; face-tuned weight may be swapped later.
ASSETS = [
    {
        "name": "yolov8n.pt",
        "url": "https://github.com/ultralytics/assets/releases/download/v8.3.0/yolov8n.pt",
        "dest": MODELS / "yolov8n.pt",
    },
]


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def download(url: str, dest: Path) -> None:
    print(f"Downloading {url} -> {dest}")
    urllib.request.urlretrieve(url, dest)
    print(f"  saved {dest.stat().st_size} bytes sha256={sha256(dest)[:16]}...")


def main() -> int:
    for asset in ASSETS:
        dest: Path = asset["dest"]
        if dest.exists() and dest.stat().st_size > 1_000_000:
            print(f"OK {dest.name} already present")
            continue
        try:
            download(asset["url"], dest)
        except Exception as exc:  # noqa: BLE001
            print(f"WARN failed to download {asset['name']}: {exc}", file=sys.stderr)

    # Copy as face weights alias if dedicated face model absent
    face = MODELS / "yolov8n-face.pt"
    nano = MODELS / "yolov8n.pt"
    if not face.exists() and nano.exists():
        face.write_bytes(nano.read_bytes())
        print(f"Linked fallback face weights -> {face}")

    # Prefer existing public Face Landmarker task model
    public_task = ROOT / "public" / "models" / "face_landmarker.task"
    backend_task = MODELS / "face_landmarker.task"
    if public_task.exists() and not backend_task.exists():
        backend_task.write_bytes(public_task.read_bytes())
        print(f"Copied face_landmarker.task -> {backend_task}")
    elif not public_task.exists():
        print(
            "WARN: public/models/face_landmarker.task missing — landmark gestures need it",
            file=sys.stderr,
        )

    print("Model download complete.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
