import sys
from typing import BinaryIO, List, Optional

FRAME_LENGTH = 49
HEX_DIGITS = set("0123456789ABCDEFabcdef")


def is_valid_frame(line: str) -> bool:
    if len(line) != FRAME_LENGTH or line[0] != "F":
        return False
    return all(ch in HEX_DIGITS for ch in line[1:])


def run_simulator(stream: BinaryIO) -> None:
    stream.write(b"READY\n")
    stream.flush()
    print("Send: READY")

    buffer = ""
    while True:
        char_bytes = stream.read(1)
        if not char_bytes:
            break

        char = char_bytes.decode("utf-8", errors="ignore")
        if char == "\r":
            continue

        if char == "\n":
            stream.write(b"OK\n" if is_valid_frame(buffer) else b"ERR\n")
            stream.flush()
            buffer = ""
        else:
            buffer += char


def main(argv: Optional[List[str]] = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if len(args) < 1:
        print("Usage: python simulator.py <port>")
        print("Example: python simulator.py /dev/pts/12")
        return 1

    port_name = args[0]
    try:
        with open(port_name, "r+b", buffering=0) as stream:
            print("=" * 50)
            print("Running")
            print(f" Connected to: {port_name}")
            print("=" * 50)
            run_simulator(stream)
    except OSError as err:
        print(f"Couldn't open {port_name}: {err}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\nStopped.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
