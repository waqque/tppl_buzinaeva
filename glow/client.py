import sys
from typing import BinaryIO, List, Optional

from glow_lang import DeviceError


class GlowClient:
    def __init__(self, stream: BinaryIO, owns_stream: bool = False) -> None:
        self._stream = stream
        self._owns_stream = owns_stream

    def read_line(self) -> str:
        try:
            raw = self._stream.readline()
        except OSError as err:
            raise DeviceError(f"ошибка чтения ответа устройства: {err}") from err
        return raw.decode("utf-8", errors="replace").strip()

    def send_raw_frame(self, frame: str) -> str:
        payload = (frame + "\n").encode("ascii")
        try:
            self._stream.write(payload)
            self._stream.flush()
        except OSError as err:
            raise DeviceError(f"ошибка отправки кадра на устройство: {err}") from err
        response = self.read_line()
        while response == "READY":
            response = self.read_line()
        return response

    def send_frame(self, frame: str) -> None:
        response = self.send_raw_frame(frame)
        if response == "OK":
            return
        if response == "ERR":
            raise DeviceError(f"устройство отклонило кадр '{frame}': ERR")
        raise DeviceError(f"неожиданный ответ устройства: '{response}'")

    def close(self) -> None:
        if self._owns_stream:
            self._stream.close()

    def __enter__(self) -> "GlowClient":
        return self

    def __exit__(self, exc_type: Optional[type], exc: Optional[BaseException], tb: object) -> None:
        self.close()


def open_client(port: str) -> GlowClient:
    try:
        stream = open(port, "r+b", buffering=0)
    except OSError as err:
        raise DeviceError(f"не удалось открыть устройство '{port}': {err}") from err
    return GlowClient(stream=stream, owns_stream=True)


def run_demo_frames(client: GlowClient) -> List[str]:
    frames = [
        "F" + "FF0000" * 8,
        "X" + "FF0000" * 8,
        "F" + "FF0000" * 7,
        "F" + "ZZ0000" + "FF0000" * 7,
        "F" + "FF0000" * 9,
    ]
    responses: List[str] = []
    for frame in frames:
        print(f"Send: {frame}")
        response = client.send_raw_frame(frame)
        print(f"Response : {response}\n")
        responses.append(response)
    return responses


def main(argv: Optional[List[str]] = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if len(args) < 1:
        print("Usage: python client.py <port>")
        print("Example: python client.py /dev/pts/13")
        return 1

    port_name = args[0]
    try:
        print(f"Open {port_name}...")
        with open_client(port_name) as client:
            run_demo_frames(client)
    except DeviceError as err:
        print(f"Connection error: {err}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
