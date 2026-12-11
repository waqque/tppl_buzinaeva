from dataclasses import dataclass

from .errors import PascalError


SINGLE_TOKENS = {
    "+": "OPERATOR",
    "-": "OPERATOR",
    "*": "OPERATOR",
    "/": "OPERATOR",
    ";": "SEMI",
    "(": "LPAREN",
    ")": "RPAREN",
    ".": "DOT",
}


@dataclass
class Token:
    type: str
    value: str
    line: int
    col: int


def is_ascii_letter(ch: str) -> bool:
    return ("a" <= ch <= "z") or ("A" <= ch <= "Z")


def is_ascii_digit(ch: str) -> bool:
    return "0" <= ch <= "9"


def tokenize(code: str) -> list[Token]:
    tokens: list[Token] = []
    i = 0
    line = 1
    col = 1
    n = len(code)

    while i < n:
        ch = code[i]

        if ch in " \t":
            i += 1
            col += 1
            continue
        if ch == "\n":
            i += 1
            line += 1
            col = 1
            continue
        if ch == "\r":
            i += 1
            continue

        start_line, start_col = line, col

        if is_ascii_letter(ch) or ch == "_":
            start = i
            while i < n and (
                is_ascii_letter(code[i]) or is_ascii_digit(code[i]) or code[i] == "_"
            ):
                i += 1
                col += 1
            val = code[start:i]
            upper = val.upper()
            if upper in ("BEGIN", "END", "PRINT"):
                tokens.append(Token(upper, val, start_line, start_col))
            elif upper in ("DIV", "MOD"):
                tokens.append(Token("OPERATOR", upper, start_line, start_col))
            else:
                tokens.append(Token("ID", val, start_line, start_col))
            continue

        if is_ascii_digit(ch):
            start = i
            while i < n and is_ascii_digit(code[i]):
                i += 1
                col += 1
            if i + 1 < n and code[i] == "." and is_ascii_digit(code[i + 1]):
                i += 1
                col += 1
                while i < n and is_ascii_digit(code[i]):
                    i += 1
                    col += 1
            tokens.append(Token("NUMBER", code[start:i], start_line, start_col))
            continue

        if ch == ":":
            if i + 1 < n and code[i + 1] == "=":
                tokens.append(Token("ASSIGN", ":=", start_line, start_col))
                i += 2
                col += 2
                continue
            raise PascalError("lexical", start_line, start_col, "unexpected character ':'")

        if ch in SINGLE_TOKENS:
            tokens.append(Token(SINGLE_TOKENS[ch], ch, start_line, start_col))
            i += 1
            col += 1
            continue

        raise PascalError("lexical", start_line, start_col, f"unexpected character '{ch}'")

    tokens.append(Token("EOF", "", line, col))
    return tokens
