# Sudoku Solver Project

This is a local student project for FSD, DBMS, and EDA. It uses plain HTML, CSS, and JavaScript, Python Flask, and MySQL. The same readable backtracking solver is used by the website and the Phase 2 analysis.

## What is included

- Interactive 9x9 Sudoku website and a database-backed solve history.
- MySQL schema, ER diagram, normalization notes, and complete-dataset SQL generator.
- Phase 1 and Phase 2 notebooks and tests.
- A step-by-step viva and local setup guide in [explanation.md](explanation.md).

## Run on the demo laptop

The demo laptop needs Windows, Python 3.10 or later, and MySQL 8.0.16 or later. MySQL Workbench is optional. The `CHECK` constraints in the schema are enforced in MySQL 8.0.16 and later.

### 1. Get the project and source CSV

After the owner pushes the project, clone the public repository:

```powershell
git clone https://github.com/TGDevil101/Sem-3-Project.git
Set-Location Sem-3-Project
```

Download the CC0 dataset from the [Kaggle dataset page](https://www.kaggle.com/datasets/radcliffe/3-million-sudoku-puzzles-with-ratings) and place its CSV in this folder as `sudoku dataset.csv`. The CSV and generated SQL are intentionally excluded from Git because they are large. Each teammate should obtain the source themselves.

### 2. Install Python dependencies

From this folder, run:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

### 3. Configure local MySQL

Set connection values in the PowerShell window you will use to run the app and notebook. Replace the example password with the password for your local MySQL account:

```powershell
$env:MYSQL_HOST = "127.0.0.1"
$env:MYSQL_PORT = "3306"
$env:MYSQL_USER = "root"
$env:MYSQL_PASSWORD = "your-local-password"
$env:MYSQL_DATABASE = "sudoku_project"
```

These settings are for that PowerShell window only. Never put a real password in a committed file.

### 4. Create and load the database

Run the schema first. Use MySQL Workbench to open and execute `schema.sql`, or use the MySQL command-line client from PowerShell:

```powershell
cmd.exe /c "mysql -u root -p < schema.sql"
```

Generate the complete dataset insert file from the downloaded CSV:

```powershell
python scripts\generate_data_sql.py --input "sudoku dataset.csv" --output data.sql --batch-size 500
```

Import `data.sql` after `schema.sql`:

```powershell
cmd.exe /c "mysql -u root -p < data.sql"
```

The source contains 3,000,000 rows. The CSV is about 511 MiB and the generated SQL is about 543 MiB. Allow enough disk space and time for generation and import. Verify the import in MySQL:

```sql
SELECT COUNT(*) FROM dataset_puzzles;
```

The expected count is 3,000,000. Do not claim the full import succeeded until the query returns that result on the demo laptop.

### 5. Start the website

With the virtual environment active and MySQL running:

```powershell
python app.py
```

Open [http://127.0.0.1:5000](http://127.0.0.1:5000). Enter a puzzle, load a puzzle by its dataset ID or use the random-puzzle button, and press **Solve**. Use **Solve history** to see saved website attempts.

Optional local settings:

```powershell
$env:SOLVER_TIMEOUT_SECONDS = "5"
$env:FLASK_DEBUG = "1"
```

Keep Flask debug mode off unless you are developing locally.

### 6. Run tests and the Phase 2 notebook

Run the automated tests:

```powershell
python -m unittest discover -s tests -v
```

Open `notebooks\sudoku_eda_phase2.ipynb` in VS Code or Jupyter and run it from top to bottom. It draws a reproducible 1,000-row sample from the full CSV, runs the shared solver, logs the results to MySQL, reads the run back using `pandas.read_sql`, and generates analysis outputs from the observed data. Generated charts, reports, and presentation are not real until the notebook has been run successfully against MySQL.

## Coursework references

- FSD: `reports\FSD_report.md`
- DBMS: `schema.sql`, `reports\ERD.svg`, and `reports\database_normalization.md`
- EDA: `sudoku_eda_phase1.ipynb`, `notebooks\sudoku_eda_phase2.ipynb`, and `phase2.py`
- Viva guide: `explanation.md`

## Sharing the project

The public repository is [TGDevil101/Sem-3-Project](https://github.com/TGDevil101/Sem-3-Project). It contains source and coursework documents only. The `.gitignore` keeps the Kaggle CSV, generated full SQL, local environment, and secrets out of Git. Both data files are larger than GitHub's 100 MiB regular-file limit. Do not run Git commands from the parent `E:\Angad\Code` folder; work from this project folder so unrelated files are not included.

After reviewing the staged files and making the local commit, publish it with:

```powershell
git push -u origin main
```

Only run that command from this project folder after confirming `git remote -v` points to the repository above. GitHub may ask you to authenticate.
