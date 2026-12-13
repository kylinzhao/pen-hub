"""`python -m pen_hub.revival` as the home server runs it.

The checks start the real process on this machine, on free ports, with Hermes
pointed at a closed port. They talk to it the way the stock app does: plain
HTTP under Sogou's host names, and HTTPS to 127.0.0.1 under the host name
api.zhiyin.sogou.com, checked against the root CA the gateway made.
"""

import http.client
import json
import os
import shutil
import signal
import socket
import ssl
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

import pytest

from tests.revival_rig import closed_port

ROOT = Path(__file__).resolve().parents[2]
ZHIYIN = "api.zhiyin.sogou.com"
FAILURE = "家里的大脑现在没有回应，请稍后再问一次。"
ENGLISH_FAILURE = "The brain at home is not answering right now. Please ask again later."
NO_PROXY = urllib.request.build_opener(urllib.request.ProxyHandler({}))
OPENSSL = shutil.which("openssl")


def free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return int(probe.getsockname()[1])


def four_ports() -> tuple[int, int, int, int]:
    return tuple(free_port() for _ in range(4))  # type: ignore[return-value]


def environment(certs: Path, ports: tuple[int, int, int, int]) -> dict[str, str]:
    http, https, companion_http, companion_https = ports
    return {
        **os.environ,
        "PEN_HUB_BIND_HOST": "127.0.0.1",
        "PEN_HUB_REVIVAL_HTTP_PORT": str(http),
        "PEN_HUB_REVIVAL_HTTPS_PORT": str(https),
        "PEN_HUB_REVIVAL_COMPANION_HTTP_PORT": str(companion_http),
        "PEN_HUB_REVIVAL_COMPANION_HTTPS_PORT": str(companion_https),
        "PEN_HUB_REVIVAL_CERTS_DIR": str(certs),
        "PEN_HUB_ASR_MODEL_DIR": "no-such-directory",
        "PEN_HUB_HERMES_BASE_URL": f"http://127.0.0.1:{closed_port()}/v1",
    }


def portal_is_up(port: int) -> bool:
    request = urllib.request.Request(f"http://127.0.0.1:{port}/tr/wifi/test.do")
    try:
        with NO_PROXY.open(request, timeout=1) as response:
            return response.status == 204
    except OSError:
        return False


def start(env: dict[str, str], port: int) -> subprocess.Popen:
    """Run the gateway and wait until the portal check answers on `port`."""
    process = subprocess.Popen(
        [sys.executable, "-u", "-m", "pen_hub.revival"],
        cwd=ROOT,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    deadline = time.monotonic() + 20
    while not portal_is_up(port):
        if process.poll() is not None or time.monotonic() > deadline:
            output = process.communicate()[0]
            raise AssertionError(f"the gateway did not start:\n{output}")
        time.sleep(0.05)
    return process


def stop(process: subprocess.Popen, sig: signal.Signals) -> tuple[int, str]:
    process.send_signal(sig)
    try:
        output = process.communicate(timeout=40)[0]
    except subprocess.TimeoutExpired:
        process.kill()
        process.communicate()
        raise AssertionError(f"the gateway ignored {sig.name} for 40 s") from None
    return process.returncode, output


def plain(port: int, host: str, method: str, path: str, body: bytes | None = None):
    """Plain HTTP under one of Sogou's host names, the way /etc/hosts on the
    pen sends it."""
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    try:
        connection.request(method, path, body=body, headers={"Host": host})
        response = connection.getresponse()
        return response.status, response.read()
    finally:
        connection.close()


class PenHttps(http.client.HTTPSConnection):
    """HTTPS to 127.0.0.1 under the host name the pen sends. The handshake
    carries that name, and the certificate is checked against it."""

    def __init__(self, port: int, ca_pem: str) -> None:
        super().__init__(
            ZHIYIN, port, timeout=10, context=ssl.create_default_context(cafile=ca_pem)
        )

    def connect(self) -> None:
        sock = socket.create_connection(("127.0.0.1", self.port), self.timeout)
        self.sock = self._context.wrap_socket(sock, server_hostname=ZHIYIN)


def secure(port: int, ca_pem: str, method: str, path: str, payload: dict | None = None):
    connection = PenHttps(port, ca_pem)
    try:
        body = None if payload is None else json.dumps(payload, ensure_ascii=False).encode()
        connection.request(method, path, body=body, headers={"Content-Type": "application/json"})
        response = connection.getresponse()
        return response.status, json.loads(response.read())
    finally:
        connection.close()


def ask_over_http(port: int) -> dict:
    form = urllib.parse.urlencode({"query_text": "现在几点"}).encode()
    status, body = plain(port, "tr.teemo.cn", "POST", "/api/little/timo/qa", form)
    assert status == 200
    return json.loads(body)


@pytest.mark.parametrize("sig", [signal.SIGTERM, signal.SIGINT])
def test_the_gateway_serves_four_ports_and_stops_cleanly(tmp_path, sig):
    certs = tmp_path / "certs"
    http, https, companion_http, companion_https = four_ports()
    process = start(environment(certs, (http, https, companion_http, companion_https)), http)
    try:
        for port in (http, companion_http):
            assert plain(port, "test01.iot.sogou.com", "GET", "/tr/wifi/test.do") == (204, b"")
        assert plain(http, "tr.teemo.cn", "GET", "/free/common/time")[0] == 404
        assert ask_over_http(companion_http) == {
            "code": 200,
            "msg": "success",
            "data": {
                "query_text": "现在几点",
                "intention": "ENCYCLOPEDIA",
                "answer": {"answer_text": FAILURE},
            },
        }

        ca_pem = str(certs / "revival_root_ca.pem")
        for port in (https, companion_https):
            status, health = secure(port, ca_pem, "GET", "/health")
            assert status == 200
            assert health["asr_backend"] == "none"
            assert sorted(health["bound_ports"]["http"]) == sorted([http, companion_http])
        pair = {
            "config": {"source_language_code": "zh-cmn-Hans-CN", "target_language_code": "en-US"},
            "text": "你好",
        }
        status, translated = secure(https, ca_pem, "POST", "/apis/mt/v1/translate_text", pair)
        assert status == 200
        assert translated == {"translated_text": ENGLISH_FAILURE}
    except BaseException:
        process.kill()
        process.communicate()
        raise

    code, output = stop(process, sig)
    assert code == 0, output
    assert "Traceback" not in output
    assert "busy, skipping" not in output


def test_a_restart_at_once_takes_back_a_port_left_in_time_wait(tmp_path):
    """A connection the server closed first keeps its port in TIME_WAIT for
    30 s on macOS. Upstream's port probe read that as busy and skipped the
    port until the next start."""
    certs = tmp_path / "certs"
    http, https, companion_http, companion_https = four_ports()
    listener = socket.socket()
    listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    listener.bind(("127.0.0.1", http))
    listener.listen(1)
    client = socket.create_connection(("127.0.0.1", http))
    served, _ = listener.accept()
    listener.close()
    served.close()
    client.close()
    with socket.socket() as probe:
        with pytest.raises(OSError):
            probe.bind(("127.0.0.1", http))

    process = start(
        environment(certs, (http, https, companion_http, companion_https)), companion_http
    )
    try:
        assert portal_is_up(http), "the port in TIME_WAIT was skipped"
        assert ask_over_http(http)["data"]["answer"]["answer_text"] == FAILURE
    except BaseException:
        process.kill()
        process.communicate()
        raise

    code, output = stop(process, signal.SIGTERM)
    assert code == 0
    assert "busy, skipping" not in output


def make_certs(certs: Path, *args: str) -> dict:
    result = subprocess.run(
        [sys.executable, "-m", "pen_hub.revival", "--make-certs", *args],
        cwd=ROOT,
        env={**os.environ, "PEN_HUB_REVIVAL_CERTS_DIR": str(certs)},
        capture_output=True,
        text=True,
        check=True,
    )
    return json.loads(result.stdout)


def test_make_certs_writes_one_set_and_the_second_run_keeps_it(tmp_path):
    certs = tmp_path / "certs"
    meta = make_certs(certs, "--ip", "192.168.50.203")
    made = {path.name: path.read_bytes() for path in certs.iterdir()}

    assert set(made) == {
        "revival_root_ca.key",
        "revival_root_ca.pem",
        "server_key.pem",
        "server_cert.pem",
        "ca_hashes.json",
        *meta["capath_files"],
    }
    assert len(meta["capath_files"]) == 2
    assert "192.168.50.203" in meta["san_ips"]
    for name in meta["capath_files"]:
        assert made[name] == made["revival_root_ca.pem"], "a hash file is a copy of the root CA"

    again = make_certs(certs, "--ip", "192.168.50.203")

    assert {path.name: path.read_bytes() for path in certs.iterdir()} == made
    assert again["subject_hash"] == meta["subject_hash"]


@pytest.mark.skipif(not OPENSSL, reason="openssl is not on the PATH")
def test_the_certificate_covers_the_names_the_pen_sends(tmp_path):
    meta = make_certs(tmp_path / "certs", "--ip", "192.168.50.203")

    verified = subprocess.run(
        [OPENSSL, "verify", "-CAfile", meta["ca_pem"], meta["server_cert"]],
        capture_output=True,
        text=True,
    )
    certificate = subprocess.run(
        [OPENSSL, "x509", "-in", meta["server_cert"], "-noout", "-text"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout

    assert verified.returncode == 0, verified.stdout + verified.stderr
    for name in ("DNS:api.zhiyin.sogou.com", "DNS:tr.teemo.cn", "DNS:test01.iot.sogou.com"):
        assert name in certificate
    assert "IP Address:192.168.50.203" in certificate
