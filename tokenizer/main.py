import sys

KEYWORDS = {"if", "else", "while", "return", "for", "def"}
SEPARATORS = {"(", ")", "{", "}", ",", ";"}


class LexicalError(Exception):
    def __init__(self, line: int, col: int, message: str):
        self.line, self.col, self.message = line, col, message


class Token:
    def __init__(self, type_: str, value: str, line: int, col: int):
        self.type, self.value, self.line, self.col = type_, value, line, col

    def __str__(self):
        return f"({self.type}, {self.value}, {self.line}:{self.col})"

    __repr__ = __str__


def tokenize(code: str) -> list[Token]:
    tokens = []
    i, line, col, n = 0, 1, 1, len(code)

    while i < n:
        ch = code[i]

        # 1. Пропуск пробелов, табуляций и переводов строк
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

        # 2. Пропуск комментариев (# до конца строки)
        if ch == "#":
            while i < n and code[i] != "\n":
                i += 1
            continue

        start_line, start_col = line, col

        # 3. Идентификаторы и ключевые слова
        if ch.isalpha() or ch == "_":
            start = i
            while i < n and (code[i].isalnum() or code[i] == "_"):
                i += 1
                col += 1
            val = code[start:i]
            t_type = "KEYWORD" if val in KEYWORDS else "IDENT"
            tokens.append(Token(t_type, val, start_line, start_col))
            continue

        # 4. Числа: целые (INT) и вещественные (FLOAT)
        if ch.isdigit():
            start = i
            while i < n and code[i].isdigit():
                i += 1
                col += 1
            t_type = "INT"
            if i + 1 < n and code[i] == "." and code[i + 1].isdigit():
                t_type = "FLOAT"
                i += 1
                col += 1
                while i < n and code[i].isdigit():
                    i += 1
                    col += 1
            tokens.append(Token(t_type, code[start:i], start_line, start_col))
            continue

        # 5. Строковые литералы ("...")
        if ch == '"':
            start = i
            i += 1
            col += 1
            while i < n and code[i] != '"':
                if code[i] == "\n":
                    raise LexicalError(start_line, start_col, "unclosed string literal")
                step = 2 if code[i] == "\\" and i + 1 < n else 1
                i += step
                col += step
            if i >= n:
                raise LexicalError(start_line, start_col, "unclosed string literal")
            i += 1
            col += 1
            tokens.append(Token("STRING", code[start:i], start_line, start_col))
            continue

        # 6. Операторы (сначала двухсимвольные, потом односимвольные)
        if code[i:i + 2] in {"==", "<=", ">="}:
            tokens.append(Token("OP", code[i:i + 2], start_line, start_col))
            i += 2
            col += 2
            continue
        if ch in "+-*/=<>":
            tokens.append(Token("OP", ch, start_line, start_col))
            i += 1
            col += 1
            continue

        # 7. Разделители
        if ch in SEPARATORS:
            tokens.append(Token("SEP", ch, start_line, start_col))
            i += 1
            col += 1
            continue

        # 8. Неизвестный символ -> ошибка
        raise LexicalError(start_line, start_col, f"unexpected character '{ch}'")

    return tokens


def main():
    if len(sys.argv) < 2:
        print("Использование: python main.py <путь_к_файлу>")
        sys.exit(1)

    filename = sys.argv[1]
    try:
        with open(filename, "r", encoding="utf-8") as f:
            code = f.read()
    except Exception as e:
        print(f"Ошибка чтения файла: {e}")
        sys.exit(1)

    try:
        for token in tokenize(code):
            print(token)
    except LexicalError as err:
        print(f"{filename}:{err.line}:{err.col}: lexical: {err.message}")
        sys.exit(1)


if __name__ == "__main__":
    main()
