import unittest
from unittest.mock import patch

import app as sudoku_app
import mysql.connector


PUZZLE = "53..7....6..195....98....6.8...6...34..8.3..17...2...6.6....28....419..5....8..79"


class FakeCursor:
    def __init__(self):
        self.statements = []
        self.lastrowid = 0
        self.row = None

    def execute(self, query, parameters=None):
        self.statements.append((query, parameters))
        if "INSERT INTO custom_puzzles" in query:
            self.lastrowid = 12
        elif "INSERT INTO solve_attempts" in query:
            self.lastrowid = 34
        elif "SELECT COUNT(*) FROM dataset_puzzles" in query:
            self.row = (3,)
        elif "OFFSET %s" in query:
            self.row = (2, PUZZLE, 30, 1.0)

    def fetchone(self):
        return self.row

    def close(self):
        pass


class FakeConnection:
    def __init__(self):
        self.fake_cursor = FakeCursor()
        self.committed = False
        self.closed = False

    def cursor(self, dictionary=False):
        return self.fake_cursor

    def commit(self):
        self.committed = True

    def close(self):
        self.closed = True


class AppTests(unittest.TestCase):
    def setUp(self):
        sudoku_app.app.config.update(TESTING=True, SOLVER_TIMEOUT_SECONDS=5)
        self.client = sudoku_app.app.test_client()

    def test_malformed_request_is_rejected_without_database_write(self):
        with patch.object(sudoku_app, "get_db_connection") as connect:
            response = self.client.post("/api/solve", json={"puzzle": "bad"})

        self.assertEqual(response.status_code, 400)
        connect.assert_not_called()

    def test_valid_custom_attempt_is_saved(self):
        connection = FakeConnection()
        with patch.object(sudoku_app, "get_db_connection", return_value=connection):
            response = self.client.post("/api/solve", json={"puzzle": PUZZLE})

        body = response.get_json()
        self.assertEqual(response.status_code, 200)
        self.assertTrue(body["solved"])
        self.assertEqual(body["attempt_id"], 34)
        self.assertTrue(connection.committed)
        self.assertTrue(connection.closed)
        self.assertTrue(any("INSERT INTO custom_puzzles" in query for query, _ in connection.fake_cursor.statements))
        self.assertTrue(any("INSERT INTO solve_attempts" in query for query, _ in connection.fake_cursor.statements))

    def test_database_failure_is_returned_as_service_unavailable(self):
        with patch.object(
            sudoku_app,
            "get_db_connection",
            side_effect=mysql.connector.Error("not connected"),
        ):
            response = self.client.post("/api/solve", json={"puzzle": PUZZLE})

        self.assertEqual(response.status_code, 503)
        self.assertIn("could not be saved", response.get_json()["error"].lower())

    def test_solver_and_history_pages_render_without_database_queries(self):
        with patch.object(sudoku_app, "get_db_connection") as connect:
            solver_page = self.client.get("/")
            history_page = self.client.get("/history")

        self.assertEqual(solver_page.status_code, 200)
        self.assertIn(b"Load a random sample", solver_page.data)
        self.assertEqual(history_page.status_code, 200)
        self.assertIn(b"Website solve history", history_page.data)
        connect.assert_not_called()

    def test_random_sample_endpoint_returns_a_database_puzzle(self):
        connection = FakeConnection()
        with patch.object(sudoku_app, "get_db_connection", return_value=connection):
            response = self.client.get("/api/puzzles/random")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["id"], 2)
        self.assertEqual(response.get_json()["puzzle"], PUZZLE)
        self.assertTrue(connection.closed)


if __name__ == "__main__":
    unittest.main()
