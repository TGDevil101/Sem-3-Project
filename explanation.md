# Project Explanation and Viva Guide

## 1. What the project does

This project has three connected parts:

1. **FSD website:** enter or load a Sudoku puzzle, solve it, and view saved attempts.
2. **DBMS:** keep the source puzzles, custom puzzles, and solve attempts in MySQL.
3. **EDA:** run the same solver on a reproducible sample and study how the dataset rating relates to this solver's time and backtracks.

The website runs on the demo laptop at `http://127.0.0.1:5000`. It is not a hosted website.

## 2. Important files

| File or folder | What it is for |
| --- | --- |
| `app.py` | Flask pages and API routes. It validates requests, calls the solver, loads puzzles, saves attempts, and returns history. |
| `solver.py` | The reusable backtracking algorithm, puzzle validation, solve time, backtrack count, and timeout handling. |
| `db.py` | Opens a local MySQL connection using environment variables. |
| `schema.sql` | Creates the database and tables, keys, relationships, and constraints. |
| `scripts\generate_data_sql.py` | Reads the Kaggle CSV and writes MySQL insert statements in manageable batches. |
| `templates\` | HTML for the solver page and solve history. |
| `static\solver.js` | Builds and validates the grid in the browser, calls Flask, and updates the page. |
| `static\history.js` | Requests and displays saved solve attempts. |
| `static\style.css` | Page layout, colors, and responsive styling. |
| `phase2.py` | Sampling, solver logging, database read-back, feature engineering, charts, report, and presentation helpers. |
| `notebooks\sudoku_eda_phase2.ipynb` | Runs the Phase 2 analysis steps in order. |
| `sudoku_eda_phase1.ipynb` | Records the original dataset inspection. |
| `tests\` | Automated checks for the solver, website behavior, SQL generation, and analysis helpers. |
| `reports\ERD.svg` | Visual database relationships. |
| `reports\database_normalization.md` | Functional dependencies, candidate keys, normalization, constraints, and example SQL queries. |
| `reports\FSD_report.md` | Website report and the professor's demonstration rubric. |

## 3. How a website solve works

1. JavaScript creates 81 input cells and reads them as an 81-character puzzle. A blank cell is represented as a period (`.`).
2. JavaScript checks that the given digits do not repeat in any row, column, or 3x3 box.
3. The browser sends the puzzle to Flask as JSON at `/api/solve`.
4. Flask validates the request again. Server-side validation matters because requests can be sent without using the page.
5. `solver.py` tries possible digits recursively. If a choice leads to a dead end, it removes that choice and increments the backtrack count. A timer stops a solve that exceeds the configured limit.
6. Flask saves the measured solve time, backtracks, solved/timeout result, and timestamp to MySQL. It links the attempt either to the dataset puzzle or to a custom puzzle.
7. JavaScript displays the actual response. The history page asks Flask for recent website attempts and shows database results.

Invalid requests are rejected and are not recorded as valid attempts. A valid puzzle that times out or has no solution is still recorded, so the outcome is not hidden.

## 4. How the database is organized

- `dataset_puzzles` contains source dataset rows: ID, puzzle, solution, clue count, and rating.
- `custom_puzzles` contains grids typed directly into the website.
- `solve_attempts` contains one row per solve attempt: puzzle reference, time, backtracks, result, origin, and timestamp.

An attempt has exactly one puzzle reference: either `dataset_puzzle_id` or `custom_puzzle_id`. It does not duplicate the puzzle text. This lets several attempts point to the same stored puzzle while keeping attempt measurements separate.

The `reports\database_normalization.md` file explains the functional dependencies and candidate keys. Each relation has a single-column primary key, so there is no partial dependency on part of a composite key. The report also explains why the stated determinants are candidate keys for the BCNF discussion. `schema.sql` enforces primary keys, foreign keys, `NOT NULL`, `UNIQUE`, `CHECK`, and `DEFAULT` rules.

## 5. How the data moves through Phase 2

1. The notebook reads the source CSV using reservoir sampling. The fixed seed makes the sample repeatable, and the algorithm scans the whole CSV rather than selecting only its first rows.
2. The shared solver runs on the sample and records each outcome in `solve_attempts` with `origin = 'analysis'` and a run ID.
3. The notebook reads that run back from MySQL through `pandas.read_sql`.
4. The analysis retains raw outcomes, records timeout/unsolved counts, flags timing outliers, and compares successful solve times and backtracks with clue counts and dataset difficulty.
5. Features include clue counts per row, column, and box, plus counts of each given digit.

The notebook creates charts, a report, and a presentation from measured database results. Until it has been run on the demo laptop, there are no Phase 2 findings to quote. Any chart used in the presentation needs a written interpretation based on its real values and a note about limitations.

## 6. Run it on the demo laptop

Use the detailed commands in `README.md`. In short:

1. Install Python 3.10+ and MySQL 8.0.16+.
2. Clone `https://github.com/TGDevil101/Sem-3-Project.git`.
3. Download the CC0 Kaggle CSV and place it in the project folder as `sudoku dataset.csv`. The large CSV and generated SQL are not in Git.
4. Create and activate `.venv`, then install `requirements.txt`.
5. Set the local MySQL environment variables in PowerShell.
6. Run `schema.sql`, generate `data.sql` from the CSV, import it, and verify `SELECT COUNT(*) FROM dataset_puzzles;`.
7. Run `python app.py` and open `http://127.0.0.1:5000`.
8. Run the tests and the Phase 2 notebook after confirming the database is loaded.

The full import is large. Do not tell the professor it succeeded until the count query and website/database flow have been checked on that laptop.

## 7. Professor's five-mark demonstration rubric

The supplied rubric screenshot is included in `reports\assets\professor_rubric.png` and referenced from the FSD report. The existing features map to the listed areas:

- **Working functionality:** enter/load a puzzle, solve, save the attempt, and open history.
- **Interface and responsiveness:** the grid and layout are styled for different screen sizes.
- **JavaScript interactivity:** the grid accepts input, validates givens, sends requests, and displays results.
- **Navigation:** links connect the solver and solve-history pages.
- **Error handling and validation:** invalid grids, missing puzzle IDs, database failures, unsolved puzzles, and timeouts receive explicit messages.

These are implementation features, not proof that the final laptop demo has been tested. Capture genuine application screenshots only after completing the real local MySQL workflow.

## 8. Short viva answers to practice

- **Why use Flask?** It serves the HTML pages and provides a small Python API that can reuse the same solver module as the analysis.
- **Why MySQL?** It is the required DBMS and supports the keys and constraints used in the schema.
- **Why separate puzzle and attempt tables?** A puzzle can be attempted many times, and every attempt can have different measurements. Keeping them separate avoids repeating puzzle data.
- **What is backtracking?** The solver tries a legal digit, continues recursively, and undoes that choice when it reaches a contradiction.
- **What is the research question?** Whether the dataset's difficulty rating predicts how hard this particular solver finds a puzzle, measured by time and backtracks. The result must come from the completed Phase 2 run, not from assumptions.
- **What are the limitations?** One solver and one seeded sample do not represent every solving method or all possible performance conditions. The timeout also censors the hardest cases and must be reported.

Be ready to explain the code your team presents, especially the solver recursion, request validation, SQL foreign keys, and how notebook rows are read from MySQL. This guide is an overview; it does not replace reading and understanding those code paths.
