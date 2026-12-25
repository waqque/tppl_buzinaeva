import argparse
import csv
import math
import queue
import signal
import socket
import struct
import threading
import time
from dataclasses import dataclass
from pathlib import Path

DEFAULT_HOSTS = ("95.163.237.76", "84.237.21.36")
AUTH_KEY = b"isu_pt"
AUTH_OK = b"granted"
GET_CMD = b"get"

CONNECT_TIMEOUT = 1.5
AUTH_TIMEOUT = 3.0
IO_TIMEOUT = 2.0
FRAGMENT_TIMEOUT = 0.25
FLUSH_EVERY = 50
_STOP = object()


@dataclass(frozen=True)
class ServerConfig:
    name: str
    port: int
    packet_size: int
    fmt: str
    csv_file: str
    header: tuple[str, ...]


SERVERS = (
    ServerConfig("server1", 5123, 15, ">Qfh", "temp_pressure.csv", ("timestamp_us", "temperature", "pressure")),
    ServerConfig("server2", 5124, 21, ">Qiii", "accel.csv", ("timestamp_us", "x", "y", "z")),
)


def parse_packet(packet: bytes, cfg: ServerConfig) -> tuple | None:
    if len(packet) != cfg.packet_size or sum(packet[:-1]) % 256 != packet[-1]:
        return None
    return struct.unpack(cfg.fmt, packet[:-1])


def is_normal_value(values: tuple, cfg: ServerConfig) -> bool:
    if values[0] <= 0:
        return False
    if cfg.name == "server1":
        _, temp, press = values
        if not math.isfinite(temp) or not (-100.0 <= temp <= 150.0) or not (300 <= press <= 1500):
            return False
    return True


def recv_packet(sock: socket.socket, size: int, deadline: float) -> bytes | None:
    rem = deadline - time.time()
    if rem <= 0:
        return None
    sock.settimeout(min(IO_TIMEOUT, rem))
    chunk = sock.recv(4096)
    if not chunk:
        raise ConnectionError("EOF")

    buf = bytearray(chunk)
    while len(buf) < size:
        rem = deadline - time.time()
        if rem <= 0:
            break
        sock.settimeout(min(FRAGMENT_TIMEOUT, rem))
        try:
            more = sock.recv(size - len(buf))
        except socket.timeout:
            break
        if not more:
            break
        buf.extend(more)
    return bytes(buf)


class Collector:
    def __init__(self, cfg: ServerConfig, hosts: tuple[str, ...], conns: int,
                 deadline: float, stop: threading.Event, out_dir: Path = Path(".")) -> None:
        self.cfg = cfg
        self.hosts = hosts
        self.conns = conns
        self.deadline = deadline
        self.stop = stop
        self.out_path = out_dir / cfg.csv_file
        self.q: queue.Queue = queue.Queue()
        self.lock = threading.Lock()
        self.received = 0
        self.valid = 0
        self.saved = 0
        self.host_idx = 0
        self.workers: list[threading.Thread] = []
        self.writer: threading.Thread | None = None

    def _rem(self) -> float:
        return self.deadline - time.time()

    def _done(self) -> bool:
        return self.stop.is_set() or self._rem() <= 0

    def _connect(self) -> socket.socket | None:
        with self.lock:
            start = self.host_idx

        for shift in range(len(self.hosts)):
            rem = self._rem()
            if self.stop.is_set() or rem <= 0:
                return None

            idx = (start + shift) % len(self.hosts)
            sock = None
            try:
                sock = socket.create_connection((self.hosts[idx], self.cfg.port), timeout=min(CONNECT_TIMEOUT, rem))
                sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)

                rem = self._rem()
                if rem <= 0:
                    raise OSError("deadline")
                sock.settimeout(min(AUTH_TIMEOUT, rem))
                sock.sendall(AUTH_KEY)

                auth = bytearray()
                while len(auth) < len(AUTH_OK):
                    rem = self._rem()
                    if rem <= 0:
                        break
                    sock.settimeout(min(AUTH_TIMEOUT, rem))
                    part = sock.recv(len(AUTH_OK) - len(auth))
                    if not part:
                        break
                    auth.extend(part)
                    if not AUTH_OK.startswith(auth):
                        break

                if bytes(auth) == AUTH_OK:
                    with self.lock:
                        self.host_idx = idx
                    return sock
            except OSError:
                pass

            if sock is not None:
                try:
                    sock.close()
                except OSError:
                    pass
        return None

    def _worker(self, start_delay: float = 0.0) -> None:
        if start_delay > 0:
            rem = self._rem()
            if rem <= 0 or self.stop.wait(min(start_delay, rem)):
                return

        backoff = 0.1
        while not self._done():
            sock = self._connect()
            if sock is None:
                rem = self._rem()
                if rem > 0 and not self.stop.is_set():
                    self.stop.wait(min(backoff, rem))
                backoff = min(backoff * 2, 2.0)
                continue

            backoff = 0.1
            try:
                while not self._done():
                    sock.settimeout(min(IO_TIMEOUT, max(0.05, self._rem())))
                    sock.sendall(GET_CMD)
                    pkt = recv_packet(sock, self.cfg.packet_size, self.deadline)
                    if pkt is None:
                        break
                    rec = parse_packet(pkt, self.cfg)
                    with self.lock:
                        self.received += 1
                        if rec is not None:
                            self.valid += 1
                    if rec is None:
                        break
                    if is_normal_value(rec, self.cfg):
                        self.q.put(rec)
            except OSError:
                pass
            finally:
                try:
                    sock.close()
                except OSError:
                    pass

    def _write_csv(self) -> None:
        seen = set()
        pending = 0
        with self.out_path.open("w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f, lineterminator="\n")
            writer.writerow(self.cfg.header)
            f.flush()
            while True:
                item = self.q.get()
                if item is _STOP:
                    break
                key = (item[0], "nan", item[2]) if len(item) == 3 and item[1] != item[1] else item
                if key not in seen:
                    seen.add(key)
                    writer.writerow(item)
                    with self.lock:
                        self.saved += 1
                    pending += 1
                    if pending >= FLUSH_EVERY or self.q.empty():
                        f.flush()
                        pending = 0
            if pending:
                f.flush()

    def start(self) -> None:
        self.writer = threading.Thread(target=self._write_csv)
        self.writer.start()
        self.workers = [
            threading.Thread(target=self._worker, args=(i * 0.125,), daemon=True)
            for i in range(self.conns)
        ]
        for w in self.workers:
            w.start()

    def join(self) -> tuple[int, int, int]:
        for w in self.workers:
            w.join()
        self.q.put(_STOP)
        if self.writer is not None:
            self.writer.join()
        return self.received, self.valid, self.saved


def run_collection(duration: float = 60.0, hosts: tuple[str, ...] = DEFAULT_HOSTS,
                   conns: int = 4, servers: tuple[ServerConfig, ...] = SERVERS,
                   out_dir: Path = Path(".")) -> dict[str, tuple[int, int, int]]:
    stop = threading.Event()
    deadline = time.time() + duration
    prev = {}
    if threading.current_thread() is threading.main_thread():
        for sig in (signal.SIGINT, signal.SIGTERM):
            try:
                prev[sig] = signal.getsignal(sig)
                signal.signal(sig, lambda *_: stop.set())
            except (ValueError, OSError):
                pass

    collectors = [Collector(s, hosts, conns, deadline, stop, out_dir) for s in servers]
    started: list[Collector] = []
    try:
        for c in collectors:
            c.start()
            started.append(c)
        while not stop.is_set():
            rem = deadline - time.time()
            if rem <= 0:
                break
            stop.wait(min(0.25, rem))
        stop.set()
        return {c.cfg.name: c.join() for c in collectors}
    except BaseException:
        stop.set()
        for c in started:
            c.join()
        raise
    finally:
        stop.set()
        for sig, h in prev.items():
            try:
                signal.signal(sig, h)
            except (ValueError, OSError):
                pass


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Сбор показаний с двух сетевых датчиков.")
    parser.add_argument("--duration", type=float, default=60.0, help="Время сбора в секундах (по умолчанию 60).")
    args = parser.parse_args(argv)
    if args.duration <= 0:
        parser.error("--duration должен быть > 0")

    stats = run_collection(args.duration)
    for srv in SERVERS:
        r, v, s = stats[srv.name]
        valid_pct = (v / r * 100) if r else 0.0
        print(f"{srv.name}: received={r}, valid={v} ({valid_pct:.1f}%), saved={s}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
