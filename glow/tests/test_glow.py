from contextlib import contextmanager
import queue
import runpy
import sys
import threading
from unittest.mock import patch

import pytest

import client as client_mod
import simulator as simulator_mod
from client import GlowClient, open_client, run_demo_frames
from glow_lang import (
    DeviceError,
    Interpreter,
    LedState,
    LexerError,
    MAX_REPEAT_COUNT,
    MAX_WAIT_MS,
    ParserError,
    SemanticError,
    build_frame,
    check_semantics,
    effective_channel,
    parse,
    tokenize,
)
from main import main, run_source
from simulator import is_valid_frame, run_simulator


class FakeStream:
    def __init__(self, responses, fail_w=False, fail_r=False):
        self.written = []
        self._res = list(responses)
        self.fail_w = fail_w
        self.fail_r = fail_r
        self.closed = False

    def write(self, data: bytes) -> int:
        if self.fail_w:
            raise OSError("w")
        self.written.append(data.decode("ascii"))
        return len(data)

    def flush(self) -> None:
        pass

    def readline(self) -> bytes:
        if self.fail_r:
            raise OSError("r")
        return self._res.pop(0) if self._res else b""

    def close(self) -> None:
        self.closed = True


class PtyEnd:
    def __init__(self, rx: "queue.Queue[bytes]", tx: "queue.Queue[bytes]") -> None:
        self._rx = rx
        self._tx = tx
        self._buf = bytearray()

    def write(self, data: bytes) -> int:
        self._tx.put(data)
        return len(data)

    def flush(self) -> None:
        pass

    def read(self, n: int = 1) -> bytes:
        while len(self._buf) < n:
            chunk = self._rx.get()
            if not chunk:
                break
            self._buf.extend(chunk)
        out = bytes(self._buf[:n])
        del self._buf[:n]
        return out

    def readline(self) -> bytes:
        line = bytearray()
        while (b := self.read(1)):
            line.extend(b)
            if b == b"\n":
                break
        return bytes(line)

    def close(self) -> None:
        self._tx.put(b"")


@contextmanager
def virtual_simulator():
    q1, q2 = queue.Queue(), queue.Queue()
    sim_end, cli_end = PtyEnd(q2, q1), PtyEnd(q1, q2)
    thread = threading.Thread(target=run_simulator, args=(sim_end,), daemon=True)
    thread.start()
    try:
        with GlowClient(cli_end, owns_stream=True) as cli:
            yield cli, sim_end, cli_end
    finally:
        thread.join(timeout=2)
        sim_end.close()


def test_lexer_valid():
    src = "// c\nleds 8;\nset all color #ff00aa;\nset 0 brightness 50%;\nrepeat 1 {\n on all; wait 500ms; off all; wait 1 s;\n} // eof"
    tokens = tokenize(src)
    assert [t.type for t in tokens[:7]] == ["LEDS", "INTEGER", "SEMICOLON", "SET", "ALL", "COLOR", "COLOR_LITERAL"]
    assert tokens[6].value == "#FF00AA"
    assert tokens[-1].type == "EOF"


@pytest.mark.parametrize("src,line,col", [
    ("leds 1;\nset 0 color #FFF;", 2, 13),
    ("leds 1;\nset 0 color #GG0000;", 2, 13),
    ("LEDS 1;", 1, 1),
    ("leds ²;", 1, 6),
    ("leds 1;/", 1, 8),
    ("leds 1;\n @", 2, 2),
])
def test_lexer_errors(src, line, col):
    with pytest.raises(LexerError) as exc:
        tokenize(src)
    assert (exc.value.line, exc.value.col) == (line, col)


@pytest.mark.parametrize("src,line,col", [
    ("", 1, 1),
    ("leds 4\non 0;", 2, 1),
    ("leds 4;\n;", 2, 1),
    ("leds 4;\nset color #FF0000;", 2, 5),
    ("leds 4;\nset 0 on;", 2, 7),
    ("leds 4;\nset 0 brightness 50;", 2, 20),
    ("leds 4;\nwait 500;", 2, 9),
    ("leds 4;\nrepeat 2 {\n on 0;", 2, 10),
])
def test_parser_errors(src, line, col):
    with pytest.raises(ParserError) as exc:
        parse(tokenize(src))
    assert (exc.value.line, exc.value.col) == (line, col)


def test_semantic_checks():
    check_semantics(parse(tokenize("leds 2; set all color #00FF00; set 0 brightness 0%; on 1; off all; wait 0s; repeat 0 { on 1; }")))

    with pytest.raises(SemanticError) as exc:
        check_semantics(parse(tokenize("leds 3;\nset 5 brightness 150%;")))
    assert [i.format() for i in exc.value.issues] == [
        "Строка 2: индекс светодиода 5 вне диапазона 0..2",
        "Строка 2: яркость 150% вне диапазона 0-100%",
    ]

    with pytest.raises(SemanticError) as exc:
        check_semantics(parse(tokenize("leds 0;\non 0;")))
    assert len(exc.value.issues) == 2

    with pytest.raises(SemanticError) as exc:
        check_semantics(parse(tokenize(
            f"leds 1;\nrepeat 0 {{ set 2 color #FF0000; }}\nwait {MAX_WAIT_MS + 1}ms;\nrepeat {MAX_REPEAT_COUNT + 1} {{}}"
        )))
    assert [i.line for i in exc.value.issues] == [2, 3, 4]

    with pytest.raises(SemanticError, match="общее число шагов"):
        check_semantics(parse(tokenize("leds 1;\nrepeat 2000 { repeat 2000 { on 0; } }")))


def test_interpreter_simulation():
    res = run_source("leds 1;\nset 0 color #FF0000;\non 0;\nwait 500ms;\noff 0;\n")
    assert res.format_trace() == "\n".join([
        "0ms: LED 0 off, color #000000, brightness 100%",
        "0ms: LED 0 off, color #FF0000, brightness 100%",
        "0ms: LED 0 on, color #FF0000, brightness 100%",
        "500ms: LED 0 off, color #FF0000, brightness 100%",
    ])
    assert res.total_time_ms == 500
    assert res.frames[2] == "F" + "FF0000" + "000000" * 7

    res2 = run_source(
        "leds 2;\nset all color #00FF00;\nset all brightness 50%;\non all;\noff 0;\non 0;\n"
        "repeat 0 { on 1; wait 999ms; }\nrepeat 5 {}\nrepeat 2 { repeat 2 { wait 100ms; } wait 1s; }\n"
    )
    assert res2.final_leds[0].is_on
    assert res2.final_leds[0].color_hex == "#00FF00"
    assert res2.final_leds[0].brightness == 50
    assert res2.frames[3] == "F" + "008000" * 2 + "000000" * 6
    assert res2.total_time_ms == 2400
    assert effective_channel(255, 50) == 128
    assert effective_channel(1, 1) == 1

    assert run_source("leds 10;\non 9;\n").frames == []
    with pytest.raises(DeviceError):
        build_frame([LedState()] * 9)


def test_simulator_and_pty_protocol():
    assert is_valid_frame("F" + "FF0000" * 8)
    for bad in ["X" + "FF0000" * 8, "F" + "FF0000" * 7, "F" + "ZZ0000" + "FF0000" * 7, "F+" + "0" * 47, "F0x" + "0" * 46]:
        assert not is_valid_frame(bad)

    with virtual_simulator() as (cli, _sim, cli_end):
        assert run_demo_frames(cli) == ["OK", "ERR", "ERR", "ERR", "ERR"]
        assert run_demo_frames(cli) == ["OK", "ERR", "ERR", "ERR", "ERR"]
        assert cli.send_raw_frame("F" + "00FF00" * 8 + "\r") == "OK"
    assert cli_end.readline() == b""


def test_device_mode_and_client_errors(tmp_path):
    sleeps = []
    prog = parse(tokenize("leds 1; set 0 color #FF0000; on 0; wait 0ms; wait 100ms; off 0;"))
    with virtual_simulator() as (cli, _, _):
        Interpreter(device=cli, sleep_fn=sleeps.append).run(prog)
    assert sleeps == [0.1]

    with pytest.raises(DeviceError):
        Interpreter(device=GlowClient(FakeStream([]))).run(parse(tokenize("leds 9;")))
    with pytest.raises(DeviceError, match="0ms:"):
        Interpreter(device=GlowClient(FakeStream([b"ERR\n"]))).run(parse(tokenize("leds 1;")))

    s = FakeStream([b"READY\n", b"OK\n"])
    with GlowClient(s, owns_stream=False) as dev:
        dev.send_frame("F" + "000000" * 8)
    assert not s.closed

    for st in [FakeStream([b"ERR\n"]), FakeStream([b"BAD\n"]), FakeStream([]), FakeStream([], fail_w=True), FakeStream([], fail_r=True)]:
        with pytest.raises(DeviceError):
            GlowClient(st).send_frame("F" + "000000" * 8)

    with pytest.raises(DeviceError):
        open_client(str(tmp_path / "missing"))
    p = tmp_path / "pty"
    p.write_bytes(b"")
    with open_client(str(p)) as dev:
        assert isinstance(dev, GlowClient)


def test_cli_entrypoints(tmp_path, capsys):
    assert client_mod.main([]) == 1
    assert client_mod.main([str(tmp_path / "no")]) == 1
    assert simulator_mod.main([]) == 1
    assert simulator_mod.main([str(tmp_path / "no")]) == 1

    with virtual_simulator() as (cli, _, _):
        with patch("client.open_client", return_value=cli):
            assert client_mod.main(["/dev/pts/13"]) == 0

    fp = tmp_path / "sim"
    fp.write_bytes(b"")
    for side_effect in [None, KeyboardInterrupt]:
        with patch("simulator.run_simulator", side_effect=side_effect):
            assert simulator_mod.main([str(fp)]) == 0

    glow_file = tmp_path / "ok.glow"
    glow_file.write_text("leds 1;\non 0;\n", encoding="utf-8")
    assert main([str(glow_file)]) == 0 and "0ms" in capsys.readouterr().out
    assert main([str(glow_file), "--frames"]) == 0 and "F000000" in capsys.readouterr().out

    many = tmp_path / "ten.glow"
    many.write_text("leds 10;\non 0;\n", encoding="utf-8")
    assert main([str(many), "--frames"]) == 1 and "максимум 8" in capsys.readouterr().err

    with patch("main.open_client", return_value=GlowClient(FakeStream([b"OK\n"]), owns_stream=True)):
        assert main([str(glow_file), "--device", "/dev/pts/13"]) == 0

    bad_utf8 = tmp_path / "bad_utf8.glow"
    bad_utf8.write_bytes(b"\xff\xfe")
    assert main([str(bad_utf8)]) == 1
    assert main([str(tmp_path / "missing.glow")]) == 1

    bad_sem = tmp_path / "bad.glow"
    bad_sem.write_text("leds 1;\nset 5 brightness 200%;\n", encoding="utf-8")
    assert main([str(bad_sem)]) == 1

    for mod, argv, code in [("main", ["main.py", str(glow_file)], 0), ("client", ["client.py"], 1), ("simulator", ["simulator.py"], 1)]:
        with patch.object(sys, "argv", argv):
            with pytest.raises(SystemExit) as exc:
                runpy.run_module(mod, run_name="__main__")
            assert exc.value.code == code
