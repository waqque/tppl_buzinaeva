from dataclasses import dataclass, replace
import time
from typing import Any, Callable, List, Optional, Sequence, Tuple

from .model import DeviceError, Program, SetBrightness, SetColor, Statement, Target, Turn, Wait

PROTOCOL_LED_COUNT = 8


def effective_channel(component: int, brightness: int) -> int:
    return (component * brightness + 99) // 100


@dataclass(frozen=True)
class LedState:
    is_on: bool = False
    r: int = 0
    g: int = 0
    b: int = 0
    brightness: int = 100

    @property
    def color_hex(self) -> str:
        return f"#{self.r:02X}{self.g:02X}{self.b:02X}"

    def effective_hex(self) -> str:
        if not self.is_on:
            return "000000"
        return (
            f"{effective_channel(self.r, self.brightness):02X}"
            f"{effective_channel(self.g, self.brightness):02X}"
            f"{effective_channel(self.b, self.brightness):02X}"
        )

    def format_for_trace(self, index: int) -> str:
        return f"LED {index} {'on' if self.is_on else 'off'}, color {self.color_hex}, brightness {self.brightness}%"


def build_frame(leds: Sequence[LedState], protocol_led_count: int = PROTOCOL_LED_COUNT) -> str:
    if len(leds) > protocol_led_count:
        raise DeviceError(f"протокол устройства поддерживает максимум {protocol_led_count} светодиодов (получено {len(leds)})")
    return "F" + "".join(led.effective_hex() for led in leds) + "000000" * (protocol_led_count - len(leds))


@dataclass(frozen=True)
class TraceEntry:
    time_ms: int
    leds: Tuple[LedState, ...]

    def format(self) -> str:
        return f"{self.time_ms}ms: " + "; ".join(led.format_for_trace(i) for i, led in enumerate(self.leds))


@dataclass(frozen=True)
class ExecutionResult:
    trace: List[TraceEntry]
    frames: List[str]
    total_time_ms: int
    final_leds: Tuple[LedState, ...]

    def format_trace(self) -> str:
        return "\n".join(entry.format() for entry in self.trace)


class Interpreter:
    def __init__(self, device: Any = None, sleep_fn: Callable[[float], None] = time.sleep) -> None:
        self.device = device
        self.sleep_fn = sleep_fn
        self._leds: List[LedState] = []
        self._time_ms = 0
        self._trace: List[TraceEntry] = []
        self._frames: List[str] = []
        self._last_sent: Optional[str] = None

    def run(self, program: Program) -> ExecutionResult:
        if self.device is not None and program.led_count > PROTOCOL_LED_COUNT:
            raise DeviceError(f"протокол устройства поддерживает максимум {PROTOCOL_LED_COUNT} светодиодов (получено {program.led_count})")
        self._leds = [LedState() for _ in range(program.led_count)]
        self._time_ms = 0
        self._trace = []
        self._frames = []
        self._last_sent = None
        self._record()
        self._exec(program.statements)
        return ExecutionResult(list(self._trace), list(self._frames), self._time_ms, tuple(self._leds))

    def _record(self) -> None:
        snap = tuple(self._leds)
        self._trace.append(TraceEntry(self._time_ms, snap))
        if len(self._leds) <= PROTOCOL_LED_COUNT:
            frame = build_frame(snap)
            self._frames.append(frame)
            if self.device is not None and frame != self._last_sent:
                try:
                    self.device.send_frame(frame)
                except DeviceError as err:
                    raise DeviceError(f"{self._time_ms}ms: {err}") from err
                self._last_sent = frame

    def _indices(self, target: Target) -> Sequence[int]:
        if target.is_all:
            return range(len(self._leds))
        assert target.index is not None
        return (target.index,)

    def _exec(self, statements: List[Statement]) -> None:
        for stmt in statements:
            if isinstance(stmt, SetColor):
                raw = stmt.color[1:]
                r, g, b = int(raw[0:2], 16), int(raw[2:4], 16), int(raw[4:6], 16)
                for i in self._indices(stmt.target):
                    self._leds[i] = replace(self._leds[i], r=r, g=g, b=b)
                self._record()
            elif isinstance(stmt, SetBrightness):
                for i in self._indices(stmt.target):
                    self._leds[i] = replace(self._leds[i], brightness=stmt.brightness)
                self._record()
            elif isinstance(stmt, Turn):
                for i in self._indices(stmt.target):
                    self._leds[i] = replace(self._leds[i], is_on=stmt.is_on)
                self._record()
            elif isinstance(stmt, Wait):
                ms = stmt.duration_ms
                self._time_ms += ms
                if self.device is not None and ms > 0:
                    self.sleep_fn(ms / 1000.0)
            else:
                for _ in range(stmt.count):
                    self._exec(stmt.body)
