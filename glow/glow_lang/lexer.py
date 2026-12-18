from dataclasses import dataclass
from typing import List

from .model import LexerError

KEYWORDS = {"leds", "set", "color", "brightness", "all", "on", "off", "wait", "ms", "s", "repeat"}
SINGLE = {";": "SEMICOLON", "%": "PERCENT", "{": "LBRACE", "}": "RBRACE"}
ASCII_DIGITS = set("0123456789")
ASCII_IDENT_START = set("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ_")
ASCII_IDENT_CHAR = ASCII_IDENT_START | ASCII_DIGITS
HEX_DIGITS = set("0123456789ABCDEFabcdef")


@dataclass(frozen=True)
class Token:
    type: str
    value: str
    line: int
    col: int


class Lexer:
    def __init__(self, source: str) -> None:
        self.source = source
        self.length = len(source)
        self.pos = 0
        self.line = 1
        self.col = 1

    def _peek(self, offset: int = 0) -> str:
        idx = self.pos + offset
        return self.source[idx] if idx < self.length else ""

    def _advance(self) -> str:
        ch = self.source[self.pos]
        self.pos += 1
        if ch == "\n":
            self.line += 1
            self.col = 1
        else:
            self.col += 1
        return ch

    def _skip(self) -> None:
        while self.pos < self.length:
            ch = self._peek()
            if ch in " \t\r\n":
                self._advance()
            elif ch == "/" and self._peek(1) == "/":
                while self.pos < self.length and self._peek() != "\n":
                    self._advance()
            else:
                break

    def _read_while(self, allowed: set) -> str:
        start = self.pos
        while self.pos < self.length and self._peek() in allowed:
            self._advance()
        return self.source[start : self.pos]

    def tokenize(self) -> List[Token]:
        tokens: List[Token] = []
        while True:
            self._skip()
            line, col = self.line, self.col
            if self.pos >= self.length:
                tokens.append(Token("EOF", "", line, col))
                return tokens

            ch = self._peek()
            if ch in SINGLE:
                tokens.append(Token(SINGLE[ch], self._advance(), line, col))
            elif ch in ASCII_DIGITS:
                tokens.append(Token("INTEGER", self._read_while(ASCII_DIGITS), line, col))
            elif ch == "#":
                self._advance()
                hex_part = self._read_while(ASCII_IDENT_CHAR)
                if len(hex_part) != 6 or any(c not in HEX_DIGITS for c in hex_part):
                    raise LexerError(f"некорректный цветовой литерал '#{hex_part}' (ожидается #RRGGBB)", line, col)
                tokens.append(Token("COLOR_LITERAL", "#" + hex_part.upper(), line, col))
            elif ch in ASCII_IDENT_START:
                word = self._read_while(ASCII_IDENT_CHAR)
                if word not in KEYWORDS:
                    raise LexerError(f"неизвестное ключевое слово '{word}'", line, col)
                tokens.append(Token(word.upper(), word, line, col))
            else:
                raise LexerError(f"недопустимый символ '{ch}'", line, col)


def tokenize(source: str) -> List[Token]:
    return Lexer(source).tokenize()
