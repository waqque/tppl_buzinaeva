import select
import time
from typing import Any, BinaryIO, Optional

from .model import DeviceError

try:
    import termios as _termios, tty as _tty
except ImportError:
    _termios = None
    _tty = None


def configure_serial(stream: BinaryIO, termios_mod: Any = _termios, tty_mod: Any = _tty) -> None:
    if termios_mod is None or not hasattr(stream, "fileno"):
        return
    try:
        fd = stream.fileno()
        if tty_mod is not None:
            tty_mod.setraw(fd)
        attrs = termios_mod.tcgetattr(fd)
        attrs[2] &= ~(termios_mod.CSIZE | termios_mod.PARENB | termios_mod.CSTOPB)
        attrs[2] |= termios_mod.CS8 | termios_mod.CREAD | termios_mod.CLOCAL
        attrs[4] = termios_mod.B115200
        attrs[5] = termios_mod.B115200
        attrs[6][termios_mod.VMIN] = 1
        attrs[6][termios_mod.VTIME] = 0
        termios_mod.tcsetattr(fd, termios_mod.TCSANOW, attrs)
    except (OSError, termios_mod.error):
        return


class GlowDevice:
    def __init__(
        self,
        stream: BinaryIO,
        owns_stream: bool = False,
        timeout: Optional[float] = None,
        select_fn: Any = select.select,
    ) -> None:
        self._stream = stream
        self._owns_stream = owns_stream
        self._timeout = timeout
        self._select = select_fn

    def _wait_readable(self, timeout: float) -> bool:
        if not hasattr(self._stream, "fileno"):
            return True
        ready, _, _ = self._select([self._stream.fileno()], [], [], timeout)
        return bool(ready)

    def read_line(self, timeout: Optional[float] = None) -> str:
        eff_timeout = self._timeout if timeout is None else timeout
        if eff_timeout is not None and not self._wait_readable(eff_timeout):
            raise DeviceError("таймаут ожидания ответа устройства")
        try:
            raw = self._stream.readline()
        except OSError as err:
            raise DeviceError(f"ошибка чтения ответа устройства: {err}") from err
        return raw.decode("utf-8", errors="replace").strip()

    def wait_ready(self, timeout: float = 1.5) -> None:
        deadline = time.monotonic() + timeout
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0 or not self._wait_readable(remaining):
                return
            line = self.read_line(timeout=0.0)
            if line == "READY" or not line:
                return

    def send_frame(self, frame: str) -> None:
        payload = (frame + "\n").encode("ascii")
        try:
            self._stream.write(payload)
            self._stream.flush()
        except OSError as err:
            raise DeviceError(f"ошибка отправки кадра на устройство: {err}") from err
        response = self.read_line()
        while response == "READY":
            response = self.read_line()
        if response == "OK":
            return
        if response == "ERR":
            raise DeviceError(f"устройство отклонило кадр '{frame}': ERR")
        raise DeviceError(f"неожиданный ответ устройства: '{response}'")

    def close(self) -> None:
        if self._owns_stream:
            self._stream.close()

    def __enter__(self) -> "GlowDevice":
        return self

    def __exit__(self, exc_type: Optional[type], exc: Optional[BaseException], tb: object) -> None:
        self.close()


def open_device(port: str, ready_timeout: float = 1.5, read_timeout: float = 1.0) -> GlowDevice:
    try:
        stream = open(port, "r+b", buffering=0)
    except OSError as err:
        raise DeviceError(f"не удалось открыть устройство '{port}': {err}") from err
    configure_serial(stream)
    device = GlowDevice(
        stream=stream,
        owns_stream=True,
        timeout=read_timeout if _termios is not None else None,
    )
    if _termios is not None and ready_timeout > 0:
        device.wait_ready(ready_timeout)
    return device
