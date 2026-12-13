"""Every test runs from a directory of its own.

The hub's stores write under data/ by default, relative to the working
directory, and a hub run from this checkout keeps its real files there. A
test that builds a hub without naming its paths must not write into them.
The checkout's models/ is linked in, because the recogniser finds it by the
same kind of relative path.
"""

from pathlib import Path

import pytest


@pytest.fixture(autouse=True)
def own_working_directory(tmp_path, monkeypatch):
    checkout = Path.cwd()
    monkeypatch.chdir(tmp_path)
    if (checkout / "models").is_dir():
        (tmp_path / "models").symlink_to(checkout / "models", target_is_directory=True)
