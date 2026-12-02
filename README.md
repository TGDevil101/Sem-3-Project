# Sudoku Solver Project

This local student project covers FSD, DBMS, and EDA. The website and its back end use JavaScript: HTML/CSS/JavaScript for the interface and a small Node.js server for MySQL access. The same JavaScript solver runs the website and the Phase 2 analysis. Python is used only for EDA.

## What is included

- Interactive 9×9 Sudoku website with dataset loading, solve-attempt history, and MySQL persistence.
- Node.js backend and native JavaScript backtracking solver.
- MySQL schema, ER diagram, normalization notes, and JavaScript CSV-to-SQL generator.
- Python Phase 1 and Phase 2 EDA notebooks, analysis helpers, and tests.
- Step-by-step viva and local setup guide in [explanation.md](explanation.md).

## Requirements

- Windows
- Node.js 20 or later
- MySQL 8.0.16 or later
- Python 3.10 or later only when running the EDA notebooks

## Set up the database

Clone the repository and download the CC0 dataset from the [Kaggle dataset page](https://www.kaggle.com/datasets/radcliffe/3-million-sudoku-puzzles-with-ratings) as `sudoku dataset.csv` in the project folder. The source CSV and generated SQL are excluded from Git because of their size.

Set local MySQL connection values in the PowerShell window you will use:

```powershell
$env:MYSQL_HOST = "127.0.0.1"
$env:MYSQL_PORT = "3306"
$env:MYSQL_USER = "root"
$env:MYSQL_PASSWORD = "your-local-password"
$env:MYSQL_DATABASE = "sudoku_project"
```

Never put a real password in a committed file. Run the schema using MySQL Workbench or the command-line client:

```powershell
cmd.exe /c "mysql -u root -p < schema.sql"
```

Install the JavaScript dependencies and generate/import the dataset:

```powershell
npm install
node scripts\generate_data_sql.js --input "sudoku dataset.csv" --output data.sql --batch-size 500
cmd.exe /c "mysql -u root -p < data.sql"
```

The source contains 3,000,000 rows; the CSV is about 511 MiB and generated SQL about 543 MiB. Allow enough disk space and time. Verify the import in MySQL with `SELECT COUNT(*) FROM dataset_puzzles;`; do not claim the full import succeeded until it returns 3,000,000.

## Run the website

Start the app from the project folder:

```powershell
npm start
```

Open [http://127.0.0.1:5000](http://127.0.0.1:5000). Enter a puzzle, load a dataset puzzle by ID or at random, and solve it. Valid attempts are stored in MySQL and shown on **Solve history**. The Node.js server serves the website, runs the JavaScript solver, and keeps database credentials out of the browser.

Optional local settings:

```powershell
$env:PORT = "5000"
$env:HOST = "127.0.0.1"
$env:SOLVER_TIMEOUT_SECONDS = "5"
```

## Tests and EDA

Run the JavaScript tests:

```powershell
npm test
```

For EDA only, install Python dependencies:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m unittest discover -s tests -p "test_phase2.py" -v
```

The EDA workflow needs Node.js on `PATH`, MySQL, and the imported dataset. Open `notebooks\sudoku_eda_phase2.ipynb` in VS Code or Jupyter and run it top to bottom. It draws a reproducible 1,000-row sample from the full CSV, invokes the shared JavaScript solver through a Node batch runner, logs results to MySQL, and generates analysis outputs from the observed data. Reports and charts are not real until the notebook completes successfully.

## Coursework references

- FSD: `reports\FSD_report.md`
- DBMS: `schema.sql`, `reports\ERD.svg`, and `reports\database_normalization.md`
- EDA: `sudoku_eda_phase1.ipynb`, `notebooks\sudoku_eda_phase2.ipynb`, and `phase2.py`
- Viva guide: `explanation.md`
