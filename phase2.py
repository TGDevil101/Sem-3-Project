"""Reusable Phase 2 sampling, solver logging, analysis, and report helpers."""

import csv
import json
import os
from pathlib import Path
import random
import subprocess
import uuid

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN
from pptx.util import Inches, Pt
from sqlalchemy import URL, create_engine

from phase2_db import get_db_connection


SOURCE_COLUMNS = {"id", "puzzle", "solution", "clues", "difficulty"}
PROJECT_ROOT = Path(__file__).resolve().parent
READ_RUN_SQL = """
SELECT a.attempt_id, a.dataset_puzzle_id, a.analysis_run_id,
       a.solve_time_ms, a.backtracks, a.solved, a.timed_out, a.created_at,
       d.puzzle, d.clues, d.difficulty
FROM solve_attempts AS a
JOIN dataset_puzzles AS d ON d.id = a.dataset_puzzle_id
WHERE a.origin = 'analysis' AND a.analysis_run_id = %(run_id)s
ORDER BY a.attempt_id
"""


def sample_csv_reservoir(csv_path: Path, sample_size: int, seed: int) -> pd.DataFrame:
    """Draw a reproducible uniform sample from a CSV without loading it all."""
    if sample_size < 1:
        raise ValueError("sample_size must be positive.")

    generator = random.Random(seed)
    sample = []
    seen = 0

    with Path(csv_path).open("r", encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source)
        if set(reader.fieldnames or []) != SOURCE_COLUMNS:
            raise ValueError(
                "CSV must have exactly these columns: "
                "id, puzzle, solution, clues, difficulty."
            )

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
    if seen == 0:
        raise ValueError("The CSV contains no puzzle rows.")

    frame = pd.DataFrame(sample)
    frame["id"] = pd.to_numeric(frame["id"], errors="raise").astype("int64")
    frame["clues"] = pd.to_numeric(frame["clues"], errors="raise").astype("int64")
    frame["difficulty"] = pd.to_numeric(frame["difficulty"], errors="raise")
    frame.attrs["source_row_count"] = seen
    frame.attrs["seed"] = seed
    return frame


def run_javascript_solver_batch(
    puzzles: list[str], timeout_seconds: float
) -> list[dict]:
    """Run the shared native-JavaScript solver once for a batch of puzzles."""
    completed = subprocess.run(
        ["node", str(PROJECT_ROOT / "scripts" / "solve_batch.js")],
        input=json.dumps(
            {"puzzles": puzzles, "timeout_seconds": timeout_seconds},
            separators=(",", ":"),
        ),
        text=True,
        capture_output=True,
        check=False,
    )
    if completed.returncode != 0:
        detail = completed.stderr.strip() or "No error details were returned."
        raise RuntimeError(
            f"The JavaScript solver batch failed (exit code {completed.returncode}): {detail}"
        )

    try:
        results = json.loads(completed.stdout)
    except json.JSONDecodeError as error:
        raise RuntimeError("The JavaScript solver returned invalid JSON.") from error
    expected_fields = {
        "solved",
        "solution",
        "solve_time_ms",
        "backtracks",
        "timed_out",
    }
    if (
        not isinstance(results, list)
        or len(results) != len(puzzles)
        or any(not isinstance(result, dict) or set(result) != expected_fields for result in results)
    ):
        raise RuntimeError("The JavaScript solver returned an unexpected result shape.")
    return results


def run_and_log_sample(
    sample: pd.DataFrame,
    timeout_seconds: float = 5.0,
    batch_size: int = 100,
) -> str:
    """Run the shared solver and save one analysis batch to MySQL."""
    if sample.empty:
        raise ValueError("Cannot run an empty sample.")
    if batch_size < 1:
        raise ValueError("batch_size must be positive.")

    results = run_javascript_solver_batch(
        sample["puzzle"].tolist(), timeout_seconds=timeout_seconds
    )
    run_id = str(uuid.uuid4())
    connection = get_db_connection()
    try:
        cursor = connection.cursor()
        try:
            pending = []
            for row, result in zip(sample.itertuples(index=False), results):
                pending.append(
                    (
                        int(row.id),
                        run_id,
                        result["solve_time_ms"],
                        result["backtracks"],
                        int(result["solved"]),
                        int(result["timed_out"]),
                    )
                )

                if len(pending) == batch_size:
                    cursor.executemany(
                        """
                        INSERT INTO solve_attempts (
                            dataset_puzzle_id, custom_puzzle_id, analysis_run_id,
                            solve_time_ms, backtracks, solved, timed_out, origin
                        )
                        VALUES (%s, NULL, %s, %s, %s, %s, %s, 'analysis')
                        """,
                        pending,
                    )
                    connection.commit()
                    pending.clear()

            if pending:
                cursor.executemany(
                    """
                    INSERT INTO solve_attempts (
                        dataset_puzzle_id, custom_puzzle_id, analysis_run_id,
                        solve_time_ms, backtracks, solved, timed_out, origin
                    )
                    VALUES (%s, NULL, %s, %s, %s, %s, %s, 'analysis')
                    """,
                    pending,
                )
                connection.commit()
        finally:
            cursor.close()
    finally:
        connection.close()

    return run_id


def read_analysis_run(run_id: str) -> pd.DataFrame:
    """Read one run from MySQL through pandas and SQLAlchemy."""
    url = URL.create(
        "mysql+pymysql",
        username=os.getenv("MYSQL_USER", "root"),
        password=os.getenv("MYSQL_PASSWORD", ""),
        host=os.getenv("MYSQL_HOST", "127.0.0.1"),
        port=int(os.getenv("MYSQL_PORT", "3306")),
        database=os.getenv("MYSQL_DATABASE", "sudoku_project"),
    )
    engine = create_engine(url)
    try:
        return pd.read_sql(READ_RUN_SQL, engine, params={"run_id": run_id})
    finally:
        engine.dispose()


def add_puzzle_features(frame: pd.DataFrame) -> pd.DataFrame:
    """Add row, column, box, and given-digit counts for each puzzle."""
    result = frame.copy()
    feature_rows = []

    for puzzle, recorded_clues in zip(result["puzzle"], result["clues"]):
        grid = np.array(list(puzzle)).reshape(9, 9)
        given_mask = grid != "."
        actual_clues = int(given_mask.sum())
        if actual_clues != int(recorded_clues):
            raise ValueError("A sampled puzzle's stored clue count does not match its grid.")

        features = {}
        for index in range(9):
            features[f"clues_row_{index + 1}"] = int(given_mask[index, :].sum())
            features[f"clues_column_{index + 1}"] = int(given_mask[:, index].sum())

        for box_row in range(3):
            for box_column in range(3):
                box_number = box_row * 3 + box_column + 1
                box = given_mask[
                    box_row * 3:(box_row + 1) * 3,
                    box_column * 3:(box_column + 1) * 3,
                ]
                features[f"clues_box_{box_number}"] = int(box.sum())

        for digit in "123456789":
            features[f"given_digit_{digit}"] = int((grid == digit).sum())
        feature_rows.append(features)

    features_frame = pd.DataFrame(feature_rows, index=result.index)
    return pd.concat([result, features_frame], axis=1)


def prepare_analysis(frame: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    """Keep raw outcomes, flag time outliers, and select valid timing rows."""
    if frame.empty:
        raise ValueError("No analysis results were read from MySQL.")
    if frame["attempt_id"].duplicated().any():
        raise ValueError("The returned run contains duplicate attempt IDs.")
    required_columns = [
        "puzzle",
        "difficulty",
        "clues",
        "solve_time_ms",
        "backtracks",
        "solved",
        "timed_out",
    ]
    missing_required_values = int(frame[required_columns].isna().sum().sum())
    if missing_required_values:
        raise ValueError("The returned analysis run contains missing required values.")

    raw = add_puzzle_features(frame)
    raw["solved"] = raw["solved"].astype(bool)
    raw["timed_out"] = raw["timed_out"].astype(bool)

    successful = raw.loc[raw["solved"] & ~raw["timed_out"]].copy()
    raw["time_outlier"] = False
    outlier_limits = None
    if not successful.empty:
        lower_quartile = successful["solve_time_ms"].quantile(0.25)
        upper_quartile = successful["solve_time_ms"].quantile(0.75)
        iqr = upper_quartile - lower_quartile
        lower_limit = lower_quartile - 1.5 * iqr
        upper_limit = upper_quartile + 1.5 * iqr
        outlier_limits = (float(lower_limit), float(upper_limit))
        raw.loc[successful.index, "time_outlier"] = (
            (successful["solve_time_ms"] < lower_limit)
            | (successful["solve_time_ms"] > upper_limit)
        )

    metrics = {
        "sample_size": len(raw),
        "missing_required_values": missing_required_values,
        "solved_count": int((raw["solved"] & ~raw["timed_out"]).sum()),
        "timeout_count": int(raw["timed_out"].sum()),
        "unsolved_count": int((~raw["solved"] & ~raw["timed_out"]).sum()),
        "successful_count": len(successful),
        "outlier_count": int(raw["time_outlier"].sum()),
        "outlier_limits_ms": outlier_limits,
        "time_skewness": (
            float(successful["solve_time_ms"].skew())
            if len(successful) >= 3
            else float("nan")
        ),
    }
    return raw, successful, metrics


def spearman_value(frame: pd.DataFrame, left: str, right: str) -> float:
    """Return a rank correlation, or NaN when the sample cannot define one."""
    pair = frame[[left, right]].dropna()
    if len(pair) < 2 or pair[left].nunique() < 2 or pair[right].nunique() < 2:
        return float("nan")
    return float(pair[left].corr(pair[right], method="spearman"))


def _format_number(value: float, digits: int = 3) -> str:
    if not np.isfinite(value):
        return "not estimable"
    return f"{value:.{digits}f}"


def _save_scatter(
    frame: pd.DataFrame,
    x_column: str,
    y_column: str,
    x_label: str,
    y_label: str,
    title: str,
    output_path: Path,
) -> None:
    figure, axis = plt.subplots(figsize=(7.2, 4.4))
    axis.scatter(frame[x_column], np.log1p(frame[y_column]), alpha=0.55, s=22, color="#247650")
    axis.set_xlabel(x_label)
    axis.set_ylabel(f"log(1 + {y_label})")
    axis.set_title(title)
    axis.grid(alpha=0.2)
    figure.tight_layout()
    figure.savefig(output_path, dpi=150)
    plt.close(figure)


def create_charts(successful: pd.DataFrame, output_directory: Path) -> dict[str, Path]:
    """Save four solver-comparison charts using successful, non-timeout results."""
    output_directory.mkdir(parents=True, exist_ok=True)
    chart_specs = {
        "difficulty_time": (
            "difficulty",
            "solve_time_ms",
            "Dataset difficulty rating",
            "solve time in ms",
            "Difficulty rating and solver time",
        ),
        "difficulty_backtracks": (
            "difficulty",
            "backtracks",
            "Dataset difficulty rating",
            "backtracks",
            "Difficulty rating and solver backtracks",
        ),
        "clues_time": (
            "clues",
            "solve_time_ms",
            "Given clues",
            "solve time in ms",
            "Clue count and solver time",
        ),
        "clues_backtracks": (
            "clues",
            "backtracks",
            "Given clues",
            "backtracks",
            "Clue count and solver backtracks",
        ),
    }
    paths = {}
    for name, spec in chart_specs.items():
        path = output_directory / f"{name}.png"
        if successful.empty:
            figure, axis = plt.subplots(figsize=(7.2, 4.4))
            axis.text(
                0.5,
                0.5,
                "No successful non-timeout solves in this run.\n"
                "A comparison cannot be estimated.",
                ha="center",
                va="center",
                wrap=True,
            )
            axis.set_axis_off()
            figure.tight_layout()
            figure.savefig(path, dpi=150)
            plt.close(figure)
        else:
            _save_scatter(successful, *spec, path)
        paths[name] = path
    return paths


def chart_interpretations(successful: pd.DataFrame) -> dict[str, str]:
    """Build measured, sample-scoped interpretations for each comparison."""
    comparisons = {
        "difficulty_time": ("difficulty", "solve_time_ms", "rating and solve time"),
        "difficulty_backtracks": ("difficulty", "backtracks", "rating and backtracks"),
        "clues_time": ("clues", "solve_time_ms", "clues and solve time"),
        "clues_backtracks": ("clues", "backtracks", "clues and backtracks"),
    }
    interpretations = {}
    for name, (left, right, label) in comparisons.items():
        rho = spearman_value(successful, left, right)
        if not np.isfinite(rho):
            interpretations[name] = (
                f"For {label}, Spearman's rho is not estimable in the "
                f"{len(successful):,} successful sampled puzzles because one value "
                "does not vary enough."
            )
        else:
            direction = "positive" if rho > 0 else "negative" if rho < 0 else "zero"
            interpretations[name] = (
                f"For {label}, Spearman's rho is {_format_number(rho)} "
                f"({direction} rank association) across {len(successful):,} "
                "successful sampled puzzles. This is a sample association, not "
                "evidence of causation or a guarantee for other solvers."
            )
    return interpretations


def write_eda_report(
    frame: pd.DataFrame,
    successful: pd.DataFrame,
    metrics: dict,
    source_row_count: int,
    seed: int,
    run_id: str,
    charts: dict[str, Path],
    output_path: Path,
) -> str:
    """Write the report using values measured from the selected MySQL run."""
    interpretations = chart_interpretations(successful)
    mean_time = successful["solve_time_ms"].mean() if not successful.empty else float("nan")
    median_time = successful["solve_time_ms"].median() if not successful.empty else float("nan")
    mean_backtracks = successful["backtracks"].mean() if not successful.empty else float("nan")
    median_backtracks = successful["backtracks"].median() if not successful.empty else float("nan")
    skewness = metrics["time_skewness"]
    outlier_limits = metrics["outlier_limits_ms"]
    limits_text = (
        "not available"
        if outlier_limits is None
        else f"{_format_number(outlier_limits[0], 1)} to {_format_number(outlier_limits[1], 1)} ms"
    )
    chart_lines = []
    for name, interpretation in interpretations.items():
        relative_path = Path("eda_charts") / charts[name].name
        chart_lines.extend(
            [
                f"### {name.replace('_', ' ').title()}",
                f"![{name.replace('_', ' ')}]({relative_path.as_posix()})",
                "",
                interpretation,
                "",
            ]
        )

    report = f"""# Phase 2 EDA Report

## Research question

Does the dataset difficulty rating predict how hard this backtracking solver finds a puzzle? Solver effort is measured using solve time and the number of failed guesses (backtracks). The results describe this solver and this sampled run; they do not establish causation.

## Method

- Source: the supplied CSV, sampled from all **{source_row_count:,}** rows using reservoir sampling.
- Sample size: **{len(frame):,}**; random seed: **{seed}**.
- Analysis run ID: `{run_id}`.
- Solver timeout: **5 seconds per puzzle**.
- The same JavaScript solver is used by the website and the batch run. Results were logged to MySQL and read back for this report.

## Result cleaning decisions

| Case | Measured count | Decision and reason |
|---|---:|---|
| Successful solves | {metrics['solved_count']:,} | Keep for completed solve-time and backtrack comparisons. |
| Missing required result values | {metrics['missing_required_values']:,} | No rows are dropped; stop analysis if any required value is missing. |
| Timeouts | {metrics['timeout_count']:,} | Keep and report as censored outcomes; exclude from completed solve-time summaries because the recorded duration is only the timeout limit. |
| Unsolved without timeout | {metrics['unsolved_count']:,} | Keep and report separately; exclude from completed solve-time summaries because no solution was returned. |
| Successful-time IQR outliers | {metrics['outlier_count']:,} | Flag using the 1.5×IQR rule; retain them and report robust medians as well as means. The rule flags observations, it does not prove they are errors. |
| Time skewness among successful solves | {_format_number(skewness)} | Inspect the distribution and use log(1 + milliseconds) in charts; report medians and rank correlations so a long right tail is not hidden. |
| IQR bounds | {limits_text} | Computed only from successful, non-timeout solve times. |

No observations were silently dropped from the raw run. The successful subset is used only where a completed solution time is required.

## Summary of measured results

- Returned rows for this run: **{len(frame):,}**.
- Successful solves: **{metrics['solved_count']:,}**; timeouts: **{metrics['timeout_count']:,}**; unsolved without timeout: **{metrics['unsolved_count']:,}**.
- Successful solve time: mean **{_format_number(mean_time, 2)} ms**, median **{_format_number(median_time, 2)} ms**.
- Successful backtracks: mean **{_format_number(mean_backtracks, 2)}**, median **{_format_number(median_backtracks, 2)}**.

## Feature engineering

For each sampled grid, the notebook recomputed clue totals for all nine rows, all nine columns, and all nine 3×3 boxes, plus the count of each digit 1–9. The recomputed total clues were checked against the source `clues` value before analysis. These features allow position-pattern checks without changing the source dataset.

## Charts and evidence-based interpretations

{chr(10).join(chart_lines)}

## Limitations

- This is one reproducible sample of {len(frame):,} puzzles from a 3,000,000-row file, not a census of solver performance.
- A five-second timeout right-censors runtime: the solver may have completed later. Timeout rows are reported but are not assigned a completed solve time.
- Difficulty is the dataset author's rating; it is not a universal measure of computational difficulty.
- Solve times depend on the machine, Node.js runtime, and this solver's search order. A different solver can rank the same puzzles differently.
- Correlations are descriptive associations. The analysis does not prove that rating or clue count causes solver effort.
- Sampling variability, tied/rounded solve times, and the number of successful puzzles affect rank correlations.
"""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(report, encoding="utf-8")
    return report


def _add_text_slide(presentation, title: str, lines: list[str]) -> None:
    slide = presentation.slides.add_slide(presentation.slide_layouts[6])
    title_box = slide.shapes.add_textbox(Inches(0.6), Inches(0.35), Inches(12), Inches(0.65))
    title_frame = title_box.text_frame
    title_frame.text = title
    title_frame.paragraphs[0].font.size = Pt(26)
    title_frame.paragraphs[0].font.bold = True
    title_frame.paragraphs[0].font.color.rgb = RGBColor(31, 92, 63)

    body = slide.shapes.add_textbox(Inches(0.8), Inches(1.25), Inches(11.7), Inches(5.5))
    frame = body.text_frame
    frame.word_wrap = True
    for index, line in enumerate(lines):
        paragraph = frame.paragraphs[0] if index == 0 else frame.add_paragraph()
        paragraph.text = line
        paragraph.font.size = Pt(18)
        paragraph.space_after = Pt(14)


def write_eda_presentation(
    frame: pd.DataFrame,
    successful: pd.DataFrame,
    metrics: dict,
    source_row_count: int,
    seed: int,
    run_id: str,
    charts: dict[str, Path],
    output_path: Path,
) -> None:
    """Create a short PowerPoint deck with actual sample values and charts."""
    presentation = Presentation()
    presentation.slide_width = Inches(13.333)
    presentation.slide_height = Inches(7.5)

    _add_text_slide(
        presentation,
        "Does dataset rating predict solver effort?",
        [
            "Sudoku Solver · Phase 2 EDA",
            f"Random sample: {len(frame):,} of {source_row_count:,} puzzles · seed {seed}",
            f"MySQL analysis run: {run_id}",
            "One backtracking solver, shared with the website.",
        ],
    )

    _add_text_slide(
        presentation,
        "Method and outcome handling",
        [
            "A seeded reservoir sample was drawn across the full CSV without loading all rows into memory.",
            f"Successful: {metrics['solved_count']:,} · Timed out: {metrics['timeout_count']:,} · Unsolved: {metrics['unsolved_count']:,}",
            "Timeouts are right-censored at five seconds; they are reported separately and excluded from completed solve-time summaries.",
            f"Successful-time outliers flagged (1.5×IQR) and retained: {metrics['outlier_count']:,}.",
        ],
    )

    mean_time = successful["solve_time_ms"].mean() if not successful.empty else float("nan")
    median_time = successful["solve_time_ms"].median() if not successful.empty else float("nan")
    mean_backtracks = successful["backtracks"].mean() if not successful.empty else float("nan")
    median_backtracks = successful["backtracks"].median() if not successful.empty else float("nan")
    _add_text_slide(
        presentation,
        "Measured summary",
        [
            f"Successful solve time: mean {_format_number(mean_time, 2)} ms; median {_format_number(median_time, 2)} ms.",
            f"Successful backtracks: mean {_format_number(mean_backtracks, 2)}; median {_format_number(median_backtracks, 2)}.",
            f"Successful solve-time skewness: {_format_number(metrics['time_skewness'])}.",
            "The medians and log-scaled charts help show a skewed distribution without deleting observations.",
        ],
    )

    interpretations = chart_interpretations(successful)
    for name, chart_path in charts.items():
        slide = presentation.slides.add_slide(presentation.slide_layouts[6])
        title_box = slide.shapes.add_textbox(Inches(0.6), Inches(0.3), Inches(12), Inches(0.55))
        title_box.text_frame.text = name.replace("_", " ").title()
        title_box.text_frame.paragraphs[0].font.size = Pt(24)
        title_box.text_frame.paragraphs[0].font.bold = True
        slide.shapes.add_picture(str(chart_path), Inches(0.65), Inches(1.0), width=Inches(7.0))
        text_box = slide.shapes.add_textbox(Inches(7.95), Inches(1.45), Inches(4.7), Inches(4.8))
        paragraph = text_box.text_frame.paragraphs[0]
        paragraph.text = interpretations[name]
        paragraph.font.size = Pt(17)
        paragraph.alignment = PP_ALIGN.LEFT

    _add_text_slide(
        presentation,
        "Limitations",
        [
            "The results apply to this sample, machine, timeout, and solver implementation.",
            "Difficulty is the dataset author's rating, not a universal measure of algorithmic complexity.",
            "Correlations describe association and do not demonstrate causation.",
            "A timeout means the true completion time is unknown beyond the five-second cutoff.",
        ],
    )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    presentation.save(output_path)
