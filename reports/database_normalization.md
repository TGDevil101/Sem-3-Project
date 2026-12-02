# Database Design and Normalization

## Relations and keys

The design uses three relations so a solve attempt points to exactly one stored puzzle instead of copying the puzzle text into every attempt row.

### `dataset_puzzles`

Attributes: `id`, `puzzle`, `solution`, `clues`, `difficulty`.

- Candidate keys: `{id}` and `{puzzle}`. The source ID is the primary key; `puzzle` is an alternate key enforced with `UNIQUE`. The Phase 1 notebook reported zero duplicate puzzles over the 3,000,000 rows.
- Functional dependencies:
  - `id -> puzzle, solution, clues, difficulty`
  - `puzzle -> id, solution, clues, difficulty`

### `custom_puzzles`

Attributes: `custom_puzzle_id`, `puzzle`, `created_at`.

- Candidate keys: `{custom_puzzle_id}` and `{puzzle}`. The puzzle grid is unique so repeated attempts on one custom grid can refer to the same row.
- Functional dependencies:
  - `custom_puzzle_id -> puzzle, created_at`
  - `puzzle -> custom_puzzle_id, created_at` for the stored unique grid.

### `solve_attempts`

Attributes: `attempt_id`, `dataset_puzzle_id`, `custom_puzzle_id`, `analysis_run_id`, `solve_time_ms`, `backtracks`, `solved`, `timed_out`, `origin`, `created_at`.

- Candidate key: `{attempt_id}`.
- Functional dependency: `attempt_id -> dataset_puzzle_id, custom_puzzle_id, analysis_run_id, solve_time_ms, backtracks, solved, timed_out, origin, created_at`.
- Exactly one of `dataset_puzzle_id` and `custom_puzzle_id` is present. The puzzle text for an attempt is obtained through that foreign key. This avoids copying the grid into every attempt and keeps puzzle content in its puzzle relation.
- `dataset_puzzle_id` and `analysis_run_id` are not keys: many attempts can refer to one puzzle or one analysis run.

## Normalization, step by step

### 1NF

Each column stores one value of its declared type. A puzzle grid is stored as one validated 81-character string because the application passes and solves the whole grid as one value; it is not stored as a list of cells or repeating SQL columns. If a future assignment needs queries on individual cells, a separate cell relation would be a different requirement.

### 2NF

Each relation's candidate keys are single-column keys, so there cannot be a partial dependency on part of a composite key. No 2NF decomposition is needed.

### 3NF

In each relation, every non-trivial functional dependency has a candidate key as its determinant. Non-key facts are kept in the relation for the entity they describe: source ratings and solutions stay with dataset puzzles, while timing and outcome stay with attempts. No transitive dependency between non-key attributes is identified, so no additional 3NF decomposition is needed.

### BCNF

For the listed dependencies, every determinant is a candidate key. The relations therefore satisfy BCNF under these stated uniqueness assumptions. In particular, attempt metrics are not stored in `dataset_puzzles`, since multiple attempts for the same source puzzle can have different runtimes and backtrack counts.

## Relationships, cardinality, and participation

- One dataset puzzle may have zero or many solve attempts. Each attempt references zero or one dataset puzzle.
- One custom puzzle may have zero or many solve attempts. Each attempt references zero or one custom puzzle.
- A `CHECK` constraint requires each attempt to reference exactly one of those puzzle relations. A custom user-entered grid has no dataset ID; an imported or loaded dataset grid uses its source ID.
- Puzzle participation is partial because a puzzle may never be attempted. Attempt participation is total across the two puzzle relationships because exactly one puzzle foreign key must be present.

See [`ERD.svg`](ERD.svg) for the visual relationship diagram and `schema.sql` for the implemented constraints.

## Constraints in `schema.sql`

- Primary keys: source puzzle ID, custom puzzle ID, and attempt ID.
- Foreign keys: attempt to either a source or custom puzzle.
- `NOT NULL`: required source values, grid values, attempt measurements, outcomes, and origin.
- `UNIQUE`: source grid and custom grid.
- `CHECK`: grid format, clue range, non-negative rating, Boolean values, timeout outcome, origin/run ID relationship, and exactly one puzzle foreign key.
- `DEFAULT`: attempt origin, timeout flag, and creation timestamp.

`CHECK` constraints require MySQL 8.0.16 or later to be enforced.

## Example live queries

```sql
-- Confirm the complete source import.
SELECT COUNT(*) AS puzzle_count FROM dataset_puzzles;

-- Count website outcomes without mixing in analysis runs.
SELECT solved, timed_out, COUNT(*) AS attempts
FROM solve_attempts
WHERE origin = 'website'
GROUP BY solved, timed_out;

-- Compare dataset ratings with the mean recorded analysis runtime.
SELECT d.difficulty,
       COUNT(*) AS sample_size,
       AVG(a.solve_time_ms) AS mean_solve_time_ms,
       AVG(a.backtracks) AS mean_backtracks
FROM solve_attempts AS a
JOIN dataset_puzzles AS d ON d.id = a.dataset_puzzle_id
WHERE a.origin = 'analysis'
  AND a.timed_out = 0
  AND a.solved = 1
GROUP BY d.difficulty
ORDER BY d.difficulty;

-- Find the ten most recent website attempts and their puzzle grids.
SELECT a.attempt_id, a.created_at, a.solved, a.timed_out,
       a.solve_time_ms, a.backtracks,
       COALESCE(d.puzzle, c.puzzle) AS puzzle
FROM solve_attempts AS a
LEFT JOIN dataset_puzzles AS d ON d.id = a.dataset_puzzle_id
LEFT JOIN custom_puzzles AS c ON c.custom_puzzle_id = a.custom_puzzle_id
WHERE a.origin = 'website'
ORDER BY a.created_at DESC, a.attempt_id DESC
LIMIT 10;
```
