from typing import List

from .lexer import Token
from .model import ParserError, Program, Repeat, SetBrightness, SetColor, Statement, Target, Turn, Wait


class Parser:
    def __init__(self, tokens: List[Token]) -> None:
        self.tokens = tokens
        self.pos = 0

    def _cur(self) -> Token:
        return self.tokens[self.pos]

    def _adv(self) -> Token:
        tok = self.tokens[self.pos]
        self.pos += 1
        return tok

    @staticmethod
    def _found(tok: Token) -> str:
        return "конец файла" if tok.type == "EOF" else f"'{tok.value}'"

    def _expect(self, tok_type: str, desc: str) -> Token:
        tok = self._cur()
        if tok.type != tok_type:
            raise ParserError(f"ожидалось {desc}, получено {self._found(tok)}", tok.line, tok.col)
        return self._adv()

    def parse_program(self) -> Program:
        leds = self._expect("LEDS", "объявление 'leds' в начале программы")
        count = int(self._expect("INTEGER", "количество светодиодов (целое число)").value)
        self._expect("SEMICOLON", "';'")
        stmts: List[Statement] = []
        while self._cur().type != "EOF":
            stmts.append(self._parse_statement())
        return Program(count, stmts, leds.line, leds.col)

    def _parse_statement(self) -> Statement:
        tok = self._cur()
        if tok.type == "SET":
            return self._parse_set()
        if tok.type in ("ON", "OFF"):
            self._adv()
            target = self._parse_target()
            self._expect("SEMICOLON", "';'")
            return Turn(target, tok.type == "ON", tok.line, tok.col)
        if tok.type == "WAIT":
            return self._parse_wait()
        if tok.type == "REPEAT":
            return self._parse_repeat()
        raise ParserError(f"неожиданный токен '{tok.value}' в начале команды", tok.line, tok.col)

    def _parse_target(self) -> Target:
        tok = self._cur()
        if tok.type == "ALL":
            self._adv()
            return Target(True, None, tok.line, tok.col)
        if tok.type == "INTEGER":
            self._adv()
            return Target(False, int(tok.value), tok.line, tok.col)
        raise ParserError(f"ожидался индекс светодиода или 'all', получено {self._found(tok)}", tok.line, tok.col)

    def _parse_set(self) -> Statement:
        set_tok = self._expect("SET", "'set'")
        target = self._parse_target()
        prop = self._cur()
        if prop.type == "COLOR":
            self._adv()
            color = self._expect("COLOR_LITERAL", "цветовой литерал #RRGGBB").value
            self._expect("SEMICOLON", "';'")
            return SetColor(target, color, set_tok.line, set_tok.col)
        if prop.type == "BRIGHTNESS":
            self._adv()
            val = int(self._expect("INTEGER", "значение яркости (целое число)").value)
            self._expect("PERCENT", "'%'")
            self._expect("SEMICOLON", "';'")
            return SetBrightness(target, val, set_tok.line, set_tok.col)
        raise ParserError(f"ожидалось 'color' или 'brightness', получено {self._found(prop)}", prop.line, prop.col)

    def _parse_wait(self) -> Wait:
        wait_tok = self._expect("WAIT", "'wait'")
        dur = int(self._expect("INTEGER", "длительность ожидания (целое число)").value)
        unit = self._cur()
        if unit.type not in ("MS", "S"):
            raise ParserError(f"ожидалась единица времени 'ms' или 's', получено {self._found(unit)}", unit.line, unit.col)
        self._adv()
        self._expect("SEMICOLON", "';'")
        return Wait(dur, unit.value, wait_tok.line, wait_tok.col)

    def _parse_repeat(self) -> Repeat:
        rep = self._expect("REPEAT", "'repeat'")
        count = int(self._expect("INTEGER", "количество повторений (целое число)").value)
        lbrace = self._expect("LBRACE", "'{'")
        body: List[Statement] = []
        while self._cur().type != "RBRACE":
            if self._cur().type == "EOF":
                raise ParserError("незакрытый блок 'repeat' (ожидалась '}')", lbrace.line, lbrace.col)
            body.append(self._parse_statement())
        self._expect("RBRACE", "'}'")
        return Repeat(count, body, rep.line, rep.col)


def parse(tokens: List[Token]) -> Program:
    return Parser(tokens).parse_program()
