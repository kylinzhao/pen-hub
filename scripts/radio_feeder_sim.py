#!/usr/bin/env python3
"""feeder_sim.py — a stand-in that mimics, in Python, exactly the logic the
pen's busybox sh HLS feeder will run: poll the playlist, pick segments from
MEDIA-SEQUENCE that are new and not yet fetched, download them one at a time
with curl-equivalent (urllib), write bytes to stdout in order, pace by EXTINF,
stop after --seconds or when the playlist stops advancing.

Usage: feeder_sim.py <url> <seconds>
Its stdout goes into ffmpeg/ffprobe, just like the pen's `| gst-launch-1.0 fdsrc`.
"""

import re
import subprocess
import sys
import time

url, seconds = sys.argv[1], float(sys.argv[2])
CURL = ["curl", "-4", "--noproxy", "*", "-sS", "-m", "12"]


def fetch(u, binary=False):
    out = subprocess.run(CURL + [u], capture_output=True)
    if out.returncode != 0:
        return None
    return out.stdout if binary else out.stdout.decode("utf-8", "replace")


def resolve(base, line):
    line = line.strip()
    if line.startswith("//"):
        scheme = base.split(":")[0]
        return scheme + ":" + line
    if line.startswith("http"):
        return line
    if line.startswith("/"):
        m = re.match(r"^(https?://[^/]+)", base)
        return m.group(1) + line
    m = re.match(r"^(https?://.*/)", base)
    return m.group(1) + line


start = time.time()
seq = None  # EXT-X-MEDIA-SEQUENCE of last playlist
have = set()  # segment names fetched
written = 0
stop = False
playlist = url
while not stop and time.time() - start < seconds:
    text = fetch(playlist)
    if not text or "#EXTM3U" not in text:
        time.sleep(1)
        continue
    text = text.replace("\r", "")
    # follow master -> first media playlist
    if "#EXT-X-STREAM-INF" in text:
        first = [ln for ln in text.splitlines() if ln and not ln.startswith("#")][0]
        playlist = resolve(url, first)
        continue
    newseq = int(re.search(r"EXT-X-MEDIA-SEQUENCE:(\d+)", text).group(1))
    dur = float(re.search(r"EXT-X-TARGETDURATION:(\d+)", text).group(1))
    entries = re.findall(r"#EXTINF:([\d.]+),[^\n]*\n([^\s#][^\n]*)", text)
    if seq is not None and newseq <= seq - len(entries) - 1:
        # playlist went backwards badly; reinit
        have = set()
    seq = newseq
    advanced = False
    for d, seg in entries:
        key = seg.split("?")[0]
        if key in have:
            continue
        have.add(key)
        advanced = True
        su = resolve(playlist, seg)
        data = fetch(su, binary=True)
        if data:
            sys.stdout.buffer.write(data)
            sys.stdout.buffer.flush()
            written += len(data)
            time.sleep(min(float(d) * 0.8, 1.0))  # pace a bit behind realtime
        if time.time() - start > seconds:
            stop = True
            break
    if not advanced:
        time.sleep(dur / 2.0)  # playlist not advancing: wait half a window
print(f"\n[feeder] wrote {written} bytes in {time.time() - start:.1f}s", file=sys.stderr)
