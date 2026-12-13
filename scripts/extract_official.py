"""Pull the official pen UI's page sources and icons out of a factory-app backup.

The stock app keeps its QML as zlib-compressed text and its icons as plain PNGs
inside its Qt resources. This carves both, best effort, into a scratch
directory. A page's `id:` line names it (`id: homePage` is the home page).
The output is Sogou's: use it on the owner's own pen only.

Usage:
    uv run python scripts/extract_official.py ../backups/dicpen.factory.bin /tmp/dicpen_official
"""

from __future__ import annotations

import pathlib
import re
import sys
import zlib

UI_SOURCE = re.compile(rb'import QtQuick|^\s*[A-Z][A-Za-z]+ \{|"width"|QML|qml', re.M)
PNG = b"\x89PNG\r\n\x1a\n"
ZLIB_HEADERS = (b"\x78\x9c", b"\x78\xda", b"\x78\x01")
MAX_BLOB = 400_000


def qml_sources(data: bytes):
    """Yield (offset, text) for each zlib stream that decompresses to UI source."""
    for header in ZLIB_HEADERS:
        at = data.find(header)
        while at >= 0:
            try:
                text = zlib.decompressobj().decompress(data[at : at + MAX_BLOB], MAX_BLOB)
            except zlib.error:
                text = b""
            if len(text) >= 160 and UI_SOURCE.search(text[:400]):
                yield at, text
            at = data.find(header, at + 1)


def icons(data: bytes):
    """Yield (offset, bytes) for each PNG stored uncompressed."""
    at = data.find(PNG)
    while at >= 0:
        end = data.find(b"IEND", at)
        if 0 < end - at < MAX_BLOB:
            yield at, data[at : end + 8]
            at = data.find(PNG, end + 8)
        else:
            at = data.find(PNG, at + len(PNG))


def main() -> None:
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    data = pathlib.Path(sys.argv[1]).read_bytes()
    out = pathlib.Path(sys.argv[2])
    counts = {"qml": 0, "png": 0}
    for kind, found in (("qml", qml_sources(data)), ("png", icons(data))):
        (out / kind).mkdir(parents=True, exist_ok=True)
        for at, content in found:
            (out / kind / f"{at:08x}.{kind}").write_bytes(content)
            counts[kind] += 1
    print(f"wrote {counts['qml']} page sources and {counts['png']} icons to {out}")


if __name__ == "__main__":
    main()
