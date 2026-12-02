"""Write the complete source CSV as bounded multi-row MySQL INSERTs."""

import argparse
import csv
import os
from pathlib import Path
import random
import tempfile
from decimal import Decimal, InvalidOperation


def sql_text(value: str) -> str:
    """Quote a text value for a SQL string literal."""
    return "'" + value.replace("\\", "\\\\").replace("'", "''") + "'"


def sampled_rows(reader, sample_size: int, seed: int):
    """Yield a seeded reservoir sample after scanning the complete CSV."""
    if sample_size < 1:
        raise ValueError("sample_size must be at least 1.")

    generator = random.Random(seed)
    sample = []
    seen = 0
    for row in reader:
        seen += 1
        if seen <= sample_size:
            sample.append(row)
            continue

        selected = generator.randrange(seen)
        if selected < sample_size:
            sample[selected] = row

    if seen < sample_size:
        raise ValueError(
            f"Requested {sample_size:,} rows, but the CSV contains only {seen:,}."
        )
    yield from sample


def generate(
    input_path: Path,
    output_path: Path,
    batch_size: int,
    sample_size: int | None = None,
    seed: int = 42,
) -> int:
    if batch_size < 1:
        raise ValueError("batch_size must be at least 1.")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    row_count = 0
    temporary_path = None

    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="ascii",
            newline="\n",
            dir=output_path.parent,
            prefix=output_path.name + ".",
            suffix=".tmp",
            delete=False,
        ) as output:
            temporary_path = Path(output.name)
            output.write("USE sudoku_project;\n")

            with input_path.open("r", encoding="utf-8-sig", newline="") as source:
                reader = csv.DictReader(source)
                expected_columns = {"id", "puzzle", "solution", "clues", "difficulty"}
                if set(reader.fieldnames or []) != expected_columns:
                    raise ValueError(
                        "CSV must have exactly these columns: "
                        "id, puzzle, solution, clues, difficulty."
                    )

                rows = (
                    reader
                    if sample_size is None
                    else sampled_rows(reader, sample_size, seed)
                )
                batch = []
                for row_number, row in enumerate(rows, start=1):
                    location = (
                        f"CSV line {row_number + 1}"
                        if sample_size is None
                        else f"sample row {row_number}"
                    )
                    puzzle = row["puzzle"]
                    solution = row["solution"]
                    if len(puzzle) != 81 or any(c not in "123456789." for c in puzzle):
                        raise ValueError(f"Invalid puzzle string on {location}.")
                    if len(solution) != 81 or any(c not in "123456789" for c in solution):
                        raise ValueError(f"Invalid solution string on {location}.")

                    try:
                        puzzle_id = int(row["id"])
                        clues = int(row["clues"])
                        difficulty = Decimal(row["difficulty"])
                    except (TypeError, ValueError, InvalidOperation) as error:
                        raise ValueError(
                            f"Invalid numeric value on {location}."
                        ) from error

                    if puzzle_id < 1:
                        raise ValueError(f"Puzzle ID must be positive on {location}.")
                    if not 0 <= clues <= 81:
                        raise ValueError(f"Clue count is out of range on {location}.")
                    if clues != sum(cell != "." for cell in puzzle):
                        raise ValueError(f"Clue count mismatch on {location}.")
                    if (
                        not difficulty.is_finite()
                        or difficulty < 0
                        or difficulty != difficulty.quantize(Decimal("0.0001"))
                    ):
                        raise ValueError(f"Out-of-range value on {location}.")

                    batch.append(
                        f"({puzzle_id}, {sql_text(puzzle)}, {sql_text(solution)}, "
                        f"{clues}, {format(difficulty, 'f')})"
                    )
                    row_count += 1

                    if len(batch) == batch_size:
                        output.write(
                            "INSERT INTO dataset_puzzles "
                            "(id, puzzle, solution, clues, difficulty) VALUES\n"
                        )
                        output.write(",\n".join(batch))
                        output.write(";\n")
                        batch.clear()

                if batch:
                    output.write(
                        "INSERT INTO dataset_puzzles "
                        "(id, puzzle, solution, clues, difficulty) VALUES\n"
                    )
                    output.write(",\n".join(batch))
                    output.write(";\n")

            output.flush()
            os.fsync(output.fileno())

        os.replace(temporary_path, output_path)
        return row_count
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=Path("sudoku dataset.csv"))
    parser.add_argument("--output", type=Path, default=Path("data.sql"))
    parser.add_argument("--batch-size", type=int, default=500)
    parser.add_argument(
        "--sample-size",
        type=int,
        help="Optional seeded sample size for a small demo export; otherwise export every row.",
    )
    parser.add_argument("--seed", type=int, default=42)
    arguments = parser.parse_args()

    count = generate(
        arguments.input,
        arguments.output,
        arguments.batch_size,
        sample_size=arguments.sample_size,
        seed=arguments.seed,
    )
    export_type = "sampled " if arguments.sample_size is not None else ""
    print(f"Wrote {count:,} {export_type}puzzle rows to {arguments.output}.")


if __name__ == "__main__":
    main()
