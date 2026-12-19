#!/usr/bin/env python3
# tr205_tftp_server.py — minimal RFC1350 TFTP server (RRQ + WRQ, blksize option)
# for shuttling chunk files with the Sogou TR205 pen over Wi-Fi (busybox tftp).
#   python3 tr205_tftp_server.py <base_dir> [port]
#
# Files live directly under base_dir; names are restricted to [A-Za-z0-9._-].
# A WRQ is written to <name>.part and renamed only when its final (short) block
# has arrived, so "the final name exists" means "the file is complete".
# One failed transfer never stops the server (the Mac's DHCP address once changed
# mid-backup and took the whole process down).
import os
import re
import socket
import sys
import threading
import time

BASE = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else ".")
PORT = int(sys.argv[2]) if len(sys.argv) > 2 else 9069
BLK_DEFAULT = 512
TIMEOUT = 3.0
RETRIES = 12
GRACE = 4.0
NAME_RE = re.compile(r"^[A-Za-z0-9._-]{1,128}$")
ACTIVE = set()  # file names with a transfer in flight
ACTIVE_LOCK = threading.Lock()

OP_RRQ, OP_WRQ, OP_DATA, OP_ACK, OP_ERR, OP_OACK = 1, 2, 3, 4, 5, 6

ERR_MSG = {
    0: "not defined",
    1: "file not found",
    2: "access violation",
    3: "disk full",
    4: "illegal operation",
    5: "unknown transfer id",
    6: "file already exists",
    7: "no such user",
    8: "bad option",
}


def log(msg):
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


def parse_request(data):
    """-> (opcode, filename, options). options start after filename and mode."""
    opcode = int.from_bytes(data[0:2], "big")
    parts = data[2:].split(b"\x00")
    if opcode not in (OP_RRQ, OP_WRQ) or len(parts) < 3:
        return opcode, None, {}
    fname = parts[0].decode("ascii", "replace")
    opts = {}
    rest = parts[2:]
    for i in range(0, len(rest) - 1, 2):
        opts[rest[i].decode("ascii", "replace").lower()] = rest[i + 1].decode("ascii", "replace")
    return opcode, fname, opts


def send(sock, pkt, addr, what):
    try:
        sock.sendto(pkt, addr)
        return True
    except OSError as e:  # EHOSTUNREACH while the peer's address is in flux
        log(f"{what}: send failed ({e})")
        return False


def send_error(sock, addr, code):
    msg = ERR_MSG.get(code, "error").encode()
    send(sock, bytes([0, OP_ERR, 0, code]) + msg + b"\x00", addr, "error")


def handle_wrq(sock, addr, fname, blksize):
    path = os.path.join(BASE, fname)
    tmp = path + ".part"
    if os.path.exists(tmp):
        os.remove(tmp)
    if blksize == BLK_DEFAULT:
        send(sock, bytes([0, OP_ACK, 0, 0]), addr, f"WRQ {fname}")
    else:
        oack = bytes([0, OP_OACK]) + b"blksize\x00" + str(blksize).encode() + b"\x00"
        send(sock, oack, addr, f"WRQ {fname}")

    expected = 1
    last_ack = bytes([0, OP_ACK, 0, 0])
    total = 0
    misses = 0
    sock.settimeout(TIMEOUT)
    f = open(tmp, "wb")
    try:
        while True:
            try:
                data, raddr = sock.recvfrom(blksize + 8)
            except socket.timeout:
                misses += 1
                if misses > RETRIES:
                    log(f"WRQ {fname}: no progress at block {expected} ({total} bytes)")
                    return False
                send(sock, last_ack, addr, f"WRQ {fname}")
                continue
            op = int.from_bytes(data[0:2], "big")
            if op == OP_ERR:
                log(f"WRQ {fname}: client error: {data[4:-1].decode('ascii', 'replace')}")
                return False
            if op != OP_DATA:
                continue
            block = int.from_bytes(data[2:4], "big")
            payload = data[4:]
            if block == expected:
                misses = 0
                f.write(payload)
                total += len(payload)
                last_ack = bytes([0, OP_ACK]) + block.to_bytes(2, "big")
                expected += 1
                if len(payload) < blksize:
                    # publish the file before the client can see the final ACK
                    f.close()
                    os.replace(tmp, path)
                    log(f"WRQ {fname}: saved {total} bytes")
                    send(sock, last_ack, raddr, f"WRQ {fname}")
                    # Keep this TID alive briefly. If the final ACK is lost the client
                    # retransmits the last block; answering it here avoids the ICMP
                    # "port unreachable" that makes busybox tftp restart from a new WRQ.
                    sock.settimeout(GRACE)
                    deadline = time.monotonic() + GRACE
                    while time.monotonic() < deadline:
                        try:
                            data, raddr = sock.recvfrom(blksize + 8)
                        except (socket.timeout, OSError):
                            break
                        if (
                            int.from_bytes(data[0:2], "big") == OP_DATA
                            and int.from_bytes(data[2:4], "big") == block
                        ):
                            send(sock, last_ack, raddr, f"WRQ {fname}")
                    return True
                # a lost ACK only makes the client retransmit; never fatal here
                send(sock, last_ack, raddr, f"WRQ {fname}")
            elif block == expected - 1:
                send(sock, last_ack, raddr, f"WRQ {fname}")
            # any other block number is outside the window: ignore
    except OSError as e:
        log(f"WRQ {fname}: aborted ({e})")
        return False
    finally:
        if not f.closed:
            f.close()
            if os.path.exists(tmp):
                os.remove(tmp)


def handle_rrq(sock, addr, fname, blksize):
    path = os.path.join(BASE, fname)
    if not os.path.isfile(path):
        send_error(sock, addr, 1)
        return False
    sock.settimeout(TIMEOUT)
    raddr = addr
    if blksize != BLK_DEFAULT:
        oack = bytes([0, OP_OACK]) + b"blksize\x00" + str(blksize).encode() + b"\x00"
        # wait for ACK0 of the OACK
        for _ in range(RETRIES):
            if not send(sock, oack, addr, f"RRQ {fname}"):
                return False
            try:
                data, raddr = sock.recvfrom(1024)
            except socket.timeout:
                continue
            except OSError as e:
                log(f"RRQ {fname}: aborted ({e})")
                return False
            op = int.from_bytes(data[0:2], "big")
            if op == OP_ERR:
                log(f"RRQ {fname}: client rejected the options")
                return False
            if op == OP_ACK and int.from_bytes(data[2:4], "big") == 0:
                break
        else:
            log(f"RRQ {fname}: no ACK for the option negotiation")
            return False
    # plain RFC1350 (no options): the server opens with DATA block 1 directly
    block = 0
    sent = 0
    with open(path, "rb") as f:
        while True:
            block = (block % 65535) + 1
            chunk = f.read(blksize)
            pkt = bytes([0, OP_DATA]) + block.to_bytes(2, "big") + chunk
            acked = False
            for _ in range(RETRIES):
                if not send(sock, pkt, raddr, f"RRQ {fname}"):
                    return False
                try:
                    data, raddr = sock.recvfrom(1024)
                except socket.timeout:
                    continue
                except OSError as e:
                    log(f"RRQ {fname}: aborted ({e})")
                    return False
                op = int.from_bytes(data[0:2], "big")
                if op == OP_ERR:
                    log(f"RRQ {fname}: client aborted")
                    return False
                if op != OP_ACK:
                    continue
                acked_block = int.from_bytes(data[2:4], "big")
                if acked_block == block:
                    acked = True
                    break
                if acked_block != block - 1:
                    continue  # stale ack: retransmit current block
            if not acked:
                log(f"RRQ {fname}: timeout at block {block}")
                return False
            sent += len(chunk)
            if len(chunk) < blksize:
                log(f"RRQ {fname}: sent {sent} bytes")
                return True


def make_socket():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:  # bursts on a busy Wi-Fi link overflow the small default buffers
        s.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 4 * 1024 * 1024)
        s.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, 1024 * 1024)
    except OSError:
        pass
    return s


def main():
    os.makedirs(BASE, exist_ok=True)
    srv = make_socket()
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind(("0.0.0.0", PORT))
    log(
        f"TFTP server on 0.0.0.0:{PORT} base={BASE} rcvbuf={srv.getsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF)}"
    )
    while True:
        try:
            data, addr = srv.recvfrom(2048)
        except OSError:
            continue
        opcode, fname, opts = parse_request(data)
        if fname is None or not NAME_RE.match(fname):
            send_error(srv, addr, 4)
            continue
        try:
            blksize = max(8, min(int(opts.get("blksize", BLK_DEFAULT)), 65464))
        except ValueError:
            blksize = BLK_DEFAULT
        # One thread per transfer. A single-threaded server once spent 36s on a
        # stale request while the real transfer timed out behind it.
        with ACTIVE_LOCK:
            if fname in ACTIVE:
                continue  # duplicate request; the transfer in flight answers it
            ACTIVE.add(fname)
        threading.Thread(
            target=run_transfer, args=(opcode, fname, blksize, addr), daemon=True
        ).start()


def run_transfer(opcode, fname, blksize, addr):
    xfer = make_socket()
    try:
        if opcode == OP_WRQ:
            if os.path.exists(os.path.join(BASE, fname)):
                # a client restarting after its transfer already finished: never clobber
                send_error(xfer, addr, 6)
                return
            handle_wrq(xfer, addr, fname, blksize)
        elif opcode == OP_RRQ:
            handle_rrq(xfer, addr, fname, blksize)
        else:
            send_error(xfer, addr, 4)
    except OSError as e:
        log(f"{fname}: transfer failed ({e})")
    except Exception as e:  # a malformed packet must not stop the server
        log(f"{fname}: unexpected {type(e).__name__}: {e}")
    finally:
        xfer.close()
        with ACTIVE_LOCK:
            ACTIVE.discard(fname)


if __name__ == "__main__":
    main()
