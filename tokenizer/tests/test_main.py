import sys
import os
import pytest
import runpy
from unittest.mock import patch
from main import Token, LexicalError, tokenize, main


def test_token_str_and_repr():
    t = Token("IDENT", "x", 1, 1)
    assert str(t) == "(IDENT, x, 1:1)"
    assert repr(t) == "(IDENT, x, 1:1)"


def test_example_from_task():
    code = "x = y * 2 + z * 3"
    tokens = tokenize(code)
    expected = [
        "(IDENT, x, 1:1)",
        "(OP, =, 1:3)",
        "(IDENT, y, 1:5)",
        "(OP, *, 1:7)",
        "(INT, 2, 1:9)",
        "(OP, +, 1:11)",
        "(IDENT, z, 1:13)",
        "(OP, *, 1:15)",
        "(INT, 3, 1:17)",
    ]
    assert [str(t) for t in tokens] == expected


def test_keywords():
    code = "if else while return for def"
    tokens = tokenize(code)
    assert [t.type for t in tokens] == ["KEYWORD"] * 6
    assert [t.value for t in tokens] == ["if", "else", "while", "return", "for", "def"]


def test_identifiers():
    code = "x _my_var count123 CamelCase"
    tokens = tokenize(code)
    assert [t.type for t in tokens] == ["IDENT"] * 4
    assert [t.value for t in tokens] == ["x", "_my_var", "count123", "CamelCase"]


def test_numbers():
    code = "0 42 3.14 0.05 100"
    tokens = tokenize(code)
    expected = [
        ("INT", "0"),
        ("INT", "42"),
        ("FLOAT", "3.14"),
        ("FLOAT", "0.05"),
        ("INT", "100"),
    ]
    assert [(t.type, t.value) for t in tokens] == expected


def test_strings():
    code = '"hello" "" "quote \\" inside"'
    tokens = tokenize(code)
    assert [t.type for t in tokens] == ["STRING"] * 3
    assert [t.value for t in tokens] == ['"hello"', '""', '"quote \\" inside"']


def test_operators():
    code = "+ - * / = < > == <= >="
    tokens = tokenize(code)
    assert [t.type for t in tokens] == ["OP"] * 10
    assert [t.value for t in tokens] == ["+", "-", "*", "/", "=", "<", ">", "==", "<=", ">="]


def test_separators():
    code = "( ) { } , ;"
    tokens = tokenize(code)
    assert [t.type for t in tokens] == ["SEP"] * 6
    assert [t.value for t in tokens] == ["(", ")", "{", "}", ",", ";"]


def test_comments_and_whitespace():
    code = """# первая строка
x = 10 # комментарий
\t y = 20 # конец"""
    tokens = tokenize(code)
    assert [(t.value, t.line, t.col) for t in tokens] == [
        ("x", 2, 1),
        ("=", 2, 3),
        ("10", 2, 5),
        ("y", 3, 3),
        ("=", 3, 5),
        ("20", 3, 7),
    ]




def test_unexpected_char():
    with pytest.raises(LexicalError) as exc_info:
        tokenize("a @ b")
    err = exc_info.value
    assert err.line == 1
    assert err.col == 3
    assert err.message == "unexpected character '@'"


def test_unclosed_string_eof():
    with pytest.raises(LexicalError) as exc_info:
        tokenize('"незакрытая строка')
    assert exc_info.value.message == "unclosed string literal"


def test_unclosed_string_newline():
    with pytest.raises(LexicalError) as exc_info:
        tokenize('"строка\nна две строки"')
    assert exc_info.value.message == "unclosed string literal"


def test_main_success(tmp_path, capsys):
    f = tmp_path / "code.txt"
    f.write_text("return 42;", encoding="utf-8")

    with patch.object(sys, "argv", ["main.py", str(f)]):
        main()

    out = capsys.readouterr().out
    assert "(KEYWORD, return, 1:1)\n(INT, 42, 1:8)\n(SEP, ;, 1:10)\n" == out


def test_main_error_lexical(tmp_path, capsys):
    f = tmp_path / "input.txt"
    f.write_text("a @ b", encoding="utf-8")

    with patch.object(sys, "argv", ["main.py", str(f)]):
        with pytest.raises(SystemExit) as exc:
            main()
        assert exc.value.code == 1

    out = capsys.readouterr().out
    assert f"{f}:1:3: lexical: unexpected character '@'\n" == out


def test_main_no_args(capsys):
    with patch.object(sys, "argv", ["main.py"]):
        with pytest.raises(SystemExit) as exc:
            main()
        assert exc.value.code == 1
    assert "Использование:" in capsys.readouterr().out


def test_main_file_read_error(capsys):
    with patch.object(sys, "argv", ["main.py", "not_exists.txt"]):
        with pytest.raises(SystemExit) as exc:
            main()
        assert exc.value.code == 1
    assert "Ошибка чтения файла:" in capsys.readouterr().out


def test_run_as_main_module(tmp_path, capsys):
    f = tmp_path / "test.txt"
    f.write_text("x = 1", encoding="utf-8")
    main_path = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "main.py"))

    with patch.object(sys, "argv", ["main.py", str(f)]):
        runpy.run_path(main_path, run_name="__main__")

    assert "(IDENT, x, 1:1)" in capsys.readouterr().out
