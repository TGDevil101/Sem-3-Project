import { performance } from "node:perf_hooks";

export class PuzzleValidationError extends Error {}

export function validatePuzzle(puzzle) {
  if (typeof puzzle !== "string" || puzzle.length !== 81) {
    throw new PuzzleValidationError("Enter exactly 81 cells.");
  }
  if (!/^[1-9.]{81}$/.test(puzzle)) {
    throw new PuzzleValidationError("Use digits 1–9 and periods for empty cells.");
  }

  const rows = Array.from({ length: 9 }, () => new Set());
  const columns = Array.from({ length: 9 }, () => new Set());
  const boxes = Array.from({ length: 9 }, () => new Set());

  for (let index = 0; index < puzzle.length; index += 1) {
    const digit = puzzle[index];
    if (digit === ".") continue;

    const row = Math.floor(index / 9);
    const column = index % 9;
    const box = Math.floor(row / 3) * 3 + Math.floor(column / 3);
    if (rows[row].has(digit) || columns[column].has(digit) || boxes[box].has(digit)) {
      throw new PuzzleValidationError("The puzzle has conflicting given numbers.");
    }

    rows[row].add(digit);
    columns[column].add(digit);
    boxes[box].add(digit);
  }
}

export function solvePuzzle(puzzle, timeoutSeconds = 5) {
  validatePuzzle(puzzle);
  if (!Number.isFinite(timeoutSeconds) || timeoutSeconds < 0) {
    throw new RangeError("timeoutSeconds must be a non-negative number.");
  }

  const board = [...puzzle];
  const rows = Array.from({ length: 9 }, () => new Set());
  const columns = Array.from({ length: 9 }, () => new Set());
  const boxes = Array.from({ length: 9 }, () => new Set());

  for (let index = 0; index < board.length; index += 1) {
    const digit = board[index];
    if (digit === ".") continue;

    const row = Math.floor(index / 9);
    const column = index % 9;
    const box = Math.floor(row / 3) * 3 + Math.floor(column / 3);
    rows[row].add(digit);
    columns[column].add(digit);
    boxes[box].add(digit);
  }

  const startedAt = performance.now();
  const deadline = startedAt + timeoutSeconds * 1000;
  let backtracks = 0;

  function search() {
    if (performance.now() >= deadline) return "timeout";

    const index = board.indexOf(".");
    if (index === -1) return "solved";

    const row = Math.floor(index / 9);
    const column = index % 9;
    const box = Math.floor(row / 3) * 3 + Math.floor(column / 3);

    for (const digit of "123456789") {
      if (rows[row].has(digit) || columns[column].has(digit) || boxes[box].has(digit)) {
        continue;
      }

      board[index] = digit;
      rows[row].add(digit);
      columns[column].add(digit);
      boxes[box].add(digit);

      const result = search();
      if (result === "solved") return result;

      board[index] = ".";
      rows[row].delete(digit);
      columns[column].delete(digit);
      boxes[box].delete(digit);
      if (result === "timeout") return result;
      backtracks += 1;
    }

    return "unsolved";
  }

  const outcome = search();
  const elapsedMs = Math.round(performance.now() - startedAt);
  const solved = outcome === "solved";
  return {
    solved,
    solution: solved ? board.join("") : null,
    solve_time_ms: elapsedMs,
    backtracks,
    timed_out: outcome === "timeout",
  };
}
