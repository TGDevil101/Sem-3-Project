import csv
from pathlib import Path
import re
import tempfile
import unittest

from scripts.generate_data_sql import generate


class DataSqlGeneratorTests(unittest.TestCase):
    def test_writes_all_rows_in_bounded_insert_statements(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            input_path = root / "input.csv"
            output_path = root / "data.sql"
            with input_path.open("w", newline="", encoding="utf-8") as file:
                writer = csv.writer(file)
                writer.writerow(["id", "puzzle", "solution", "clues", "difficulty"])
                writer.writerow([1, "." * 81, "1" * 81, 0, "0.0"])
                writer.writerow([2, "." * 80 + "1", "2" * 81, 1, "1.25"])

            count = generate(input_path, output_path, batch_size=1)
            sql = output_path.read_text(encoding="ascii")

            self.assertEqual(count, 2)
            self.assertEqual(sql.count("INSERT INTO dataset_puzzles"), 2)
            self.assertIn("(1, '" + "." * 81 + "', '" + "1" * 81 + "', 0, 0.0);", sql)
            self.assertIn("(2, '" + "." * 80 + "1', '" + "2" * 81 + "', 1, 1.25);", sql)

    def test_seeded_demo_export_is_a_subset_of_the_full_csv(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            input_path = root / "input.csv"
            output_path = root / "demo.sql"
            with input_path.open("w", newline="", encoding="utf-8") as file:
                writer = csv.writer(file)
                writer.writerow(["id", "puzzle", "solution", "clues", "difficulty"])
                solution = "534678912672195348198342567859761423426853791713924856961537284287419635345286179"
                for puzzle_id in range(1, 11):
                    position = puzzle_id - 1
                    puzzle = "." * position + solution[position] + "." * (80 - position)
                    writer.writerow([puzzle_id, puzzle, solution, 1, "1.0"])

            count = generate(
                input_path,
                output_path,
                batch_size=2,
                sample_size=4,
                seed=7,
            )
            sql = output_path.read_text(encoding="ascii")
            ids = [int(value) for value in re.findall(r"\((\d+), '\.", sql)]

            self.assertEqual(count, 4)
            self.assertEqual(len(ids), 4)
            self.assertTrue(all(1 <= puzzle_id <= 10 for puzzle_id in ids))


if __name__ == "__main__":
    unittest.main()
