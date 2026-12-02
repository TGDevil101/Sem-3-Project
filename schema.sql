CREATE DATABASE IF NOT EXISTS sudoku_project
    CHARACTER SET utf8mb4
    COLLATE utf8mb4_0900_ai_ci;

USE sudoku_project;

CREATE TABLE IF NOT EXISTS dataset_puzzles (
    id INT UNSIGNED NOT NULL,
    puzzle CHAR(81) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    solution CHAR(81) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    clues TINYINT UNSIGNED NOT NULL,
    difficulty DECIMAL(8, 4) NOT NULL,
    PRIMARY KEY (id),
    UNIQUE KEY uq_dataset_puzzles_puzzle (puzzle),
    CONSTRAINT chk_dataset_puzzles_puzzle
        CHECK (puzzle REGEXP '^[1-9.]{81}$'),
    CONSTRAINT chk_dataset_puzzles_solution
        CHECK (solution REGEXP '^[1-9]{81}$'),
    CONSTRAINT chk_dataset_puzzles_clues
        CHECK (clues BETWEEN 0 AND 81),
    CONSTRAINT chk_dataset_puzzles_difficulty
        CHECK (difficulty >= 0)
);

CREATE TABLE IF NOT EXISTS custom_puzzles (
    custom_puzzle_id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    puzzle CHAR(81) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    created_at TIMESTAMP(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
    PRIMARY KEY (custom_puzzle_id),
    UNIQUE KEY uq_custom_puzzles_puzzle (puzzle),
    CONSTRAINT chk_custom_puzzles_puzzle
        CHECK (puzzle REGEXP '^[1-9.]{81}$')
);

CREATE TABLE IF NOT EXISTS solve_attempts (
    attempt_id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    dataset_puzzle_id INT UNSIGNED NULL,
    custom_puzzle_id BIGINT UNSIGNED NULL,
    analysis_run_id CHAR(36) CHARACTER SET ascii COLLATE ascii_bin NULL,
    solve_time_ms INT UNSIGNED NOT NULL,
    backtracks BIGINT UNSIGNED NOT NULL,
    solved TINYINT(1) NOT NULL,
    timed_out TINYINT(1) NOT NULL DEFAULT 0,
    origin ENUM('website', 'analysis') NOT NULL DEFAULT 'website',
    created_at TIMESTAMP(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
    PRIMARY KEY (attempt_id),
    KEY ix_solve_attempts_origin_created (origin, created_at),
    KEY ix_solve_attempts_dataset_puzzle (dataset_puzzle_id),
    KEY ix_solve_attempts_custom_puzzle (custom_puzzle_id),
    KEY ix_solve_attempts_analysis_run (analysis_run_id),
    CONSTRAINT fk_solve_attempts_dataset_puzzle
        FOREIGN KEY (dataset_puzzle_id)
        REFERENCES dataset_puzzles (id),
    CONSTRAINT fk_solve_attempts_custom_puzzle
        FOREIGN KEY (custom_puzzle_id)
        REFERENCES custom_puzzles (custom_puzzle_id),
    CONSTRAINT chk_solve_attempts_solved
        CHECK (solved IN (0, 1)),
    CONSTRAINT chk_solve_attempts_timed_out
        CHECK (timed_out IN (0, 1)),
    CONSTRAINT chk_solve_attempts_timeout_not_solved
        CHECK (timed_out = 0 OR solved = 0),
    CONSTRAINT chk_solve_attempts_run_origin
        CHECK (
            (origin = 'analysis' AND analysis_run_id IS NOT NULL)
            OR (origin = 'website' AND analysis_run_id IS NULL)
        ),
    CONSTRAINT chk_solve_attempts_exactly_one_puzzle
        CHECK (
            (dataset_puzzle_id IS NOT NULL AND custom_puzzle_id IS NULL)
            OR (dataset_puzzle_id IS NULL AND custom_puzzle_id IS NOT NULL)
        )
);
