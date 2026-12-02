"""Flask pages and JSON endpoints for the Sudoku solver."""

import logging
import os
import random

import mysql.connector
from flask import Flask, jsonify, render_template, request

from db import get_db_connection
from solver import PuzzleValidationError, solve_puzzle, validate_puzzle


app = Flask(__name__)
app.config["SOLVER_TIMEOUT_SECONDS"] = float(
    os.getenv("SOLVER_TIMEOUT_SECONDS", "5")
)


@app.get("/")
def index():
    return render_template("index.html")


@app.get("/history")
def history_page():
    return render_template("history.html")


@app.get("/api/puzzles/random")
def get_random_puzzle():
    try:
        connection = get_db_connection()
        try:
            cursor = connection.cursor()
            try:
                cursor.execute("SELECT COUNT(*) FROM dataset_puzzles")
                puzzle_count = cursor.fetchone()[0]
                if puzzle_count == 0:
                    return jsonify(error="No demo puzzles are loaded yet."), 404

                offset = random.randrange(puzzle_count)
                cursor.execute(
                    """
                    SELECT id, puzzle, clues, difficulty
                    FROM dataset_puzzles
                    ORDER BY id
                    LIMIT 1
                    OFFSET %s
                    """,
                    (offset,),
                )
                puzzle = cursor.fetchone()
            finally:
                cursor.close()
        finally:
            connection.close()
    except mysql.connector.Error:
        app.logger.exception("Could not load a random dataset puzzle.")
        return jsonify(error="The database is unavailable. Check the MySQL setup."), 503

    return jsonify(
        id=puzzle[0],
        puzzle=puzzle[1],
        clues=puzzle[2],
        difficulty=float(puzzle[3]),
    )


@app.get("/api/puzzles/<int:puzzle_id>")
def get_puzzle(puzzle_id: int):
    try:
        connection = get_db_connection()
        try:
            cursor = connection.cursor(dictionary=True)
            try:
                cursor.execute(
                    "SELECT id, puzzle, clues, difficulty "
                    "FROM dataset_puzzles WHERE id = %s",
                    (puzzle_id,),
                )
                puzzle = cursor.fetchone()
            finally:
                cursor.close()
        finally:
            connection.close()
    except mysql.connector.Error:
        app.logger.exception("Could not load a dataset puzzle.")
        return jsonify(error="The database is unavailable. Check the MySQL setup."), 503

    if puzzle is None:
        return jsonify(error="No dataset puzzle has that ID."), 404

    return jsonify(
        id=puzzle["id"],
        puzzle=puzzle["puzzle"],
        clues=puzzle["clues"],
        difficulty=float(puzzle["difficulty"]),
    )


@app.post("/api/solve")
def solve():
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify(error="Send the puzzle as JSON."), 400

    puzzle = payload.get("puzzle")
    try:
        validate_puzzle(puzzle)
    except PuzzleValidationError as error:
        return jsonify(error=str(error)), 400

    dataset_puzzle_id = payload.get("dataset_puzzle_id")
    if dataset_puzzle_id is not None and (
        isinstance(dataset_puzzle_id, bool)
        or not isinstance(dataset_puzzle_id, int)
        or dataset_puzzle_id < 1
    ):
        return jsonify(error="The dataset puzzle ID must be a positive integer."), 400

    if dataset_puzzle_id is not None:
        try:
            connection = get_db_connection()
            try:
                cursor = connection.cursor()
                try:
                    cursor.execute(
                        "SELECT puzzle FROM dataset_puzzles WHERE id = %s",
                        (dataset_puzzle_id,),
                    )
                    source_row = cursor.fetchone()
                finally:
                    cursor.close()
            finally:
                connection.close()
        except mysql.connector.Error:
            app.logger.exception("Could not verify the selected dataset puzzle.")
            return jsonify(error="The database is unavailable. Check the MySQL setup."), 503

        if source_row is None:
            return jsonify(error="The selected dataset puzzle no longer exists."), 404
        if source_row[0] != puzzle:
            return jsonify(
                error="The grid changed; load it again or clear the selected puzzle ID."
            ), 400

    result = solve_puzzle(puzzle, app.config["SOLVER_TIMEOUT_SECONDS"])

    try:
        connection = get_db_connection()
        try:
            cursor = connection.cursor()
            try:
                if dataset_puzzle_id is None:
                    cursor.execute(
                        """
                        INSERT INTO custom_puzzles (puzzle)
                        VALUES (%s)
                        ON DUPLICATE KEY UPDATE
                            custom_puzzle_id = LAST_INSERT_ID(custom_puzzle_id)
                        """,
                        (puzzle,),
                    )
                    custom_puzzle_id = cursor.lastrowid
                else:
                    custom_puzzle_id = None
                cursor.execute(
                    """
                    INSERT INTO solve_attempts (
                        dataset_puzzle_id, custom_puzzle_id, solve_time_ms,
                        backtracks, solved, timed_out, origin
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, 'website')
                    """,
                    (
                        dataset_puzzle_id,
                        custom_puzzle_id,
                        result.solve_time_ms,
                        result.backtracks,
                        int(result.solved),
                        int(result.timed_out),
                    ),
                )
                attempt_id = cursor.lastrowid
                connection.commit()
            finally:
                cursor.close()
        finally:
            connection.close()
    except mysql.connector.Error:
        app.logger.exception("Could not save the solve attempt.")
        return jsonify(
            error="The result could not be saved. Check the MySQL connection and retry."
        ), 503

    return jsonify(
        attempt_id=attempt_id,
        solved=result.solved,
        solution=result.solution,
        solve_time_ms=result.solve_time_ms,
        backtracks=result.backtracks,
        timed_out=result.timed_out,
    )


@app.get("/api/attempts")
def get_attempts():
    try:
        limit = int(request.args.get("limit", "50"))
    except ValueError:
        return jsonify(error="Limit must be a whole number from 1 to 100."), 400
    if not 1 <= limit <= 100:
        return jsonify(error="Limit must be a whole number from 1 to 100."), 400

    try:
        connection = get_db_connection()
        try:
            cursor = connection.cursor(dictionary=True)
            try:
                cursor.execute(
                    """
                    SELECT a.attempt_id, a.dataset_puzzle_id,
                           COALESCE(d.puzzle, c.puzzle) AS puzzle,
                           a.solve_time_ms, a.backtracks, a.solved,
                           a.timed_out, a.created_at
                    FROM solve_attempts AS a
                    LEFT JOIN dataset_puzzles AS d
                        ON d.id = a.dataset_puzzle_id
                    LEFT JOIN custom_puzzles AS c
                        ON c.custom_puzzle_id = a.custom_puzzle_id
                    WHERE a.origin = 'website'
                    ORDER BY a.created_at DESC, a.attempt_id DESC
                    LIMIT %s
                    """,
                    (limit,),
                )
                attempts = cursor.fetchall()
            finally:
                cursor.close()
        finally:
            connection.close()
    except mysql.connector.Error:
        app.logger.exception("Could not load solve history.")
        return jsonify(error="The database is unavailable. Check the MySQL setup."), 503

    return jsonify(
        attempts=[
            {
                **attempt,
                "created_at": attempt["created_at"].isoformat(sep=" "),
                "solved": bool(attempt["solved"]),
                "timed_out": bool(attempt["timed_out"]),
            }
            for attempt in attempts
        ]
    )


@app.errorhandler(500)
def handle_internal_error(error):
    app.logger.error("Unhandled server error: %s", error)
    return jsonify(error="An unexpected server error occurred."), 500


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    app.run(debug=os.getenv("FLASK_DEBUG", "0") == "1")
