"""deploy/203/probes/l_vision_turns.py — what macOS Vision reads in the pen's one
camera fixture on the machine it runs on, at each of the four turns the hub
tries, and with a few settings changed. The home server's reading is
docs/evidence/2026-12-16T0739-203-vision-turns.txt.

    <a release>/.venv/bin/python -I deploy/203/probes/l_vision_turns.py <the release>
        <one_line_zh_en.nv12.zlib>

The hub keeps the turn whose characters are the most confident
(pen_hub.vision._sureness), so every turn is printed with that number. Prints
text only.
"""

import sys
import time
import zlib

release = sys.argv[1]
sys.path.insert(0, f"{release}/src")
import numpy as np  # noqa: E402
import Quartz  # noqa: E402
import Vision  # noqa: E402

from pen_hub import vision  # noqa: E402
from pen_hub.camera import nv12_to_rgb  # noqa: E402

image = nv12_to_rgb(zlib.decompress(open(sys.argv[2], "rb").read()))  # noqa: SIM115
LEVELS = {
    "accurate": Vision.VNRequestTextRecognitionLevelAccurate,
    "fast": Vision.VNRequestTextRecognitionLevelFast,
}


def sure(candidate) -> float:
    """pyobjc hands the confidence over as a selector here: it is called once."""
    value = candidate.confidence
    return float(value() if callable(value) else value)


def read(img, languages, *, level="accurate", correct=True, revision=None):
    """Every run of text Vision finds in `img`, each with its two best candidates."""
    height, width, _ = img.shape
    pixels = np.ascontiguousarray(img).tobytes()
    cg_image = Quartz.CGImageCreate(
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
    request = Vision.VNRecognizeTextRequest.alloc().init()
    request.setRecognitionLevel_(LEVELS[level])
    request.setRecognitionLanguages_(languages)
    request.setUsesLanguageCorrection_(correct)
    if revision is not None:
        request.setRevision_(revision)
    handler = Vision.VNImageRequestHandler.alloc().initWithCGImage_options_(cg_image, {})
    started = time.perf_counter()
    done, problem = handler.performRequests_error_([request], None)
    found = []
    for observation in request.results() or []:
        top = observation.topCandidates_(2)
        found.append([(str(c.string()), round(sure(c), 3)) for c in top])
    return done, problem, found, time.perf_counter() - started


def one_line(found) -> str:
    return " ".join(candidates[0][0] for candidates in found)


print(
    f"Vision revision {Vision.VNRecognizeTextRequest.currentRevision()}; frame {image.shape}; "
    f"the hub's languages {vision.LANGUAGES}"
)
print()
print("1. as the hub reads it: accurate, zh-Hans + en-US, correction on, four turns")
for turns in range(4):
    turned = np.rot90(image, turns)
    lines = vision.lines_in(turned)
    _, _, found, took = read(turned, vision.LANGUAGES)
    print(
        f"  turn {turns * 90:3d}: {took:.2f} s, sureness {vision._sureness(lines):.1f}, "
        f"text {one_line(found)!r}"
    )
    for candidates in found:
        print(f"           {candidates}")
print()
print("2. turn 0 with other settings")
for label, languages, extra in (
    ("en-US only", ["en-US"], {}),
    ("zh-Hans only", ["zh-Hans"], {}),
    ("correction off", vision.LANGUAGES, {"correct": False}),
    ("fast level", vision.LANGUAGES, {"level": "fast"}),
    ("revision 2", vision.LANGUAGES, {"revision": 2}),
    ("revision 3", vision.LANGUAGES, {"revision": 3}),
):
    done, problem, found, took = read(image, languages, **extra)
    print(f"  {label}: done={done} {took:.2f} s -> {one_line(found)!r}")
    if not done:
        print(f"      {problem}")
