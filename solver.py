"""A small, explainable backtracking Sudoku solver."""

from dataclasses import dataclass
import time


@dataclass(frozen=True)
class SolveResult:
    solved: bool
    solution: str | None
    solve_time_ms: int
    backtracks: int
    timed_out: bool


class PuzzleValidationError(ValueError):
    """Raised when a puzzle is malformed or has conflicting givens."""


class _SolveTimeout(Exception):
    """Internal signal used to stop a search at its deadline."""


def validate_puzzle(puzzle: str) -> None:
    """Check the 81 cells and reject duplicate givens in any Sudoku unit."""
    if not isinstance(puzzle, str) or len(puzzle) != 81:
        raise PuzzleValidationError("Enter exactly 81 cells.")

    if any(cell not in "123456789." for cell in puzzle):
        raise PuzzleValidationError("Use digits 1–9 and periods for empty cells.")

    rows = [set() for _ in range(9)]
    columns = [set() for _ in range(9)]
    boxes = [set() for _ in range(9)]

    for index, cell in enumerate(puzzle):
        if cell == ".":
            continue

        row, column = divmod(index, 9)
        box = (row // 3) * 3 + column // 3
        if cell in rows[row] or cell in columns[column] or cell in boxes[box]:
            raise PuzzleValidationError("The puzzle has conflicting given numbers.")

        rows[row].add(cell)
        columns[column].add(cell)
        boxes[box].add(cell)


def solve_puzzle(puzzle: str, timeout_seconds: float = 5.0) -> SolveResult:
    """Solve a valid puzzle and report elapsed milliseconds and failed guesses."""
    validate_puzzle(puzzle)
    if timeout_seconds < 0:
        raise ValueError("timeout_seconds cannot be negative.")

    board = list(puzzle)
    rows = [set() for _ in range(9)]
    columns = [set() for _ in range(9)]
    boxes = [set() for _ in range(9)]

    for index, cell in enumerate(board):
        if cell != ".":
            row, column = divmod(index, 9)
            box = (row // 3) * 3 + column // 3
            rows[row].add(cell)
            columns[column].add(cell)
            boxes[box].add(cell)

    started_at = time.monotonic()
    deadline = started_at + timeout_seconds
    backtracks = 0

    def search() -> bool:
        nonlocal backtracks

        if time.monotonic() >= deadline:
            raise _SolveTimeout

        try:
            index = board.index(".")
        except ValueError:
            return True

        row, column = divmod(index, 9)
        box = (row // 3) * 3 + column // 3

        for digit in "123456789":
            if digit in rows[row] or digit in columns[column] or digit in boxes[box]:
                continue

            board[index] = digit
            rows[row].add(digit)
            columns[column].add(digit)
            boxes[box].add(digit)

            if search():
                return True

            board[index] = "."
            rows[row].remove(digit)
            columns[column].remove(digit)
            boxes[box].remove(digit)
            backtracks += 1

        return False

    timed_out = False
    solved = False
    try:
        solved = search()
    except _SolveTimeout:
        timed_out = True

    elapsed_ms = round((time.monotonic() - started_at) * 1000)
    solution = "".join(board) if solved else None
    return SolveResult(
        solved=solved,
        solution=solution,
        solve_time_ms=elapsed_ms,
        backtracks=backtracks,
        timed_out=timed_out,
    )
