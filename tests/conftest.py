"""Every test runs from a directory of its own.

The hub's stores write under data/ by default, relative to the working
directory, and a hub run from this checkout keeps its real files there. A
test that builds a hub without naming its paths must not write into them.
The checkout's models/ is linked in, because the recogniser finds it by the
same kind of relative path.
"""

import subprocess
import zlib
from pathlib import Path

import pytest

# One frame of the pen's camera with a line of Chinese and English in its strip,
# zlib-compressed to fit the repository. scripts/make_camera_fixture.py renders it.
CAMERA_FRAME = Path(__file__).parent / "fixtures" / "camera" / "one_line_zh_en.nv12.zlib"


@pytest.fixture
def camera_frame() -> bytes:
    return zlib.decompress(CAMERA_FRAME.read_bytes())


@pytest.fixture(autouse=True)
def own_working_directory(tmp_path, monkeypatch):
    checkout = Path.cwd()
    monkeypatch.chdir(tmp_path)
    if (checkout / "models").is_dir():
        (tmp_path / "models").symlink_to(checkout / "models", target_is_directory=True)


@pytest.fixture(scope="session")
def pentools_host(tmp_path_factory) -> str:
    """pentools built for this Mac from the sources the pen build uses.

    Nothing of the engine runs here for the pen's processor, so the tests build
    the same sources as a program of this Mac and feed it what the pen would.
    """
    src = Path(__file__).resolve().parents[1] / "pen-unified" / "pentools"
    out = tmp_path_factory.mktemp("pentools") / "pentools-host"
    subprocess.run(
        [
            "cc",
            "-DPT_HOST",
            "-O2",
            "-Wall",
            "-Wextra",
            "-Werror",
            "-o",
            str(out),
            *sorted(src.glob("pt_*.c")),
        ],
        check=True,
    )
    return str(out)
