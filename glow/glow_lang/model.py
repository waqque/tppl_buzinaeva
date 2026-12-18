from dataclasses import dataclass
from typing import List, Optional, Union


class GlowError(Exception):
    pass


class PositionedError(GlowError):
    kind = "ошибка"

    def __init__(self, message: str, line: int, col: int) -> None:
        self.message = message
        self.line = line
        self.col = col
        super().__init__(f"Строка {line}, столбец {col}: {self.kind}: {message}")


class LexerError(PositionedError):
    kind = "лексическая ошибка"


class ParserError(PositionedError):
    kind = "синтаксическая ошибка"


@dataclass(frozen=True)
class SemanticIssue:
    message: str
    line: int
    col: int

    def format(self) -> str:
        return f"Строка {self.line}: {self.message}"


class SemanticError(GlowError):
    def __init__(self, issues: List[SemanticIssue]) -> None:
        self.issues = issues
        super().__init__("\n".join(i.format() for i in issues))


class DeviceError(GlowError):
    pass


@dataclass(frozen=True)
class Target:
    is_all: bool
    index: Optional[int]
    line: int
    col: int


@dataclass(frozen=True)
class SetColor:
    target: Target
    color: str
    line: int
    col: int


@dataclass(frozen=True)
class SetBrightness:
    target: Target
    brightness: int
    line: int
    col: int


@dataclass(frozen=True)
class Turn:
    target: Target
    is_on: bool
    line: int
    col: int


@dataclass(frozen=True)
class Wait:
    duration: int
    unit: str
    line: int
    col: int

    @property
    def duration_ms(self) -> int:
        return self.duration * 1000 if self.unit == "s" else self.duration


@dataclass(frozen=True)
class Repeat:
    count: int
    body: List["Statement"]
    line: int
    col: int


Statement = Union[SetColor, SetBrightness, Turn, Wait, Repeat]


@dataclass(frozen=True)
class Program:
    led_count: int
    statements: List[Statement]
    line: int
    col: int
