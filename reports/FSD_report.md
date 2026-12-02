# Sudoku Solver Website — FSD Report

## Title

Sudoku Solver and Attempt History

## Problem statement

Solving a Sudoku puzzle manually can take time, and it is difficult to compare attempts consistently. This project provides an interactive web page to enter or load a puzzle, solve it, and save the attempt details in MySQL.

## Introduction

The website is part of a three-subject student project. Flask handles requests and runs a readable backtracking solver. The browser provides the interactive 9×9 grid, while MySQL stores the source puzzles and solve-attempt history.

## Technologies used

- HTML, CSS, and JavaScript for the responsive website and interactive grid
- Python 3 and Flask for page routes and JSON endpoints
- MySQL for puzzle data and solve-attempt records

## Features

- Enter a puzzle in a 9×9 grid or load a source puzzle by dataset ID.
- Validate the grid and show clear messages for invalid input, timeouts, and puzzles without a solution.
- Solve with recursive backtracking; report solve time and backtracks.
- Save valid solve requests and display recent website attempts from MySQL.
- Keep analysis-batch records separate from interactive website history.

## Professor's project demonstration rubric

The supplied assessment criteria are included below. The website addresses the listed areas through the interactive grid and database flow, responsive styling, JavaScript requests and result handling, navigation between pages, and server/browser validation.

![Professor's project demonstration rubric](assets/professor_rubric.png)

## Screenshots

Add genuine application screenshots after MySQL is installed, the complete dataset has been imported, and the website has been exercised:

1. Solver page with a loaded puzzle: `screenshots/solver-loaded.png`
2. Solved puzzle with measured solve details: `screenshots/solver-result.png`
3. History page showing a database-backed attempt: `screenshots/solve-history.png`

Do not create example values or label a mock response as a live database result.

## Implementation explanation

The Flask app serves the solver and history pages. The solver page builds the grid with JavaScript and sends a valid 81-cell puzzle to `/api/solve`. Flask checks for duplicate givens, runs the shared Python solver with a five-second timeout, and inserts the outcome into `solve_attempts`. A dataset puzzle is linked by its source ID; a manually entered grid is stored in `custom_puzzles`. The history endpoint joins these puzzle relations and returns only `origin = 'website'` attempts.

The full API and table definitions are in `app.py`, `solver.py`, `db.py`, and `schema.sql`.

## Conclusion

The site connects interactive JavaScript to a Flask back end and a normalized MySQL database. The final screenshots and measured sample values should be added only after the MySQL import and end-to-end flows have been verified.
