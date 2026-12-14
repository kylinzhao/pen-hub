#!/usr/bin/env python3
"""Picture each state of pen-ui/Main.qml with a real Qt Quick engine, off screen, on a Mac.

    uv run --with PySide6 scripts/qml_render.py [out dir]

Writes one 320 by 170 PNG per state into the out dir, a new one under /tmp by default:
home, home with 查词典 held down, chat-idle, chat-answer, chat-listening, chat-thinking at
1.0, 4.5 and 8.0 s, memo, capture, capture-busy, read, words, settings. Each is Main.qml
put into that state with setDemoState, then grabbed. The page runs without the daemon: a
stand-in QtWebSockets module answers Open and sends nothing.

It exits 1 when Qt prints a warning, other than that the pen's fonts are not on this Mac.
A missing picture or a bad binding shows up there.

This is not the pen. It is Qt 6 where the pen has Qt 5.9.4, and the fonts of macOS where
the pen has Noto Sans SC. It shows layout, the art and run-time QML errors. Only the pen
shows the pen's pixels: tools/pen_render.sh for a picture, pen-batches/launcher-2/check.sh
for the pre-flight.
"""

from __future__ import annotations

import os
import sys
import tempfile
import time
from pathlib import Path

os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ.setdefault("QT_QUICK_BACKEND", "software")

from PySide6.QtCore import (  # noqa: E402
    QPoint,
    Qt,
    QtMsgType,
    qInstallMessageHandler,
)
from PySide6.QtGui import QGuiApplication  # noqa: E402
from PySide6.QtQuick import QQuickView  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
MAIN_QML = ROOT / "pen-ui" / "Main.qml"
# The name of the picture, the state setDemoState puts on, and how far the owl has flown.
STATES = [
    ("home", "home", 0),
    ("home-pressed", "home", 0),
    ("chat-idle", "chat-idle", 0),
    ("chat-answer", "chat-answer", 0),
    ("chat-listening", "chat-listening", 0),
    ("chat-thinking-1s", "chat-thinking", 1000),
    ("chat-thinking-4s5", "chat-thinking", 4500),
    ("chat-thinking-8s", "chat-thinking", 8000),
    ("memo", "memo", 0),
    ("capture", "capture", 0),
    ("capture-busy", "capture-busy", 0),
    ("read", "read", 0),
    ("words", "words", 0),
    ("settings", "settings", 0),
]
GATE_CENTRE = QPoint(65, 40)
STUB = {
    "QtWebSockets/qmldir": "module QtWebSockets\nWebSocket 1.0 WebSocket.qml\n",
    "QtWebSockets/WebSocket.qml": (
        "import QtQuick 2.7\n"
        "QtObject {\n"
        "    property string url: ''\n"
        "    property bool active: false\n"
        "    property int status: 1\n"
        "    signal textMessageReceived(string message)\n"
        "    function sendTextMessage(text) {}\n"
        "}\n"
    ),
}
problems: list[str] = []


def listen(kind: QtMsgType, _context: object, message: str) -> None:
    if kind in (QtMsgType.QtDebugMsg, QtMsgType.QtInfoMsg):
        return
    if "Cannot load font" in message or "font family aliases" in message:
        return  # the pen's Noto Sans SC is not on this Mac; the system font stands in
    problems.append(message)


def settle(app: QGuiApplication, ms: int) -> None:
    """Run the event loop for a while, so bindings and layout catch up."""
    end = time.monotonic() + ms / 1000
    while time.monotonic() < end:
        app.processEvents()
        time.sleep(0.005)


def main() -> int:
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(tempfile.mkdtemp(prefix="pen-ui-shots."))
    out.mkdir(parents=True, exist_ok=True)
    stub = Path(tempfile.mkdtemp(prefix="pen-ui-qml-stub."))
    for name, text in STUB.items():
        (stub / name).parent.mkdir(parents=True, exist_ok=True)
        (stub / name).write_text(text, encoding="utf-8")

    # Every Qt object below has to be made after the application, which outlives them.
    app = QGuiApplication([])
    qInstallMessageHandler(listen)
    view = QQuickView()
    view.engine().addImportPath(str(stub))
    view.setResizeMode(QQuickView.ResizeMode.SizeViewToRootObject)
    view.setSource(MAIN_QML.as_uri())
    if view.status() == QQuickView.Status.Error:
        for error in view.errors():
            print(f"QML ERROR  {error.toString()}", file=sys.stderr)
        return 1
    view.show()
    settle(app, 200)
    root = view.rootObject()

    for name, state, owl_ms in STATES:
        root.setDemoState(state, owl_ms)
        settle(app, 80)
        held = name == "home-pressed"
        if held:
            QTest.mousePress(
                view, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, GATE_CENTRE
            )
            settle(app, 40)
        image = view.grabWindow()
        if held:
            QTest.mouseRelease(
                view, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, GATE_CENTRE
            )
        if not image.save(str(out / f"{name}.png")):
            print(f"could not save {name}.png", file=sys.stderr)
            return 1
        print(out / f"{name}.png")

    for problem in problems:
        print(f"QT WARNING  {problem}", file=sys.stderr)
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
