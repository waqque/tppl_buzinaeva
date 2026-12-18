import argparse
import sys
from typing import Any, List, Optional

from glow_lang import (
    PROTOCOL_LED_COUNT,
    ExecutionResult,
    GlowError,
    Interpreter,
    check_semantics,
    open_device,
    parse,
    tokenize,
)


def run_source(source: str, device: Any = None) -> ExecutionResult:
    program = parse(tokenize(source))
    check_semantics(program)
    return Interpreter(device=device).run(program)


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(prog="main.py")
    parser.add_argument("file")
    parser.add_argument("-d", "--device", default=None)
    parser.add_argument("--frames", action="store_true")
    args = parser.parse_args(argv)

    try:
        with open(args.file, "r", encoding="utf-8") as f:
            source = f.read()
    except (OSError, UnicodeDecodeError) as err:
        print(f"Ошибка чтения файла '{args.file}': {err}", file=sys.stderr)
        return 1

    try:
        program = parse(tokenize(source))
        check_semantics(program)
        if args.device is not None:
            with open_device(args.device) as device:
                result = Interpreter(device=device).run(program)
        else:
            result = Interpreter().run(program)
    except GlowError as err:
        print(f"{args.file}:\n{err}", file=sys.stderr)
        return 1

    if args.frames:
        if not result.frames:
            print(
                f"Ошибка: режим --frames поддерживает максимум {PROTOCOL_LED_COUNT} светодиодов",
                file=sys.stderr,
            )
            return 1
        print("\n".join(result.frames))
    else:
        print(result.format_trace())
        print(f"Время завершения программы: {result.total_time_ms}ms")
    return 0


if __name__ == "__main__":
    sys.exit(main())
