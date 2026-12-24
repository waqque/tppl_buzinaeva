import csv
import io
import socket
import struct
import sys
import tempfile
import threading
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import main as app


def make_pkt(fmt: str, *vals, bad_crc: bool = False) -> bytes:
    raw = struct.pack(fmt, *vals)
    crc = (sum(raw) + int(bad_crc)) & 0xFF
    return raw + bytes([crc])


class MockServer:
    def __init__(self, handler) -> None:
        self.handler = handler
        self.sock = socket.socket()
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.sock.bind(("127.0.0.1", 0))
        self.port = self.sock.getsockname()[1]
        self.sock.listen(16)
        self.sock.settimeout(0.1)
        self.stop_ev = threading.Event()
        self.thread = threading.Thread(target=self._serve, daemon=True)

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *_):
        self.stop_ev.set()
        self.sock.close()
        self.thread.join(timeout=1)

    def _serve(self) -> None:
        while not self.stop_ev.is_set():
            try:
                conn, _ = self.sock.accept()
            except OSError:
                continue
            threading.Thread(target=self._client, args=(conn,), daemon=True).start()

    def _client(self, conn: socket.socket) -> None:
        with conn:
            conn.settimeout(0.5)
            try:
                if conn.recv(6) != app.AUTH_KEY:
                    return
                conn.sendall(app.AUTH_OK)
                while not self.stop_ev.is_set():
                    if conn.recv(3) != app.GET_CMD:
                        break
                    resp = self.handler()
                    if resp is None:
                        break
                    conn.sendall(resp)
            except OSError:
                pass


class TestReliableCollector(unittest.TestCase):
    def test_parse_packet(self) -> None:
        s1, s2 = app.SERVERS
        self.assertEqual(app.parse_packet(make_pkt(">Qfh", 10, 21.5, 1013), s1), (10, 21.5, 1013))
        self.assertEqual(app.parse_packet(make_pkt(">Qiii", 20, -1, 0, 981), s2), (20, -1, 0, 981))
        self.assertIsNone(app.parse_packet(make_pkt(">Qfh", 10, 21.5, 1013, bad_crc=True), s1))
        self.assertIsNone(app.parse_packet(b"short", s1))

    def test_parallel_collection_faults_and_dedup(self) -> None:
        lock, n1, n2 = threading.Lock(), [0], [0]

        def gen1():
            with lock:
                n1[0] += 1
                i = n1[0]
            if i % 9 == 0:
                return None
            if i % 7 == 0:
                return make_pkt(">Qfh", i, 20.0, 1000, bad_crc=True)
            if i % 4 == 0:
                return make_pkt(">Qfh", 1, 21.5, 1010)
            return make_pkt(">Qfh", 100 + i, 21.5, 1000 + i % 20)

        def gen2():
            with lock:
                n2[0] += 1
                i = n2[0]
            if i % 6 == 0:
                return b"cut"
            return make_pkt(">Qiii", 200 + i, i, -i, i * 2)

        with MockServer(gen1) as srv1, MockServer(gen2) as srv2, tempfile.TemporaryDirectory() as tmp:
            cfgs = (
                app.ServerConfig("server1", srv1.port, 15, ">Qfh", "temp_pressure.csv", app.SERVERS[0].header),
                app.ServerConfig("server2", srv2.port, 21, ">Qiii", "accel.csv", app.SERVERS[1].header),
            )
            res = app.run_collection(0.4, ("127.0.0.1",), 4, cfgs, Path(tmp))

            r1, v1, sv1 = res["server1"]
            r2, v2, sv2 = res["server2"]
            self.assertTrue(r1 > v1 >= sv1 > 0)
            self.assertTrue(r2 > v2 == sv2 > 0)

            for cfg, saved in ((cfgs[0], sv1), (cfgs[1], sv2)):
                with (Path(tmp) / cfg.csv_file).open(encoding="utf-8") as f:
                    rows = list(csv.reader(f))
                self.assertEqual(tuple(rows[0]), cfg.header)
                self.assertEqual(len(rows) - 1, saved)
                self.assertEqual(len(set(map(tuple, rows[1:]))), saved)

    def test_server_isolation_and_failover(self) -> None:
        lock, cnt = threading.Lock(), [0]
        def gen():
            with lock:
                cnt[0] += 1
                i = cnt[0]
            return make_pkt(">Qiii", i, 1, 2, 3)

        with socket.socket() as dead:
            dead.bind(("127.0.0.1", 0))
            dead_port = dead.getsockname()[1]

        real_connect = socket.create_connection
        def fake_connect(addr, *args, **kwargs):
            if addr[0] == "dead-host":
                raise OSError("unreachable")
            return real_connect(addr, *args, **kwargs)

        with MockServer(gen) as srv2, tempfile.TemporaryDirectory() as tmp:
            cfgs = (
                app.ServerConfig("server1", dead_port, 15, ">Qfh", "temp_pressure.csv", app.SERVERS[0].header),
                app.ServerConfig("server2", srv2.port, 21, ">Qiii", "accel.csv", app.SERVERS[1].header),
            )
            with patch.object(socket, "create_connection", side_effect=fake_connect):
                res = app.run_collection(0.4, ("dead-host", "127.0.0.1"), 2, cfgs, Path(tmp))
            self.assertEqual(res["server1"][2], 0)
            self.assertGreater(res["server2"][2], 0)

    def test_cli_output(self) -> None:
        fake = {"server1": (10, 8, 7), "server2": (12, 11, 11)}
        buf = io.StringIO()
        with patch.object(app, "run_collection", return_value=fake), redirect_stdout(buf):
            self.assertEqual(app.main(["--duration", "5"]), 0)
        self.assertEqual(
            buf.getvalue(),
            "server1: received=10, valid=8, saved=7\nserver2: received=12, valid=11, saved=11\n",
        )


if __name__ == "__main__":
    unittest.main()
