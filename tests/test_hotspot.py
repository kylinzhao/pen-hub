"""The pen as a hotspot of its own: `pen-unified/hotspot_once.sh`.

The helper runs here the way it runs on the pen, under `sh`, with every tool it
calls and every path it writes taken from the environment. hostapd and dnsmasq
are sleeps that write their pid file and their command line the way a process
shows it in /proc; pidof reads those files, since a Mac has no pidof; `ip` keeps
the addresses of wlan0 in a file, which the dhcpcd stub fills in a moment after
it starts, as a lease arrives. The recorder's own helper runs for real between
them, with the stubs of `tests/test_recorder.py`. What is checked is what the
hook reads back: one line of JSON an answer, what was started and stopped, and
what the pen is left on.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import signal
import subprocess
import time
from pathlib import Path

import pytest

from tests.test_recorder import STUBS as RECORDER_STUBS
from tests.test_unified import ES6, ROOT, UNIFIED

HELPER = UNIFIED / "hotspot_once.sh"
WARM = '[ -n "${STUB_WARM:-}" ] && exit 0\n'
# Every daemon says what it is the way a process does on Linux, in its cmdline.
SAYS_ITSELF = """mkdir -p "$PROC/$$"
{ printf '%s\\0' "$0"; for a in "$@"; do printf '%s\\0' "$a"; done; } >"$PROC/$$/cmdline"
"""
STAY = "while :; do sleep 1; done\n"
STUBS = {
    "hostapd": WARM
    + SAYS_ITSELF
    + """pidfile=""
while [ $# -gt 0 ]; do
    case "$1" in
        -P) pidfile=$2; shift 2 ;;
        *) conf=$1; shift ;;
    esac
done
echo "hostapd $*" >>"$STUB_DIR/calls.log"
if [ -n "${HOSTAPD_FAIL:-}" ]; then
    echo "nl80211: Could not configure driver mode"
    echo "wlan0: Unable to setup interface."
    exit 1
fi
grep -q '^ssid=' "$conf" || exit 1
grep -q '^logger_stdout_level=' "$conf" || exit 1
# what keeps the first beacon and message 3 the same on the real pen
grep -q '^ieee80211w=0$' "$conf" || exit 1
grep -q '^wmm_enabled=0$' "$conf" || exit 1
echo $$ >"$pidfile"
echo "wlan0: AP-ENABLED"
"""
    + STAY,
    "dnsmasq": WARM
    + SAYS_ITSELF
    + """pidfile=""; conf=""
while [ $# -gt 0 ]; do
    case "$1" in
        --pid-file=*) pidfile=${1#--pid-file=} ;;
        --conf-file=*) conf=${1#--conf-file=} ;;
    esac
    shift
done
echo "dnsmasq --conf-file=$conf --pid-file=$pidfile" >>"$STUB_DIR/calls.log"
[ -z "${DNSMASQ_FAIL:-}" ] || exit 1
echo $$ >"$pidfile"
"""
    + STAY,
    # pidof the way the pen's busybox prints: every process it finds on one
    # line, a space between (2026-12-16: a look that read a line as one pid
    # found no server while a request was served). A file named pidof.blind
    # in the stubs' directory makes one look at the share server find nothing.
    "pidof": WARM
    + """if [ -r "$STUB_DIR/pidof.blind" ] && [ "$*" = sharehttpd ]; then
    rm -f "$STUB_DIR/pidof.blind"
    exit 0
fi
found=""
for name in "$@"; do
    for f in "$PROC"/*/cmdline; do
        [ -r "$f" ] || continue
        first=$(tr '\\0' '\\n' <"$f" | head -n 1)
        [ "${first##*/}" = "$name" ] && { p=${f%/*}; found="$found ${p##*/}"; }
    done
done
[ -z "$found" ] || echo "${found# }"
exit 0
""",
    # The addresses of wlan0 live in one file, a line each.
    "ip": WARM
    + """echo "ip $*" >>"$STUB_DIR/calls.log"
case "$1 $2" in
    "-4 -o")
        [ -s "$STUB_DIR/wlan.addr" ] || exit 0
        echo "2: wlan0    inet $(head -n 1 "$STUB_DIR/wlan.addr")/24 scope global wlan0"
        echo "       valid_lft forever preferred_lft forever"
        ;;
    "addr flush") : >"$STUB_DIR/wlan.addr" ;;
    "addr add") echo "${3%%/*}" >>"$STUB_DIR/wlan.addr" ;;
    "link show")
        echo "2: wlan0: <BROADCAST,MULTICAST,UP,LOWER_UP> mtu 1500 qdisc pfifo_fast"
        echo "    link/ether 20:4e:f6:94:60:31 brd ff:ff:ff:ff:ff:ff"
        ;;
esac
exit 0
""",
    "wpa_supplicant": WARM
    + """echo "wpa_supplicant $*" >>"$STUB_DIR/calls.log"
"""
    + SAYS_ITSELF
    + STAY,
    "dhcpcd": WARM
    + """echo "dhcpcd $*" >>"$STUB_DIR/calls.log"
"""
    + SAYS_ITSELF
    + """sleep "${DHCP_DELAY:-0.3}"
echo "${DHCP_IP:-192.168.118.137}" >>"$STUB_DIR/wlan.addr"
"""
    + STAY,
}
WPA_LINE = "{stubs}/wpa_supplicant -B -i wlan0 -c /userdata/cfg/wpa_supplicant.conf"
DHCPCD_LINE = "{stubs}/dhcpcd wlan0 -AL -t 0"


@pytest.fixture(scope="session")
def stubs(tmp_path_factory) -> Path:
    root = tmp_path_factory.mktemp("stubs")
    for name, body in {**RECORDER_STUBS, **STUBS}.items():
        path = root / name
        path.write_text(f"#!/bin/sh\n{body}", encoding="utf-8")
        path.chmod(0o755)
        subprocess.run([str(path)], env={**os.environ, "STUB_WARM": "1"}, check=True, timeout=60)
    return root


class Pen:
    """The helper, the directories it writes and the knobs of its stubs."""

    def __init__(self, root: Path, stubs: Path) -> None:
        self.stubs = stubs
        self.knobs = root / "knobs"
        self.knobs.mkdir()
        self.work = root / "work"
        self.proc = root / "proc"
        self.proc.mkdir()
        self.key = root / "hotspot.key"
        self.rec = root / "recordings"
        self.rec.mkdir()
        self.children: list[subprocess.Popen] = []
        self.env = {
            "PATH": os.defpath,
            "STUB_DIR": str(self.knobs),
            "WORK": str(self.work),
            "PROC": str(self.proc),
            "KEYFILE": str(self.key),
            "REC_DIR": str(self.rec),
            "UNIFIED": str(root / "unified"),
            "RECORDER": str(UNIFIED / "recorder_once.sh"),
            "HOSTAPD": str(stubs / "hostapd"),
            "DNSMASQ": str(stubs / "dnsmasq"),
            "PIDOF": str(stubs / "pidof"),
            "IPCMD": str(stubs / "ip"),
            "AP_WATCH": "0.3",
            "STA_WAIT": "6",
            # the recorder's own tools, the stubs of its tests
            "ARECORD": str(stubs / "arecord"),
            "LAME": str(stubs / "lame"),
            "DATE": str(stubs / "date"),
            "DF": str(stubs / "df"),
            "IW": str(stubs / "iw"),
            "SHAREHTTPD": str(stubs / "sharehttpd"),
        }

    def run(self, verb: str, env: dict | None = None) -> dict:
        """One call of the helper, as the hook makes it: its one line of JSON."""
        self.reap()
        proc = subprocess.run(
            ["sh", str(HELPER), verb],
            env={**self.env, **(env or {})},
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
        assert proc.stderr == "", f"{verb} said on stderr: {proc.stderr}"
        assert proc.stdout.count("\n") == 1 and proc.stdout.endswith("\n"), proc.stdout
        return json.loads(proc.stdout)

    def on(self, env: dict | None = None) -> dict:
        return self.run("ap-on", env)

    def off(self) -> dict:
        return self.run("ap-off")

    def state(self) -> dict:
        return self.run("ap-state")

    def calls(self, program: str) -> list[list[str]]:
        path = self.knobs / "calls.log"
        lines = path.read_text().splitlines() if path.is_file() else []
        return [line.split() for line in lines if line.startswith(f"{program} ")]

    def had_call(self, words: str) -> bool:
        """Whether `ip` was asked for these words, in any order of the rest."""
        path = self.knobs / "calls.log"
        lines = path.read_text().splitlines() if path.is_file() else []
        return any(line.startswith("ip ") and words in line for line in lines)

    def on_wifi(self) -> None:
        """The pen as its boot script leaves it: wpa_supplicant, a lease, dhcpcd."""
        self.start(WPA_LINE)
        assert self.wait_until(lambda: self.running("wpa_supplicant")), (
            "wpa_supplicant did not start"
        )
        (self.knobs / "wlan.addr").write_text("192.168.118.137\n")
        self.start(DHCPCD_LINE)
        assert self.wait_until(lambda: self.running("dhcpcd")), "dhcpcd did not start"

    def off_wifi(self) -> None:
        """The pen where nothing has it on a Wi-Fi."""
        (self.knobs / "wlan.addr").write_text("")

    def start(self, line: str) -> None:
        self.children.append(
            subprocess.Popen(
                ["sh", "-c", line.format(stubs=self.stubs)],
                env=self.env,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
            )
        )

    def reap(self) -> None:
        """What this test started and has ended is reaped, as a pen's init would."""
        for child in self.children:
            child.poll()

    def running(self, program: str) -> list[int]:
        """The pids of the stubs named so that are alive."""
        self.reap()
        found = subprocess.run(
            [str(self.stubs / "pidof"), program],
            env={**self.env, "STUB_WARM": ""},
            capture_output=True,
            text=True,
            check=True,
        ).stdout.split()
        return [int(pid) for pid in found if self.alive(int(pid))]

    def address(self) -> str:
        path = self.knobs / "wlan.addr"
        return path.read_text().split("\n")[0] if path.is_file() and path.read_text() else ""

    @staticmethod
    def alive(pid: int) -> bool:
        """Whether a pid runs. One this test started is reaped here, so that a
        stub that was stopped does not linger as a zombie that answers `kill 0`."""
        try:
            done, _ = os.waitpid(pid, os.WNOHANG)
        except ChildProcessError:
            try:
                os.kill(pid, 0)
            except ProcessLookupError:
                return False
            return True
        return done == 0

    def wait_until(self, holds, timeout: float = 10.0) -> bool:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if holds():
                return True
            time.sleep(0.1)
        return holds()

    def sweep(self) -> None:
        """Whatever a test left running is killed: every pid that wrote a cmdline."""
        for entry in self.proc.iterdir():
            try:
                os.kill(int(entry.name), signal.SIGKILL)
            except (ValueError, ProcessLookupError, PermissionError):
                pass


@pytest.fixture
def pen(tmp_path, stubs) -> Pen:
    pen = Pen(tmp_path, stubs)
    yield pen
    pen.sweep()


def test_the_helper_is_posix_sh_for_the_pens_busybox_ash():
    subprocess.run(["sh", "-n", str(HELPER)], check=True)
    dash = shutil.which("dash")
    if dash:
        subprocess.run([dash, "-n", str(HELPER)], check=True)


def test_with_nothing_on_the_pen_is_not_a_hotspot_and_not_on_a_wifi(pen):
    assert pen.state() == {"ok": True, "ap": {"on": False}, "wifi": {"on": False}}
    assert pen.calls("hostapd") == []


def test_on_takes_the_pen_off_its_wifi_and_makes_it_a_hotspot_with_a_password(pen, stubs):
    pen.on_wifi()
    assert pen.state() == {"ok": True, "ap": {"on": False}, "wifi": {"on": True}}
    wpa = pen.running("wpa_supplicant")

    on = pen.on()

    token = on["ap"]["url"].removeprefix("http://10.201.126.1/").removesuffix("/")
    assert on == {
        "ok": True,
        "ap": {
            "on": True,
            "ssid": "TR205-6031",
            "pass": on["ap"]["pass"],
            "url": on["ap"]["url"],
            "stations": 0,
        },
    }
    assert (
        on["ap"]["url"] == f"http://10.201.126.1/{token}/" and len(token) == 8 and token.isdigit()
    )
    assert len(on["ap"]["pass"]) == 8 and on["ap"]["pass"].isdigit()
    assert not any(pen.alive(pid) for pid in wpa), "the pen left its Wi-Fi"
    assert pen.running("wpa_supplicant") == [] and pen.running("dhcpcd") == []
    assert pen.address() == "10.201.126.1"

    conf = (pen.work / "ap-hostapd.conf").read_text()
    for line in [
        "interface=wlan0",
        "driver=nl80211",
        "ssid=TR205-6031",
        "channel=1",
        "wpa=2",
        "wpa_key_mgmt=WPA-PSK",
        f"wpa_passphrase={on['ap']['pass']}",
        "ieee80211w=0",
        "wmm_enabled=0",
    ]:
        assert f"{line}\n" in conf, line
    assert (pen.work / "ap-hostapd.conf").stat().st_mode & 0o777 == 0o600, (
        "the password is for root"
    )
    dns = (pen.work / "ap-dnsmasq.conf").read_text()
    for line in [
        "interface=wlan0",
        "listen-address=10.201.126.1",
        "dhcp-range=10.201.126.50,10.201.126.150,12h",
        "dhcp-leasefile=" + str(pen.work / "ap.leases"),
    ]:
        assert f"{line}\n" in dns, line
    # The recorder's share server serves on the hotspot's address, by its own helper.
    assert pen.calls("sharehttpd")[0][1:4] == ["10.201.126.1", "80", token]
    assert pen.had_call("addr flush dev wlan0")

    # The name and the password are kept: the next time is the same hotspot.
    assert pen.key.read_text().splitlines() == ["TR205-6031", on["ap"]["pass"]]
    assert pen.key.stat().st_mode & 0o777 == 0o600, "for root alone"

    assert pen.state() == {
        "ok": True,
        "ap": {
            "on": True,
            "ssid": "TR205-6031",
            "pass": on["ap"]["pass"],
            "url": on["ap"]["url"],
            "stations": 0,
        },
        "wifi": {"on": False},
    }
    (pen.work / "ap.leases").write_text(
        "1000 20:4e:f6:94:60:31 10.201.126.50 phone *\n"
        "2000 20:4e:f6:94:60:32 10.201.126.51 tablet *\n"
    )
    assert pen.state()["ap"]["stations"] == 2

    again = pen.on()
    again["ap"].pop("stations")
    without_stations = {**on, "ap": {k: v for k, v in on["ap"].items() if k != "stations"}}
    assert again == without_stations, "on again is the same hotspot, started once"
    assert len(pen.calls("hostapd")) == 1 and len(pen.calls("dnsmasq")) == 1


def test_off_stops_the_hotspot_and_puts_the_pen_back_on_its_wifi_as_it_ran(pen):
    pen.on_wifi()
    on = pen.on()
    hostapd, dnsmasq, server = (
        pen.running("hostapd"),
        pen.running("dnsmasq"),
        pen.running("sharehttpd"),
    )

    off = pen.off()

    assert off == {"ok": True, "ap": {"on": False}, "wifi": {"on": True}}
    for pid in hostapd + dnsmasq + server:
        assert not pen.alive(pid), pid
    assert pen.address() == "192.168.118.137"
    assert len(pen.running("wpa_supplicant")) == 1 and len(pen.running("dhcpcd")) == 1
    assert pen.calls("wpa_supplicant")[1][1:] == [
        "-B",
        "-i",
        "wlan0",
        "-c",
        "/userdata/cfg/wpa_supplicant.conf",
    ], "started again the way it ran"
    assert pen.state() == {"ok": True, "ap": {"on": False}, "wifi": {"on": True}}
    assert (
        not (pen.work / "ap-hostapd.conf").exists() and not (pen.work / "ap-station.cmds").exists()
    )
    assert on["ap"]["on"] is True
    assert pen.off() == {"ok": True, "ap": {"on": False}, "wifi": {"on": True}}, "off twice"
    assert len(pen.calls("wpa_supplicant")) == 2, "and nothing was started a second time"


def test_a_pen_on_no_wifi_opens_the_hotspot_and_closes_back_on_no_wifi(pen):
    pen.off_wifi()

    assert pen.on()["ap"]["on"] is True
    assert pen.state()["wifi"] == {"on": False}

    assert pen.off() == {"ok": True, "ap": {"on": False}, "wifi": {"on": False}}
    assert pen.calls("wpa_supplicant") == [] and pen.calls("dhcpcd") == []


def test_a_missing_tool_is_said_before_the_pen_leaves_its_wifi(pen):
    pen.on_wifi()
    wpa = pen.running("wpa_supplicant")

    for tool, name in [("HOSTAPD", "hostapd"), ("DNSMASQ", "dnsmasq")]:
        assert pen.on(env={tool: "/no/such/" + name}) == {
            "ok": False,
            "error": "no_tool",
            "tool": name,
            "ap": {"on": False},
        }
    assert all(pen.alive(pid) for pid in wpa), "the pen is still on its Wi-Fi"
    assert pen.state()["wifi"] == {"on": True}
    assert pen.calls("hostapd") == [] and pen.calls("dnsmasq") == []


def test_a_key_that_cannot_be_kept_is_said_before_the_pen_leaves_its_wifi(pen, tmp_path):
    pen.on_wifi()
    (tmp_path / "file").write_text("a file where a directory would be needed")

    assert pen.on(env={"KEYFILE": f"{tmp_path}/file/hotspot.key"}) == {
        "ok": False,
        "error": "no_key",
        "ap": {"on": False},
    }
    assert pen.state()["wifi"] == {"on": True}


def test_a_hostapd_that_cannot_make_a_hotspot_leaves_the_pen_as_it_was(pen):
    pen.on_wifi()
    before = len(pen.calls("wpa_supplicant"))

    failed = pen.on(env={"HOSTAPD_FAIL": "driver"})

    assert failed == {
        "ok": False,
        "error": "hostapd",
        "log": "wlan0: Unable to setup interface.",
        "ap": {"on": False},
        "wifi": {"on": True},
    }
    assert pen.address() == "192.168.118.137"
    assert len(pen.calls("wpa_supplicant")) == before + 1, "started again once"
    assert pen.calls("dnsmasq") == [] and pen.calls("sharehttpd") == []


def test_a_dnsmasq_that_does_not_start_takes_the_hotspot_down_again(pen):
    pen.on_wifi()

    failed = pen.on(env={"DNSMASQ_FAIL": "1"})

    assert failed["error"] == "dnsmasq" and failed["ap"] == {"on": False}
    assert failed["wifi"] == {"on": True}
    assert pen.running("hostapd") == [] and pen.address() == "192.168.118.137"


def test_without_the_share_server_the_hotspot_is_not_left_half_open(pen):
    pen.on_wifi()

    failed = pen.on(env={"SHAREHTTPD": f"{pen.rec}/no-such-server"})

    assert failed["error"] == "no_server" and failed["wifi"] == {"on": True}
    assert pen.running("hostapd") == [] and pen.running("dnsmasq") == []


def test_when_the_share_server_has_left_by_its_idle_rule_the_hotspot_goes_too(pen):
    pen.on_wifi()
    assert pen.on()["ap"]["on"] is True

    for pid in pen.running("sharehttpd"):
        os.kill(pid, signal.SIGKILL)

    assert pen.wait_until(
        lambda: pen.state() == {"ok": True, "ap": {"on": False}, "wifi": {"on": True}}
    ), "the pen was left a hotspot with nothing on it"
    assert pen.running("hostapd") == [] and pen.running("dnsmasq") == []


def test_when_something_else_takes_the_interface_down_the_hotspot_closes_too(pen):
    pen.on_wifi()
    assert pen.on()["ap"]["on"] is True
    assert len(pen.running("sharehttpd")) == 1

    # hostapd ends when another program sets the interface down (2026-12-16,
    # 21:19, the stock app's Wi-Fi reconnect); the server lives on.
    for pid in pen.running("hostapd"):
        os.kill(pid, signal.SIGKILL)

    assert pen.wait_until(
        lambda: pen.running("sharehttpd") == [] and pen.address() == "192.168.118.137"
    ), "the server was left serving a hotspot that is not there"
    assert pen.running("dnsmasq") == []
    assert len(pen.running("wpa_supplicant")) == 1


def a_server_on_a_lost_pid_file(pen) -> str:
    """The hotspot open, its pid file blank (pidof is all a look has) and, when
    asked, a request being served: a second process of the server's name."""
    pen.on_wifi()
    token = pen.on()["ap"]["url"].removeprefix("http://10.201.126.1/").removesuffix("/")
    (pen.work / "share.pid").write_text("")
    return token


def test_a_request_being_served_does_not_hide_the_share_server_from_the_watch(pen, stubs):
    token = a_server_on_a_lost_pid_file(pen)
    pen.start(f"{stubs}/sharehttpd 10.201.126.1 80 {token} /tmp/nowhere 900")
    assert pen.wait_until(lambda: len(pen.running("sharehttpd")) == 2), "no request"

    time.sleep(1.0)  # three looks of the watch, 0.3 s apart

    assert pen.state()["ap"]["on"] is True, "the hotspot went while a page was served"
    assert pen.running("hostapd")
    assert pen.off()["wifi"] == {"on": True}


def test_one_look_that_finds_no_server_is_not_the_end_of_the_hotspot(pen):
    a_server_on_a_lost_pid_file(pen)

    blind = pen.knobs / "pidof.blind"
    for _ in range(3):
        blind.write_text("")
        assert pen.wait_until(lambda: not blind.exists()), "no look came"
        time.sleep(0.5)  # the next look, with the server in sight

    assert pen.state()["ap"]["on"] is True, "one blind look took the hotspot away"
    assert pen.running("hostapd")
    assert pen.off()["wifi"] == {"on": True}


def test_a_dnsmasq_of_somebody_elses_is_left_alone(pen, stubs):
    pen.on_wifi()
    theirs_dir = pen.knobs.parent / "theirs"
    theirs_dir.mkdir()
    shutil.copy(stubs / "dnsmasq", theirs_dir / "dnsmasq")
    subprocess.Popen(
        [
            str(theirs_dir / "dnsmasq"),
            "--conf-file=/etc/dnsmasq.conf",
            f"--pid-file={pen.knobs}/theirs.pid",
        ],
        env={**pen.env},
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )
    assert pen.wait_until(lambda: len(pen.running("dnsmasq")) == 1), "it did not start"
    theirs = pen.running("dnsmasq")

    assert pen.on()["ap"]["on"] is True
    assert len(pen.running("dnsmasq")) == 2, "ours is one beside it"
    assert pen.off()["wifi"] == {"on": True}

    assert pen.running("dnsmasq") == theirs, "ours is gone and theirs was left alone"


def test_an_unknown_verb_is_answered(pen):
    assert pen.run("ap-nothing") == {"ok": False, "error": "unknown_verb"}


def test_the_page_opens_the_hotspot_where_no_wifi_is_shared_and_shows_what_to_join():
    page = (UNIFIED / "RecorderPage.qml").read_text(encoding="utf-8")

    assert not ES6.search(page)
    verbs = set(re.findall(r'"(ap-[a-z-]+)"', page))
    assert verbs == {"ap-on", "ap-off", "ap-state"}
    for verb in verbs:  # the hook takes [a-z0-9-], 23 characters at most
        assert len(verb) <= 23 and re.fullmatch(r"[a-z0-9-]+", verb), verb
    dispatcher = (UNIFIED / "pen_cmd.sh").read_text(encoding="utf-8")
    assert 'ap-*) exec "$UNIFIED/hotspot_once.sh" "$verb" ;;' in dispatcher
    # The hotspot is the road where no Wi-Fi is shared; with one, the page shares on it.
    assert 'if (recorder.shareError === "no_wifi")\n            return "ap-on"' in page
    assert '"笔没有连 Wi-Fi：点传到手机，笔会自己开热点"' in page
    assert '"Wi-Fi  " + recorder.apSsid' in page and '"密码  " + recorder.apPass' in page
    assert '"rec-share-on"' in page and '"rec-share-off"' in page


def test_hotspot_1_is_three_files_of_unified_1_under_a_name_of_its_own():
    # The same bytes go on the pen, but `rollback hotspot-1` gives back the
    # dispatcher and the page of before and takes one file away; the single
    # system stays, and a hotspot that runs is turned off by the way out.
    batches = ROOT / "pen-batches"
    mine, whole = batches / "hotspot-1", batches / "unified-1"
    lines = [
        line.split("|")
        for line in (mine / "manifest").read_text().splitlines()
        if line and not line.startswith("#")
    ]
    whole_lines = {
        (name.strip(), path.strip(), mode.strip())
        for name, path, mode in (
            line.split("|")
            for line in (whole / "manifest").read_text().splitlines()
            if line and not line.startswith("#")
        )
    }
    assert len(lines) == 3
    for name, path, mode in lines:
        assert (name.strip(), path.strip(), mode.strip()) in whole_lines, name
        assert (mine / name.strip()).read_bytes() == (whole / name.strip()).read_bytes(), name

    after = (mine / "after-rollback.sh").read_text()
    assert "hotspot_once.sh ap-off" in after and "rm -rf" not in after
    # The pre-flight runs in the pen's RAM and never takes it off its Wi-Fi.
    check = (mine / "check.sh").read_text()
    assert "ap-state" in check and "ap-on" not in check
