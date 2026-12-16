"""The text in a photo of the pen's camera, read by macOS Vision.

The home server is a Mac, so the recognition is the system's own, Vision's
`VNRecognizeTextRequest` in Chinese and English: offline, and about a quarter
of a second for one frame on the development Mac. Hermes reads no images. It
has to be the accurate level: the fast one does not read Chinese, and turned
the sample line into "I" and scraps at every turn (macOS 15.7.7).

How the camera sits against the paper is not known, so a frame is read as it
came and turned by 90, 180 and 270 degrees, and the turn with the most
confident characters is kept.
"""

from __future__ import annotations

import asyncio
import platform
from dataclasses import dataclass

import numpy as np
import Quartz
import Vision

from pen_hub.camera import nv12_to_rgb

LANGUAGES = ["zh-Hans", "en-US"]


@dataclass(frozen=True, kw_only=True, slots=True)
class Line:
    """A run of printed text Vision found, placed in the image as shares of its sides."""

    text: str
    confidence: float
    left: float
    top: float
    bottom: float

    @property
    def middle(self) -> float:
        return (self.top + self.bottom) / 2

    @property
    def sure_characters(self) -> float:
        return self.confidence * len(self.text.strip())


class VisionReader:
    """The PhotoToText port on macOS Vision. One read runs off the event loop."""

    async def read(self, frame: bytes) -> str:
        return await asyncio.to_thread(text_in_frame, frame)


def text_in_frame(frame: bytes) -> str:
    return text_in(nv12_to_rgb(frame))


def text_in(image: np.ndarray) -> str:
    """The printed lines of one image in reading order, joined with a space. Empty
    when Vision found no text."""
    best: list[Line] = []
    for turns in range(4):
        lines = lines_in(np.rot90(image, turns))
        if _sureness(lines) > _sureness(best):
            best = lines
    return " ".join(line.text.strip() for line in reading_order(best) if line.text.strip())


def lines_in(image: np.ndarray) -> list[Line]:
    """Every run of text Vision finds in one image, as the image is turned."""
    height, width, _ = image.shape
    pixels = np.ascontiguousarray(image).tobytes()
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
    request.setRecognitionLevel_(Vision.VNRequestTextRecognitionLevelAccurate)
    # On macOS 13, revision 2 reads the bilingual sample correctly in the turns
    # with the highest scores. Newer macOS versions keep their default revision.
    if platform.mac_ver()[0].partition(".")[0] == "13":
        request.setRevision_(Vision.VNRecognizeTextRequestRevision2)
    request.setRecognitionLanguages_(LANGUAGES)
    handler = Vision.VNImageRequestHandler.alloc().initWithCGImage_options_(cg_image, {})
    done, problem = handler.performRequests_error_([request], None)
    if not done:
        raise RuntimeError(f"Vision read nothing: {problem}")
    lines = []
    for observation in request.results() or []:
        candidates = observation.topCandidates_(1)
        if not candidates or not len(candidates):
            continue
        box = observation.boundingBox()
        lines.append(
            Line(
                text=candidates[0].string(),
                confidence=float(candidates[0].confidence()),
                left=box.origin.x,
                top=1 - box.origin.y - box.size.height,
                bottom=1 - box.origin.y,
            )
        )
    return lines


def reading_order(lines: list[Line]) -> list[Line]:
    """Top to bottom, and on one line left to right. Two runs are on one line when
    the middle of one lies within the height of the other."""
    rows: list[list[Line]] = []
    for line in sorted(lines, key=lambda line: line.top):
        for row in rows:
            if row[0].top <= line.middle <= row[0].bottom:
                row.append(line)
                break
        else:
            rows.append([line])
    return [line for row in rows for line in sorted(row, key=lambda line: line.left)]


def _sureness(lines: list[Line]) -> float:
    return sum(line.sure_characters for line in lines)
