"""Blow a picture up N times, each pixel a block: tools/ui_preview/blowup.py IN.png N

The pen's panel is 320 by 170, too small on a Mac to judge a line or a letter.
The block copy keeps every pixel as the pen draws it; a smooth scale would
invent edges the pen never shows.
"""

from __future__ import annotations

import sys
from pathlib import Path

from PIL import Image

source, times = Path(sys.argv[1]), int(sys.argv[2])
picture = Image.open(source).convert("RGB")
out = source.with_name(f"{source.stem}-{times}x.png")
picture.resize((picture.width * times, picture.height * times), Image.NEAREST).save(out)
print(f"saved {out} ({out.stat().st_size} bytes)")
