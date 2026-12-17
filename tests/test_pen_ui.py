"""The pen's screen: what Main.qml shows, the art it loads, and the batch that installs it.

The hub protocol half of the screen (what goes out on the WebSocket for each tap) is checked
by scripts/qml_syntax_check.sh, which takes the functions out of Main.qml and runs them
against a fake daemon. The last test here runs that script.
"""

from __future__ import annotations

import os
import re
import struct
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
MAIN_QML = ROOT / "pen-ui" / "Main.qml"
ART = ROOT / "pen-ui" / "art"
ASSETS = ROOT / "pen-ui" / "assets"
BATCH = ROOT / "pen-batches" / "launcher-2"
PEN_DIR = "/userdata/vibewand"

# The whole art is one tftp batch: 80 KB is about a second at the measured 95 KB/s.
ASSET_BUDGET = 80 * 1024

# The hit boxes of the V2 prototype, docs/design/launcher/magic/README.md: the gate 130x82,
# two windows 95x82, five 130x44 or 95x44, in the order the owner listed them (朗读,
# which stood at 225, 82, left on 2026-12-17).
HOME_ITEMS = [
    ("dict", "查词典", 0, 0, 130, 82),
    ("translate", "对话翻译", 130, 0, 95, 82),
    ("capture", "识图朗读", 225, 0, 95, 82),
    ("chat", "AI 聊天", 0, 82, 130, 44),
    ("memo", "语音速记", 130, 82, 95, 44),
    ("words", "生词本", 0, 126, 130, 44),
    ("history", "历史记录", 130, 126, 95, 44),
    ("settings", "设置", 225, 126, 95, 44),
]

# name: width, height, PNG colour type (2 is RGB, 6 is RGBA). A sheet with stars or an owl
# has to keep its alpha, or it paints a black box over the sky.
ART_LAYERS = {
    "castle-bg": (320, 170, 2),
    "thinking-bg": (320, 170, 2),
    "stars-1": (320, 170, 6),
    "stars-2": (320, 170, 6),
    "stars-3": (320, 170, 6),
    "owl-up": (28, 28, 6),
    "owl-dn": (28, 28, 6),
    "wifi": (15, 13, 6),
}


def _qml() -> str:
    return MAIN_QML.read_text(encoding="utf-8")


def _manifest() -> list[tuple[str, str, str]]:
    rows = []
    for line in (BATCH / "manifest").read_text(encoding="utf-8").splitlines():
        if line.strip() and not line.startswith("#"):
            local, remote, mode = (part.strip() for part in line.split("|"))
            rows.append((local, remote, mode))
    return rows


def _png_shape(path: Path) -> tuple[int, int, int]:
    head = path.read_bytes()[:26]
    assert head[:8] == b"\x89PNG\r\n\x1a\n", f"{path.name} is not a PNG"
    assert head[12:16] == b"IHDR", f"{path.name} has no IHDR first"
    width, height, depth, colour_type = struct.unpack(">IIBB", head[16:26])
    assert depth == 8, f"{path.name} is {depth}-bit; the pen's Qt 5.9 reads 8-bit"
    return width, height, colour_type


def test_imports_are_the_two_the_pen_has() -> None:
    assert re.findall(r"^import\s+(.+)$", _qml(), flags=re.MULTILINE) == [
        "QtQuick 2.7",
        "QtWebSockets 1.0",
    ]


def test_home_items_sit_on_the_hit_boxes_of_the_v2_prototype() -> None:
    block = re.search(r"homeItems: \[(.*?)\n    \]", _qml(), flags=re.DOTALL)
    assert block, "homeItems not found in Main.qml"
    rows = []
    for item in re.findall(r"\{([^{}]*)\}", block.group(1)):
        fields = dict(re.findall(r'(\w+):\s*("[^"]*"|true|false|-?\d+)', item))
        assert {"key", "label", "x", "y", "w", "h", "labelY"} <= set(fields), fields
        rows.append(
            (
                fields["key"].strip('"'),
                fields["label"].strip('"'),
                int(fields["x"]),
                int(fields["y"]),
                int(fields["w"]),
                int(fields["h"]),
            )
        )
    assert rows == HOME_ITEMS


def test_no_label_or_status_is_baked_into_the_art() -> None:
    # The labels, the clock and the battery change at run time, so the art holds no text and
    # no pasted picture: only drawn shapes.
    for svg in sorted(ART.glob("*.svg")):
        text = svg.read_text(encoding="utf-8")
        drawn_only = re.sub(r"<!--.*?-->", "", text, flags=re.DOTALL)
        assert not re.search(r"<(text|tspan|image|foreignObject)\b", drawn_only), svg.name
    qml = _qml()
    for label in [item[1] for item in HOME_ITEMS]:
        assert f'"{label}"' in qml
    assert "root.clockText" in qml and 'text: root.batteryPct + "%"' in qml


def test_the_art_main_qml_loads_is_the_art_in_the_folder() -> None:
    referenced = set(re.findall(r'Qt\.resolvedUrl\("([^"]+)"\)', _qml()))
    assert referenced == {f"assets/{name}.png" for name in ART_LAYERS}
    assert {svg.stem for svg in ART.glob("*.svg")} == set(ART_LAYERS)
    assert {png.stem for png in ASSETS.glob("*.png")} == set(ART_LAYERS)


def test_art_layers_have_the_right_shape_and_stay_under_budget() -> None:
    total = 0
    for name, shape in ART_LAYERS.items():
        path = ASSETS / f"{name}.png"
        assert _png_shape(path) == shape, name
        total += path.stat().st_size
    assert total < ASSET_BUDGET, f"the art is {total} bytes"


def test_batch_holds_exactly_what_pen_ui_holds() -> None:
    assert _manifest() == [("Main.qml", f"{PEN_DIR}/Main.qml", "644")] + [
        (f"assets/{name}.png", f"{PEN_DIR}/assets/{name}.png", "644") for name in ART_LAYERS
    ]
    assert (BATCH / "Main.qml").read_bytes() == MAIN_QML.read_bytes(), "run make.sh"
    for name in ART_LAYERS:
        assert (BATCH / "assets" / f"{name}.png").read_bytes() == (
            ASSETS / f"{name}.png"
        ).read_bytes(), f"run make.sh: {name}"


def test_make_sh_refills_the_batch_and_changes_nothing_when_it_is_current() -> None:
    before = {p.relative_to(BATCH): p.read_bytes() for p in BATCH.rglob("*") if p.is_file()}
    assert (BATCH / "Main.qml").read_bytes() == MAIN_QML.read_bytes(), "run make.sh first"
    run = subprocess.run([str(BATCH / "make.sh")], capture_output=True, text=True, check=False)
    assert run.returncode == 0, run.stderr
    assert "9 file(s)" in run.stdout
    after = {p.relative_to(BATCH): p.read_bytes() for p in BATCH.rglob("*") if p.is_file()}
    assert after == before


def test_rollback_takes_the_art_away_and_leaves_the_upstream_assets_alone() -> None:
    # tools/flash_tr205.sh put the upstream HUD's own pictures in the same assets/ directory,
    # so the rollback names our files one by one and never removes the directory by force.
    rollback = (BATCH / "after-rollback.sh").read_text(encoding="utf-8")
    for path in [f"{PEN_DIR}/Main.qmlc", *[f"{PEN_DIR}/assets/{name}.png" for name in ART_LAYERS]]:
        assert path in rollback, f"rollback leaves {path} on the pen"
    assert "rm -rf" not in rollback
    # The main checkout has vibe-coding-wand beside it; a worktree has it two levels up.
    upstream = next(
        (
            assets
            for assets in (
                ROOT.parent / "vibe-coding-wand" / "pen-ui" / "assets",
                ROOT.parent.parent / "vibe-coding-wand" / "pen-ui" / "assets",
            )
            if assets.is_dir()
        ),
        None,
    )
    if upstream is None:
        pytest.skip("vibe-coding-wand is not beside this checkout")
    pictures = sorted(upstream.glob("*.png"))
    assert pictures, f"no upstream pictures in {upstream}"
    for picture in pictures:
        assert picture.stem not in ART_LAYERS, f"{picture.name} would overwrite the upstream file"
        assert picture.name not in rollback, f"rollback removes the upstream {picture.name}"


def test_post_script_clears_the_compiled_cache() -> None:
    assert f"rm -f {PEN_DIR}/Main.qmlc" in (BATCH / "post.sh").read_text(encoding="utf-8")


def test_qml_check_passes() -> None:
    scratch = Path(os.environ.get("PEN_UI_TREE_SITTER_DIR", "/tmp/pen-ui-tree-sitter"))
    if not (scratch / "qmljs.dylib").is_file():
        pytest.skip("scripts/qml_syntax_check.sh has not built its parser on this Mac")
    run = subprocess.run(
        [str(ROOT / "scripts" / "qml_syntax_check.sh"), str(MAIN_QML)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert run.returncode == 0, run.stdout + run.stderr
    assert "all checks passed" in run.stdout
