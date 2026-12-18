from typing import List

from .model import Program, SemanticError, SemanticIssue, SetBrightness, SetColor, Statement, Target, Turn, Wait

MAX_WAIT_MS = 3_600_000
MAX_REPEAT_COUNT = 1_000_000
MAX_TOTAL_STEPS = 1_000_000


def check_semantics(
    program: Program,
    max_wait_ms: int = MAX_WAIT_MS,
    max_repeat_count: int = MAX_REPEAT_COUNT,
    max_total_steps: int = MAX_TOTAL_STEPS,
) -> None:
    issues: List[SemanticIssue] = []

    def check_target(target: Target) -> None:
        if target.is_all:
            return
        idx = target.index
        if program.led_count <= 0:
            issues.append(SemanticIssue(
                f"индекс светодиода {idx} недопустим при количестве светодиодов {program.led_count}",
                target.line, target.col,
            ))
        elif idx is None or not (0 <= idx < program.led_count):
            issues.append(SemanticIssue(
                f"индекс светодиода {idx} вне диапазона 0..{program.led_count - 1}",
                target.line, target.col,
            ))

    def check_stmts(stmts: List[Statement]) -> int:
        steps = 0
        for stmt in stmts:
            if isinstance(stmt, (SetColor, Turn)):
                check_target(stmt.target)
                steps += 1
            elif isinstance(stmt, SetBrightness):
                check_target(stmt.target)
                if not (0 <= stmt.brightness <= 100):
                    issues.append(SemanticIssue(f"яркость {stmt.brightness}% вне диапазона 0-100%", stmt.line, stmt.col))
                steps += 1
            elif isinstance(stmt, Wait):
                if stmt.duration_ms > max_wait_ms:
                    issues.append(SemanticIssue(
                        f"длительность ожидания {stmt.duration}{stmt.unit} превышает предел {max_wait_ms}ms",
                        stmt.line, stmt.col,
                    ))
                steps += 1
            else:
                if stmt.count > max_repeat_count:
                    issues.append(SemanticIssue(
                        f"число повторений {stmt.count} превышает предел {max_repeat_count}",
                        stmt.line, stmt.col,
                    ))
                steps += stmt.count * check_stmts(stmt.body)
        return steps

    if program.led_count <= 0:
        issues.append(SemanticIssue(
            f"количество светодиодов должно быть положительным (получено {program.led_count})",
            program.line, program.col,
        ))
    total_steps = check_stmts(program.statements)
    if total_steps > max_total_steps:
        issues.append(SemanticIssue(
            f"общее число шагов выполнения ({total_steps}) превышает предел {max_total_steps}",
            program.line, program.col,
        ))
    if issues:
        raise SemanticError(issues)
