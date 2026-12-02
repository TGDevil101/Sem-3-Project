import test from "node:test";
import assert from "node:assert/strict";

import { PuzzleValidationError, solvePuzzle, validatePuzzle } from "../solver.js";

const PUZZLE =
  "53..7....6..195....98....6.8...6...34..8.3..17...2...6.6....28....419..5....8..79";
const SOLUTION =
  "534678912672195348198342567859761423426853791713924856961537284287419635345286179";
const UNSOLVABLE = (() => {
  const cells = [...SOLUTION];
  cells[0] = "1";
  cells[7] = ".";
  cells[18] = ".";
  return cells.join("");
})();

test("solves a valid puzzle and reports metrics", () => {
  const result = solvePuzzle(PUZZLE);

  assert.equal(result.solved, true);
  assert.equal(result.solution, SOLUTION);
  assert.equal(result.timed_out, false);
  assert.ok(result.solve_time_ms >= 0);
  assert.ok(result.backtracks >= 0);
});

test("rejects malformed and conflicting puzzles", () => {
  assert.throws(() => validatePuzzle("too short"), PuzzleValidationError);
  assert.throws(() => validatePuzzle("x" + ".".repeat(80)), PuzzleValidationError);
  assert.throws(() => validatePuzzle("11" + ".".repeat(79)), PuzzleValidationError);
});

test("reports a timeout without returning a partial solution", () => {
  const result = solvePuzzle(".".repeat(81), 0);

  assert.equal(result.solved, false);
  assert.equal(result.solution, null);
  assert.equal(result.timed_out, true);
});

test("reports a valid but unsolvable puzzle without timing out", () => {
  const result = solvePuzzle(UNSOLVABLE);

  assert.equal(result.solved, false);
  assert.equal(result.solution, null);
  assert.equal(result.timed_out, false);
});

test("rejects a negative timeout", () => {
  assert.throws(() => solvePuzzle(PUZZLE, -1), RangeError);
});
