import json
import os
import runpy
import sys
from unittest.mock import patch

import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from interpreter.errors import PascalError
from interpreter.lexer import tokenize
from main import interpret, main


def test_empty_and_semicolons():
    assert interpret("BEGIN END.") == {}
    assert interpret("BEGIN ; ; END.") == {}
    assert interpret("BEGIN BEGIN END; ; END.") == {}


def test_arithmetic_types_and_lexer():
    code = (
        "Begin\r\n"
        "\tx := 2 + 3 * (2 + 3) - 1;\r\n"
        "\tX := +3 * -2;\r\n"
        "\t_y1 := 2 / 2 - 2 + 1.5;\r\n"
        "end."
    )
    res = interpret(code)
    assert res == {"X": -6, "_y1": 0.5, "x": 16}
    assert type(res["x"]) is int
    assert type(res["X"]) is int
    assert type(res["_y1"]) is float


def test_scopes():
    code = (
        "BEGIN\n"
        "  y := 2;\n"
        "  BEGIN\n"
        "    a := 3;\n"
        "    b := 10 + a + 10 * y / 4;\n"
        "    y := y + 1\n"
        "  END;\n"
        "  x := y * 2\n"
        "END."
    )
    assert interpret(code) == {"x": 6, "y": 3}


def test_dots_and_numbers():
    tokens = tokenize(".5 5. 12.75 0")
    assert [(t.type, t.value) for t in tokens[:-1]] == [
        ("DOT", "."),
        ("NUMBER", "5"),
        ("NUMBER", "5"),
        ("DOT", "."),
        ("NUMBER", "12.75"),
        ("NUMBER", "0"),
    ]
    assert [(t.type, t.value) for t in tokenize("5.")] == [
        ("NUMBER", "5"),
        ("DOT", "."),
        ("EOF", ""),
    ]


def test_lexical_errors():
    for code, line, col in [
        ("BEGIN x : 1 END.", 1, 9),
        ("BEGIN :", 1, 7),
        ("BEGIN x := 1 @ 2 END.", 1, 14),
    ]:
        with pytest.raises(PascalError) as exc:
            tokenize(code)
        assert (exc.value.category, exc.value.line, exc.value.col) == ("lexical", line, col)


def test_syntax_errors():
    for code, line, col in [
        ("", 1, 1),
        ("BEGIN\nEND", 2, 4),
        ("BEGIN END. x", 1, 12),
        ("BEGIN\n  x := 1\n  y := 2\nEND.", 3, 3),
        ("BEGIN x := 1 BEGIN END END.", 1, 14),
        ("BEGIN x END.", 1, 9),
        ("BEGIN x := (1 + 2 END.", 1, 19),
        ("BEGIN x := END.", 1, 12),
    ]:
        with pytest.raises(PascalError) as exc:
            interpret(code)
        assert (exc.value.category, exc.value.line, exc.value.col) == ("syntax", line, col)


def test_runtime_errors():
    for code, line, col, msg in [
        ("BEGIN x := y + 1 END.", 1, 12, "undefined variable 'y'"),
        ("BEGIN x := 1 / 0 END.", 1, 14, "division by zero"),
        ("BEGIN BEGIN a := 1 END; b := a END.", 1, 30, "undefined variable 'a'"),
    ]:
        with pytest.raises(PascalError) as exc:
            interpret(code)
        assert (exc.value.category, exc.value.line, exc.value.col, exc.value.message) == (
            "runtime",
            line,
            col,
            msg,
        )


def test_cli(tmp_path, capsys):
    ok_file = tmp_path / "ok.pas"
    ok_file.write_text("BEGIN y := 2 / 2; x := 17 END.", encoding="utf-8")
    with patch.object(sys, "argv", ["main.py", str(ok_file)]):
        main()
    captured = capsys.readouterr()
    assert captured.err == ""
    assert captured.out == '{"x": 17, "y": 1.0}\n'
    assert json.loads(captured.out) == {"x": 17, "y": 1.0}

    err_file = tmp_path / "err.pas"
    err_file.write_text("BEGIN x := y END.", encoding="utf-8")
    with patch.object(sys, "argv", ["main.py", str(err_file)]):
        with pytest.raises(SystemExit) as exc:
            main()
        assert exc.value.code == 1
    assert capsys.readouterr().err == f"{err_file}:1:12: runtime: undefined variable 'y'\n"

    bad_utf8 = tmp_path / "bad.pas"
    bad_utf8.write_bytes(b"\xff\xfe")
    for argv in [["main.py"], ["main.py", "missing.pas"], ["main.py", str(bad_utf8)]]:
        with patch.object(sys, "argv", argv):
            with pytest.raises(SystemExit) as exc:
                main()
            assert exc.value.code == 1
        assert capsys.readouterr().err != ""

    main_path = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "main.py"))
    with patch.object(sys, "argv", ["main.py", str(ok_file)]):
        runpy.run_path(main_path, run_name="__main__")
    assert capsys.readouterr().out == '{"x": 17, "y": 1.0}\n'
