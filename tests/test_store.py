"""The recordings and the library move to the pen's big partition (the owner,
2026-12-17: “肯定要挪啊，音乐和录音都应该用那 2GB”; docs/research/recorder.md
section 2): `pen-scripts/to_store.sh`, which batch storage-1 runs on the pen,
and the batch's own files.

to_store.sh runs here under `sh` on two folders of a temporary directory, the
way it runs on the pen, and so does the rehearsal its pre-flight makes on the
pen in RAM. What the pen's BusyBox makes of it is read there, in check.sh.
"""

from __future__ import annotations

import hashlib
import os
import re
import subprocess
from pathlib import Path

from tests.test_unified import ROOT

SCRIPT = ROOT / "pen-scripts" / "to_store.sh"
BATCH = ROOT / "pen-batches" / "storage-1"
HELPERS = ("recorder_once.sh", "memo_once.sh", "lib_once.sh", "lib_play.sh")
PATH = "/usr/bin:/bin:/usr/sbin:/sbin"  # sha256sum, comm and cmp, as on the pen by name
# The two folders as the pen has them: a recording and its line, a memo's part
# (a dotfile), a song on its way in, the table, an empty folder.
FILES = {
    "recordings/a.mp3": b"one recording",
    "recordings/index.tsv": b"a line\n",
    "recordings/.memo-1.part": b"a part",
    "music/incoming/aaaabbbb.mp3": b"a song",
    "music/library.tsv": b"a line\n",
}


def sample(root: Path) -> None:
    for path, body in FILES.items():
        (root / path).parent.mkdir(parents=True, exist_ok=True)
        (root / path).write_bytes(body)
    (root / "music" / "incoming" / "empty").mkdir()
    (root / "memos" / "heard").mkdir(parents=True)
    (root / "memos" / "heard" / "memo-1").write_bytes(b"")


def move(*roots, env: dict | None = None, umask: int = 0o022) -> subprocess.CompletedProcess:
    """One call under `sh`. The umask is the pen's adb shell's, 000, only when a test asks."""
    return subprocess.run(
        ["sh", str(SCRIPT), *roots],
        env={"PATH": PATH} | (env or {}),
        preexec_fn=lambda: os.umask(umask),
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )


def marked(text: str, mark: str) -> list[str]:
    """The lines of an answer that start with a mark, the first line too."""
    return [line for line in text.splitlines() if line.startswith(mark)]


def whats(folder: Path) -> dict[str, bytes]:
    """The files below a real folder, with an empty folder marked as such."""
    found = {str(p.relative_to(folder)): p.read_bytes() for p in folder.rglob("*") if p.is_file()}
    return found | {str(p.relative_to(folder)): None for p in folder.rglob("*") if p.is_dir()}


def test_both_folders_move_and_the_old_names_stay_as_links(tmp_path):
    old, new = tmp_path / "old", tmp_path / "new"
    sample(old)

    done = move(old, new)

    assert (done.returncode, done.stderr) == (0, ""), done.stderr
    assert len(marked(done.stdout, "STORE-MOVED: ")) == 2, done.stdout
    for name in ("recordings", "music"):
        assert (old / name).is_symlink(), name
        assert os.readlink(old / name) == str(new / name)
    assert whats(new / "recordings") == {
        "a.mp3": b"one recording",
        "index.tsv": b"a line\n",
        ".memo-1.part": b"a part",
    }
    assert whats(new / "music") == {
        "incoming": None,
        "incoming/empty": None,
        "incoming/aaaabbbb.mp3": b"a song",
        "library.tsv": b"a line\n",
    }
    # through the links the files are found, as anything naming the old path does
    assert (old / "recordings" / "a.mp3").read_bytes() == b"one recording"
    assert (old / "music" / "incoming" / "aaaabbbb.mp3").read_bytes() == b"a song"
    # and nothing beside the two moved
    assert (old / "memos" / "heard" / "memo-1").read_bytes() == b""
    assert sorted(p.name for p in new.iterdir()) == ["music", "recordings"]
    assert not (tmp_path / "to-store.old").exists()


def test_it_runs_again_for_nothing(tmp_path):
    old, new = tmp_path / "old", tmp_path / "new"
    sample(old)
    assert move(old, new).returncode == 0
    (new / "recordings" / "b.mp3").write_bytes(b"made after the move")

    again = move(old, new)

    assert (again.returncode, again.stderr) == (0, ""), again.stderr
    assert len(marked(again.stdout, "already a link: ")) == 2, again.stdout
    assert sorted(p.name for p in (new / "recordings").iterdir()) == [
        ".memo-1.part",
        "a.mp3",
        "b.mp3",
        "index.tsv",
    ]
    assert (old / "recordings" / "b.mp3").read_bytes() == b"made after the move"


def test_a_folder_that_is_not_there_leaves_the_other_one_empty(tmp_path):
    old, new = tmp_path / "old", tmp_path / "new"
    (old / "recordings").mkdir(parents=True)
    (old / "recordings" / "a.mp3").write_bytes(b"one recording")

    done = move(old, new)

    assert (done.returncode, done.stderr) == (0, ""), done.stderr
    assert len(marked(done.stdout, "STORE-MOVED: ")) == 1, done.stdout
    assert len(marked(done.stdout, "not there to move: ")) == 1 and "old/music" in done.stdout
    assert sorted(p.name for p in new.iterdir()) == ["music", "recordings"]
    assert whats(new / "music") == {}


def test_the_folders_it_makes_are_755_whatever_the_umask(tmp_path):
    """A batch is installed under adb's umask, 000: on the pen the first move
    made 777 folders (2026-12-17 21:55)."""
    old, new = tmp_path / "old", tmp_path / "new"
    sample(old)

    done = move(old, new, umask=0)

    assert (done.returncode, done.stderr) == (0, ""), done.stderr
    for folder in (new, new / "recordings", new / "music"):
        assert oct(folder.stat().st_mode & 0o777) == "0o755", folder
    assert oct((new / "music" / "incoming").stat().st_mode & 0o777) == "0o755"  # copied as it was


def test_a_copy_that_cannot_be_made_leaves_the_old_folder(tmp_path):
    old, new = tmp_path / "old", tmp_path / "new"
    sample(old)
    # A file under the new name that cannot be written over.
    (new / "recordings").mkdir(parents=True)
    (new / "recordings" / "a.mp3").write_bytes(b"somebody's")
    (new / "recordings" / "a.mp3").chmod(0o444)

    done = move(old, new)

    assert done.returncode == 1, done.stdout
    assert (
        "STORE-MOVE-FAILED: the copy of recordings did not finish; nothing was removed"
        in done.stdout
    )
    assert not (old / "recordings").is_symlink() and (old / "recordings").is_dir()
    assert whats(old / "recordings") == {
        "a.mp3": b"one recording",
        "index.tsv": b"a line\n",
        ".memo-1.part": b"a part",
    }
    # the other folder is nobody's business of the first one's
    assert (old / "music").is_symlink()


def test_a_copy_that_differs_leaves_both_old_folders(tmp_path):
    old, new = tmp_path / "old", tmp_path / "new"
    sample(old)
    # A sha256sum that answers another hash under the new name: the copy is whole
    # and still not taken for it.
    real = subprocess.run(
        ["sh", "-c", "command -v sha256sum"], env={"PATH": PATH}, text=True, capture_output=True
    ).stdout.strip()
    (tmp_path / "bin").mkdir()
    zeros = "0" * 64
    (tmp_path / "bin" / "sha256sum").write_text(
        f'#!/bin/sh\ncase "$PWD" in */new/*) echo "{zeros}  $1" ;; *) exec {real} "$@" ;; esac\n'
    )
    (tmp_path / "bin" / "sha256sum").chmod(0o755)

    done = move(old, new, env={"PATH": f"{tmp_path / 'bin'}:{PATH}"})

    assert done.returncode == 1, done.stdout
    assert done.stdout.count("are not under the new name whole; nothing was removed") == 2, (
        done.stdout
    )
    assert done.stdout.count("  ./a.mp3") == 1, (
        done.stdout
    )  # the file that was not found whole is named
    for name in ("recordings", "music"):
        assert not (old / name).is_symlink() and (old / name).is_dir(), name
    assert (old / "recordings" / "a.mp3").read_bytes() == b"one recording"


def test_bad_calls(tmp_path):
    assert move(tmp_path / "old").returncode == 2
    assert move(tmp_path / "old", tmp_path / "old").returncode == 2
    assert move(tmp_path / "old", "relative/new").returncode == 2
    assert not (tmp_path / "old").exists() and not Path("relative").exists()


def test_the_rehearsal_of_the_pre_flight_passes_here_too():
    """check.sh's last part moves a sample tree twice and fails a third move on
    purpose; it runs on the pen in its RAM before anything is written, and here
    under this Mac's sh and tools."""
    src = (BATCH / "check.src").read_text(encoding="utf-8")
    rehearsal = src[src.index("# The move itself, in RAM") :]
    (Path("/tmp") / "pen-batch-ram").mkdir(exist_ok=True)

    done = subprocess.run(
        ["sh", "-c", rehearsal],
        env={"PATH": PATH, "b": str(BATCH)},
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )

    assert (done.returncode, done.stderr) == (0, ""), done.stderr or done.stdout
    assert done.stdout.rstrip("\n").endswith("storage-1: the pre-flight passed"), done.stdout
    assert "STORE-MOVED: recordings ->" in done.stdout and "already a link: " in done.stdout
    assert not Path("/tmp/pen-batch-ram/to-store").exists()


def test_the_batch_carries_the_sources_and_the_hashes_come_from_git():
    lines = [
        line for line in (BATCH / "manifest").read_text().splitlines() if not line.startswith("#")
    ]
    assert lines == [
        *(f"{name} | /userdata/vibewand/unified/{name} | 755" for name in HELPERS),
        "to_store.sh | /userdata/vibewand/unified/to_store.sh | 755",
    ]
    for name in HELPERS:
        assert (BATCH / name).read_bytes() == (ROOT / "pen-unified" / name).read_bytes(), name
    assert (BATCH / "to_store.sh").read_bytes() == SCRIPT.read_bytes()
    own = {"make.sh", "check.src", "check.sh", "post.sh", "after-rollback.sh", "manifest"}
    listed = {line.split("|")[0].strip() for line in lines}
    everything = {str(f.relative_to(BATCH)) for f in BATCH.rglob("*") if f.is_file()}
    assert everything == own | listed, everything ^ (own | listed)
    for name in ("check.sh", "post.sh", "after-rollback.sh", "to_store.sh"):
        subprocess.run(["sh", "-n", str(BATCH / name)], check=True)

    # The pre-flight writes over no helper that is not the one the batch was cut
    # from: those four hashes are the blobs of one commit, read from git by make.sh.
    make = (BATCH / "make.sh").read_text()
    base = re.search(r'BASE="\$\{BASE:-([0-9a-f]+)\}"', make).group(1)
    check = (BATCH / "check.sh").read_text()
    assert "#@BEFORE@" not in check
    pinned = re.findall(r"^([0-9a-f]{64})  (\S+)$", check, re.M)
    assert [name for _, name in pinned] == list(HELPERS)
    for digest, name in pinned:
        blob = subprocess.run(
            ["git", "-C", str(ROOT), "show", f"{base}:pen-unified/{name}"],
            capture_output=True,
            check=True,
        ).stdout
        assert hashlib.sha256(blob).hexdigest() == digest, name
    assert (BATCH / "check.sh").read_text() == (BATCH / "check.src").read_text().replace(
        "#@BEFORE@\n", "".join(f"{digest}  {name}\n" for digest, name in pinned)
    )

    # The move waits for a recording, a song or the share server, and names the two roots.
    post = (BATCH / "post.sh").read_text()
    for probe in [
        "grep -q '\"rec\":false'",
        'grep -q \'"share":{"on":false\'',
        '*\'"phase":"playing"\'* | *\'"phase":"paused"\'*',
        "STORE-MOVE-DEFERRED",
        'sh "$U/to_store.sh" /userdata/vibewand /mnt/sdcard/vibewand',
    ]:
        assert probe in post, probe
    # and a rollback moves nothing back
    back = (BATCH / "after-rollback.sh").read_text()
    assert "rm " not in back and "/mnt/sdcard/vibewand" in back
