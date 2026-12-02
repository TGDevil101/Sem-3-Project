import unittest

from solver import PuzzleValidationError, solve_puzzle, validate_puzzle


PUZZLE = "53..7....6..195....98....6.8...6...34..8.3..17...2...6.6....28....419..5....8..79"
SOLUTION = "534678912672195348198342567859761423426853791713924856961537284287419635345286179"


class SolverTests(unittest.TestCase):
    def test_solves_a_valid_puzzle(self):
        result = solve_puzzle(PUZZLE)

        self.assertTrue(result.solved)
        self.assertEqual(result.solution, SOLUTION)
        self.assertFalse(result.timed_out)
        self.assertGreaterEqual(result.solve_time_ms, 0)
        self.assertGreaterEqual(result.backtracks, 0)

    def test_rejects_malformed_and_conflicting_puzzles(self):
        with self.assertRaises(PuzzleValidationError):
            validate_puzzle("too short")

        with self.assertRaises(PuzzleValidationError):
            validate_puzzle("x" + "." * 80)

        with self.assertRaises(PuzzleValidationError):
            validate_puzzle("11" + "." * 79)

    def test_records_a_timeout_without_claiming_a_solution(self):
        result = solve_puzzle("." * 81, timeout_seconds=0)

        self.assertFalse(result.solved)
        self.assertIsNone(result.solution)
        self.assertTrue(result.timed_out)


if __name__ == "__main__":
    unittest.main()
