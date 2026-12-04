import json
import sys

from interpreter.errors import PascalError
from interpreter.interpreter import Interpreter
from interpreter.lexer import tokenize
from interpreter.parser import Parser


def interpret(code):
    tokens = tokenize(code)
    tree = Parser(tokens).parse_program()
    return Interpreter().eval_block(tree)


def main():
    if len(sys.argv) != 2:
        print("Usage: python main.py <path/to/program.pas>", file=sys.stderr)
        sys.exit(1)

    filename = sys.argv[1]
    try:
        with open(filename, "r", encoding="utf-8") as f:
            code = f.read()
    except (OSError, UnicodeDecodeError) as err:
        print(f"Error reading file '{filename}': {err}", file=sys.stderr)
        sys.exit(1)

    try:
        result = interpret(code)
    except PascalError as err:
        print(
            f"{filename}:{err.line}:{err.col}: {err.category}: {err.message}",
            file=sys.stderr,
        )
        sys.exit(1)

    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
