import { solvePuzzle } from "../solver.js";

let input = "";
for await (const chunk of process.stdin) {
  input += chunk;
}

const payload = JSON.parse(input);
if (
  !payload ||
  !Array.isArray(payload.puzzles) ||
  !Number.isFinite(payload.timeout_seconds) ||
  payload.timeout_seconds < 0
) {
  throw new Error("Expected puzzles and a non-negative timeout_seconds.");
}

const results = payload.puzzles.map((puzzle) =>
  solvePuzzle(puzzle, payload.timeout_seconds)
);
process.stdout.write(JSON.stringify(results));
