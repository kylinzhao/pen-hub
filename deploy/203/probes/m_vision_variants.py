"""What macOS Vision makes of the pen's sample frame, setting by setting.

    .venv/bin/python deploy/203/probes/m_vision_variants.py [frame.nv12.zlib ...]

On the home server (macOS 13.6.9) the reader keeps the turn that read "tox"
for "fox": every turn is read at confidence 1.0, and the wrong one has one
character more, a space after the full stop (2026-12-16). This prints every
turn under each setting, so that the rule to keep a turn by is chosen from
numbers and not from one machine's guess.

A frame is 460,800 bytes of NV12, zlib-compressed or raw. Without one the
sample of tests/fixtures is read. Prints the text of each turn; nothing else
is written.
"""

from __future__ import annotations

import hashlib
import platform
import sys
import zlib
from pathlib import Path

import numpy as np
import Quartz
import Vision

from pen_hub.camera import FRAME_BYTES, nv12_to_rgb

ROOT = Path(__file__).resolve().parents[3]
SAMPLE = ROOT / "tests" / "fixtures" / "camera" / "one_line_zh_en.nv12.zlib"
LEVELS = {"accurate": 0, "fast": 1}


def frame_from(path: Path) -> bytes:
    data = path.read_bytes()
    if len(data) != FRAME_BYTES:
        data = zlib.decompress(data)
    if len(data) != FRAME_BYTES:
        raise SystemExit(f"{path}: {len(data)} bytes, not one NV12 frame of {FRAME_BYTES}")
    return data


def cg_image(image: np.ndarray):
    height, width, _ = image.shape
    pixels = np.ascontiguousarray(image).tobytes()
    return Quartz.CGImageCreate(
        width,
        height,
        8,
        24,
        width * 3,
        Quartz.CGColorSpaceCreateDeviceRGB(),
        Quartz.kCGImageAlphaNone,
        Quartz.CGDataProviderCreateWithData(None, pixels, len(pixels), None),
        None,
        False,
        Quartz.kCGRenderingIntentDefault,
    )


def recognize(
    image: np.ndarray,
    languages: list[str],
    revision: int | None = None,
    level: str = "accurate",
    correction: bool = True,
) -> list[tuple[str, float]]:
    request = Vision.VNRecognizeTextRequest.alloc().init()
    request.setRecognitionLevel_(LEVELS[level])
    request.setRecognitionLanguages_(languages)
    if revision is not None:
        request.setRevision_(revision)
    request.setUsesLanguageCorrection_(correction)
    handler = Vision.VNImageRequestHandler.alloc().initWithCGImage_options_(cg_image(image), {})
    done, problem = handler.performRequests_error_([request], None)
    if not done:
        raise RuntimeError(f"Vision read nothing: {problem}")
    found = []
    for observation in request.results() or []:
        candidates = observation.topCandidates_(1)
        if candidates and len(candidates):
            found.append((candidates[0].string(), float(candidates[0].confidence())))
    return found


def nearest(image: np.ndarray, k: int) -> np.ndarray:
    return np.repeat(np.repeat(image, k, axis=0), k, axis=1)


def bilinear(image: np.ndarray, k: int) -> np.ndarray:
    height, width, _ = image.shape
    ys = (np.arange(height * k) + 0.5) / k - 0.5
    xs = (np.arange(width * k) + 0.5) / k - 0.5
    y0 = np.clip(np.floor(ys).astype(int), 0, height - 1)
    x0 = np.clip(np.floor(xs).astype(int), 0, width - 1)
    wy = np.clip(ys - np.floor(ys), 0, 1)[:, None, None]
    wx = np.clip(xs - np.floor(xs), 0, 1)[None, :, None]
    rows = image[np.clip(y0 + 1, 0, height - 1)].astype(float)
    top = image[y0].astype(float)
    left = top[:, x0] * (1 - wx) + top[:, np.clip(x0 + 1, 0, width - 1)] * wx
    below = rows[:, x0] * (1 - wx) + rows[:, np.clip(x0 + 1, 0, width - 1)] * wx
    return (left * (1 - wy) + below * wy).round().clip(0, 255).astype(np.uint8)


def variants(image: np.ndarray) -> list[tuple[str, np.ndarray, dict]]:
    """Every setting the reader could be given, with the image it reads."""
    out = [("accurate zh+en, revision as it comes", image, {})]
    for revision in (2, 1):
        out.append((f"accurate zh+en, revision {revision}", image, {"revision": revision}))
    out.append(("accurate en-US only", image, {"languages": ["en-US"]}))
    out.append(("accurate zh-Hans only", image, {"languages": ["zh-Hans"]}))
    out.append(("accurate zh+en, no correction", image, {"correction": False}))
    out.append(("fast zh+en", image, {"level": "fast"}))
    for k in (2, 3):
        out.append((f"accurate zh+en, nearest x{k}", nearest(image, k), {}))
        out.append((f"accurate zh+en, bilinear x{k}", bilinear(image, k), {}))
    return out


def main() -> None:
    print(f"macOS {platform.mac_ver()[0]}; Python {platform.python_version()}")
    probe = Vision.VNRecognizeTextRequest.alloc().init()
    try:
        print(f"VNRecognizeTextRequest revisions supported: {sorted(probe.supportedRevisions())}")
    except Exception as problem:  # noqa: BLE001
        print(f"revisions supported: not readable ({problem})")
    try:
        print(f"default revision: {probe.revision()}")
    except Exception as problem:  # noqa: BLE001
        print(f"default revision: not readable ({problem})")
    paths = [Path(a) for a in sys.argv[1:]] or [SAMPLE]
    for path in paths:
        frame = frame_from(path)
        image = nv12_to_rgb(frame)
        print(
            f"== {path.name}: {len(frame)} bytes, sha256 {hashlib.sha256(frame).hexdigest()[:12]}"
        )
        for name, picture, options in variants(image):
            for turns in range(4):
                turned = np.rot90(picture, turns)
                found = recognize(
                    turned,
                    options.get("languages", ["zh-Hans", "en-US"]),
                    options.get("revision"),
                    options.get("level", "accurate"),
                    options.get("correction", True),
                )
                text = " ".join(t.strip() for t, _ in found if t.strip())
                sure = sum(c * len(t.strip()) for t, c in found)
                kept = len(text.replace(" ", ""))
                print(
                    f"{name} | {turns * 90:>3} deg | {kept:>3} chars without spaces"
                    f" | {len(text):>3} with | {sure:5.2f} | {text!r}"
                )


if __name__ == "__main__":
    main()
