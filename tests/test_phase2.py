import csv
from datetime import datetime
from pathlib import Path
import tempfile
import unittest

import pandas as pd

from phase2 import (
    add_puzzle_features,
    create_charts,
    prepare_analysis,
    run_javascript_solver_batch,
    sample_csv_reservoir,
    write_eda_presentation,
    write_eda_report,
)


PUZZLE = "53..7....6..195....98....6.8...6...34..8.3..17...2...6.6....28....419..5....8..79"
CLUES = sum(cell != "." for cell in PUZZLE)


class Phase2Tests(unittest.TestCase):
    def test_phase2_uses_the_shared_javascript_solver(self):
        results = run_javascript_solver_batch([PUZZLE], timeout_seconds=5)

        self.assertEqual(len(results), 1)
        self.assertTrue(results[0]["solved"])
        self.assertEqual(
            results[0]["solution"],
            "534678912672195348198342567859761423426853791713924856961537284287419635345286179",
        )

    def test_seeded_reservoir_sample_is_repeatable_and_scans_all_rows(self):
        with tempfile.TemporaryDirectory() as directory:
            csv_path = Path(directory) / "puzzles.csv"
            with csv_path.open("w", newline="", encoding="utf-8") as file:
                writer = csv.DictWriter(
                    file,
                    fieldnames=["id", "puzzle", "solution", "clues", "difficulty"],
                )
                writer.writeheader()
                for puzzle_id in range(1, 21):
                    writer.writerow(
                        {
                            "id": puzzle_id,
                            "puzzle": PUZZLE,
                            "solution": "0" * 81,
                            "clues": CLUES,
                            "difficulty": "1.0",
                        }
                    )

            first = sample_csv_reservoir(csv_path, sample_size=5, seed=12)
            second = sample_csv_reservoir(csv_path, sample_size=5, seed=12)

            self.assertEqual(first["id"].tolist(), second["id"].tolist())
            self.assertEqual(first.attrs["source_row_count"], 20)
            self.assertEqual(len(first), 5)

    def test_features_and_result_cleaning_keep_all_outcomes(self):
        rows = []
        times = [10, 11, 12, 13, 14, 10000, 5000, 30]
        outcomes = [
            (True, False),
            (True, False),
            (True, False),
            (True, False),
            (True, False),
            (True, False),
            (False, True),
            (False, False),
        ]
        for index, (solve_time, (solved, timed_out)) in enumerate(zip(times, outcomes), 1):
            rows.append(
                {
                    "attempt_id": index,
                    "dataset_puzzle_id": index,
                    "analysis_run_id": "test-run",
                    "solve_time_ms": solve_time,
                    "backtracks": index * 2,
                    "solved": solved,
                    "timed_out": timed_out,
                    "created_at": datetime(2026, 1, 1),
                    "puzzle": PUZZLE,
                    "clues": CLUES,
                    "difficulty": float(index),
                }
            )
        frame = pd.DataFrame(rows)

        featured = add_puzzle_features(frame)
        raw, successful, metrics = prepare_analysis(frame)

        self.assertEqual(featured.loc[0, "clues_row_1"], 3)
        self.assertEqual(sum(featured.loc[0, f"given_digit_{digit}"] for digit in "123456789"), CLUES)
        self.assertEqual(len(raw), 8)
        self.assertEqual(len(successful), 6)
        self.assertEqual(metrics["timeout_count"], 1)
        self.assertEqual(metrics["unsolved_count"], 1)
        self.assertEqual(metrics["outlier_count"], 1)
        self.assertEqual(metrics["missing_required_values"], 0)

    def test_reports_and_presentation_are_generated_from_measured_rows(self):
        rows = []
        for index, solve_time in enumerate([10, 12, 18], 1):
            rows.append(
                {
                    "attempt_id": index,
                    "dataset_puzzle_id": index,
                    "analysis_run_id": "report-test",
                    "solve_time_ms": solve_time,
                    "backtracks": index,
                    "solved": True,
                    "timed_out": False,
                    "created_at": datetime(2026, 1, 1),
                    "puzzle": PUZZLE,
                    "clues": CLUES,
                    "difficulty": float(index),
                }
            )
        raw, successful, metrics = prepare_analysis(pd.DataFrame(rows))

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            charts = create_charts(successful, root / "eda_charts")
            report_path = root / "EDA_report.md"
            presentation_path = root / "EDA_presentation.pptx"
            report = write_eda_report(
                raw, successful, metrics, 3_000_000, 42, "report-test", charts, report_path
            )
            write_eda_presentation(
                raw, successful, metrics, 3_000_000, 42, "report-test", charts, presentation_path
            )

            self.assertIn("Successful solves: **3**", report)
            self.assertIn("3,000,000", report)
            self.assertTrue(report_path.exists())
            self.assertTrue(presentation_path.exists())
            self.assertEqual(len(list((root / "eda_charts").glob("*.png"))), 4)


if __name__ == "__main__":
    unittest.main()
