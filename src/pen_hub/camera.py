"""The frame the pen's camera takes: NV12, 640 by 480.

The pen takes it from the camera's second output
(`v4l2-ctl -d /dev/video1 --set-fmt-video=width=640,height=480,pixelformat=NV12
--stream-mmap --stream-count=4 --stream-poll`) and posts the last frame whole:
one Y plane at full size, then U and V interleaved at half the size in both
directions.
"""

from __future__ import annotations

import numpy as np

FRAME_WIDTH = 640
FRAME_HEIGHT = 480
FRAME_BYTES = FRAME_WIDTH * FRAME_HEIGHT * 3 // 2


def nv12_to_rgb(frame: bytes) -> np.ndarray:
    """One frame's pixels, height × width × RGB (BT.601, full range)."""
    pixels = FRAME_WIDTH * FRAME_HEIGHT
    y = np.frombuffer(frame, np.uint8, pixels, 0).reshape(FRAME_HEIGHT, FRAME_WIDTH)
    uv = np.frombuffer(frame, np.uint8, pixels // 2, pixels).astype(np.float32)
    uv = uv.reshape(FRAME_HEIGHT // 2, FRAME_WIDTH // 2, 2)
    # Each chroma sample stands for a 2×2 block of pixels.
    u = np.repeat(np.repeat(uv[..., 0], 2, 0), 2, 1) - 128
    v = np.repeat(np.repeat(uv[..., 1], 2, 0), 2, 1) - 128
    rgb = np.stack((y + 1.402 * v, y - 0.344136 * u - 0.714136 * v, y + 1.772 * u), -1)
    return np.clip(rgb, 0, 255).astype(np.uint8)
