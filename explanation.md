# Project Explanation and Viva Guide

## 1. What the project does

1. **FSD website:** Enter or load a Sudoku puzzle, solve it, and view saved attempts.
2. **DBMS:** Store source puzzles, custom puzzles, and solve attempts in MySQL.
3. **EDA:** Run the same JavaScript solver on a reproducible sample and study how the dataset rating relates to this solver's time and backtracks.

The website runs locally at `http://127.0.0.1:5000`. It is not a hosted website.

## 2. Important files

| File or folder | What it is for |
| --- | --- |
| `server.js` | Node.js web server, static pages, JSON endpoints, and MySQL persistence. |
| `solver.js` | Shared JavaScript backtracking solver, validation, solve time, backtrack count, and timeout handling. |
| `templates\` | HTML for the solver page and solve history. |
| `static\solver.js` | Builds and validates the grid, calls the JavaScript backend, and displays results. |
| `static\history.js` | Requests and displays saved solve attempts. |
| `static\style.css` | Page layout, colors, and responsive styling. |
| `schema.sql` | MySQL tables, keys, relationships, and constraints. |
| `scripts\generate_data_sql.js` | Streams the Kaggle CSV and writes MySQL insert statements in manageable batches. |
| `scripts\solve_batch.js` | Runs the shared solver for a batch submitted by the EDA workflow. |
| `phase2.py` | Python EDA sampling, database read-back, feature engineering, charts, report, and presentation helpers. It invokes the JavaScript solver rather than implementing a separate solver. |
| `phase2_db.py` | MySQL connection helper used only by the Python EDA workflow. |
| `notebooks\` and `sudoku_eda_phase1.ipynb` | Phase 1 and Phase 2 EDA notebooks. |
| `tests\` | JavaScript tests for the solver, website, and SQL generator; Python tests for EDA helpers. |
| `reports\` | FSD report, ER diagram, normalization notes, and rubric. |

## 3. How a website solve works

1. Browser JavaScript builds the 81-cell grid and represents empty cells as periods (`.`).
2. Browser JavaScript checks for duplicate givens in each row, column, and 3×3 box.
3. The browser sends the puzzle to the Node.js backend at `/api/solve`.
4. The backend validates the request and verifies that a selected dataset ID still matches the submitted grid.
5. The shared `solver.js` module tries legal digits recursively. If a choice leads to a dead end, it undoes that choice and increments the backtrack count. A configured timer can stop the search.
6. Node.js saves the solve time, backtracks, result, timeout status, and timestamp to MySQL. Dataset attempts link to the source puzzle; manually entered puzzles link to `custom_puzzles`.
7. JavaScript displays the actual response. The history page requests recent website attempts from the Node.js backend.

Invalid requests are rejected and are not recorded. Valid but unsolved or timed-out attempts are recorded with their outcomes. MySQL credentials remain on the server; browser JavaScript does not connect to MySQL directly.

## 4. Database organization

- `dataset_puzzles` contains source dataset rows: ID, puzzle, solution, clue count, and rating.
- `custom_puzzles` contains grids entered directly on the website.
- `solve_attempts` contains one row per attempt: puzzle reference, time, backtracks, result, origin, and timestamp.

An attempt references exactly one puzzle: either a dataset puzzle or a custom puzzle. Website history filters to `origin = 'website'`, keeping analysis runs separate.

## 5. Phase 2 data flow

1. Python reservoir sampling reads the source CSV and selects a reproducible sample.
2. Python sends the sample to `scripts\solve_batch.js`, which runs the same `solver.js` as the website.
3. Python logs outcomes in MySQL with `origin = 'analysis'` and a run ID.
4. Python reads the run back using `pandas.read_sql`, engineers grid features, analyzes timeouts and outliers, and generates charts, a report, and a presentation.

The notebook creates outputs from measured MySQL results. Until it has completed successfully, there are no Phase 2 findings to quote. The sample and results describe this solver and run; they do not prove causation or apply to all solvers.

## 6. Run locally

Use the detailed commands in `README.md`. In short:

1. Install Node.js 20+ and MySQL 8.0.16+.
2. Obtain the Kaggle CSV and put it in the project folder as `sudoku dataset.csv`.
3. Set local MySQL environment variables in PowerShell, run `schema.sql`, generate `data.sql` with `node scripts\generate_data_sql.js`, import it, and verify the row count.
4. Run `npm install` and `npm start`; open `http://127.0.0.1:5000`.
5. Run `npm test` for JavaScript tests.
6. For EDA only, install `requirements.txt`, run the Python Phase 2 tests, and run the notebook. The EDA environment also needs Node.js on `PATH`.

## 7. Professor's five-mark demonstration rubric

The supplied rubric screenshot is in `reports\assets\professor_rubric.png`. The existing features map to the listed areas:

- **Working functionality:** Enter/load a puzzle, solve it, save the attempt, and open history.
- **Interface and responsiveness:** The grid and layout are styled for different screen sizes.
- **JavaScript interactivity:** The grid accepts input, validates givens, sends requests, and displays results.
- **Navigation:** Links connect the solver and solve-history pages.
- **Error handling and validation:** Invalid grids, missing puzzle IDs, database failures, unsolved puzzles, and timeouts receive explicit messages.

These are implementation features, not proof that the final laptop demo has been tested. Capture genuine application screenshots only after completing the real local MySQL workflow.

## 8. Short viva answers to practice

- **Why Node.js?** It keeps the backend in JavaScript and lets the server access MySQL without exposing database credentials to the browser.
- **Why MySQL?** It is the required DBMS and supports the keys and constraints used in the schema.
- **Why separate puzzle and attempt tables?** A puzzle can be attempted many times, with different measurements for each attempt.
- **What is backtracking?** The solver tries a legal digit, continues recursively, and undoes that choice when it reaches a contradiction.
- **Why use one JavaScript solver?** The website and EDA measure the same implementation rather than subtly different Python and JavaScript algorithms.
- **What are the limitations?** One solver and one seeded sample do not represent every solving method or all possible performance conditions. A timeout also censors the hardest cases and must be reported.

Be ready to explain the solver recursion, Node.js request validation, SQL foreign keys, and how the Python notebook invokes and measures the JavaScript batch solver.
