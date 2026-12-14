"""The vendored gateway is upstream, byte for byte. UPSTREAM.md in that directory is the record."""

import hashlib
import re
from pathlib import Path

VENDOR = Path(__file__).resolve().parents[1] / "vendor" / "sogou-revival"
ROW = re.compile(r"^\| `([\w.]+)` \| `([0-9a-f]{64})` \|$", re.MULTILINE)
FILES = [
    "LICENSE",
    "PROTOCOL_REPORT.md",
    "generate_certs.py",
    "sogou_revival_server.py",
    "test_revival_server.py",
]


def test_every_vendored_file_matches_the_hash_recorded_in_upstream_md():
    recorded = dict(ROW.findall((VENDOR / "UPSTREAM.md").read_text(encoding="utf-8")))

    assert sorted(recorded) == FILES
    for name, digest in recorded.items():
        assert hashlib.sha256((VENDOR / name).read_bytes()).hexdigest() == digest, name
