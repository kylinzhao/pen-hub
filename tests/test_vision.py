"""macOS Vision reads a frame of the pen's camera, whichever way the camera was turned.

The frame is tests/fixtures/camera/one_line_zh_en.nv12.zlib: one line of Chinese
and English in the strip the camera sees. Skipped where Vision is not installed,
which is every system but macOS.
"""

import re

import numpy as np
import pytest

from pen_hub.camera import nv12_to_rgb
from scripts.make_camera_fixture import BAND_HEIGHT, BAND_LEFT, BAND_TOP, BAND_WIDTH, ZH_WIDTH

vision = pytest.importorskip("pen_hub.vision", reason="macOS Vision is not installed here")

LINE = "小猫在花园里追蝴蝶。The quick brown fox"


def squeezed(text: str) -> str:
    """The reading without the space Vision may put between the Chinese and the English."""
    return re.sub(r"(?<=[\u3000-\u9fff]) ", "", text)


def two_lines(frame: bytes) -> np.ndarray:
    """The fixture's strip cut into its Chinese and its English, and stacked the
    other way round: the English above, on the right, the Chinese below, on the left."""
    rgb = nv12_to_rgb(frame)
    strip = rgb[BAND_TOP : BAND_TOP + BAND_HEIGHT, BAND_LEFT : BAND_LEFT + BAND_WIDTH]
    image = np.zeros((3 * BAND_HEIGHT + 50, BAND_WIDTH, 3), np.uint8)
    image[20 : 20 + BAND_HEIGHT, ZH_WIDTH:] = strip[:, ZH_WIDTH:]
    image[70 : 70 + BAND_HEIGHT, :ZH_WIDTH] = strip[:, :ZH_WIDTH]
    return image


async def test_a_frame_is_read_as_its_line_through_the_port(camera_frame):
    assert squeezed(await vision.VisionReader().read(camera_frame)) == LINE


def test_a_frame_is_read_whichever_way_the_camera_was_turned(camera_frame):
    rgb = nv12_to_rgb(camera_frame)

    for turns in (1, 2, 3):
        assert squeezed(vision.text_in(np.rot90(rgb, turns))) == LINE


def test_lines_are_read_top_to_bottom_and_joined_with_a_space(camera_frame):
    assert vision.text_in(two_lines(camera_frame)) == "The quick brown fox 小猫在花园里追蝴蝶。"


def test_a_frame_with_no_text_in_it_reads_as_nothing():
    assert vision.text_in(np.zeros((480, 640, 3), np.uint8)) == ""


def test_runs_are_ordered_by_where_they_sit_not_by_how_they_came():
    line = vision.Line
    low_right = line(text="low right", confidence=1.0, left=0.6, top=0.70, bottom=0.80)
    low_left = line(text="low left", confidence=1.0, left=0.1, top=0.71, bottom=0.79)
    high = line(text="high", confidence=1.0, left=0.4, top=0.20, bottom=0.29)

    assert [run.text for run in vision.reading_order([low_right, high, low_left])] == [
        "high",
        "low left",
        "low right",
    ]
