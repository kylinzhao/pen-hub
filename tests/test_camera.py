"""The frame the pen posts, on the one sample the checks have that is shaped like the camera's."""

import numpy as np

from pen_hub.camera import FRAME_BYTES, FRAME_HEIGHT, FRAME_WIDTH, nv12_to_rgb


def test_a_frame_decodes_to_its_pixels_with_a_lit_strip_in_the_middle(camera_frame):
    assert len(camera_frame) == FRAME_BYTES

    rgb = nv12_to_rgb(camera_frame)

    assert rgb.shape == (FRAME_HEIGHT, FRAME_WIDTH, 3)
    rows = rgb.mean(axis=(1, 2))
    lit = np.flatnonzero(rows > 100)
    assert 30 <= len(lit) <= 40, "the strip in front of the tip is about 35 px tall"
    assert FRAME_HEIGHT / 3 < lit[0] and lit[-1] < FRAME_HEIGHT * 2 / 3
    assert rows[:150].max() == 0 and rows[330:].max() == 0, "and the rest of the frame is dark"
