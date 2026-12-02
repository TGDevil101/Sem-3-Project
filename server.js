import { createServer as createHttpServer } from "node:http";
import { readFile } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";
import mysql from "mysql2/promise";

import { PuzzleValidationError, solvePuzzle, validatePuzzle } from "./solver.js";

const ROOT = path.dirname(fileURLToPath(import.meta.url));
const PAGE_FILES = new Map([
  ["/", path.join(ROOT, "templates", "index.html")],
  ["/history", path.join(ROOT, "templates", "history.html")],
  ["/static/style.css", path.join(ROOT, "static", "style.css")],
  ["/static/solver.js", path.join(ROOT, "static", "solver.js")],
  ["/static/history.js", path.join(ROOT, "static", "history.js")],
]);
const CONTENT_TYPES = new Map([
  [".css", "text/css; charset=utf-8"],
  [".html", "text/html; charset=utf-8"],
  [".js", "text/javascript; charset=utf-8"],
]);

class HttpError extends Error {
  constructor(status, message) {
    super(message);
    this.status = status;
  }
}

function jsonResponse(response, status, body) {
  response.writeHead(status, { "Content-Type": "application/json; charset=utf-8" });
  response.end(JSON.stringify(body));
}

function databasePool() {
  const port = Number(process.env.MYSQL_PORT || "3306");
  if (!Number.isInteger(port) || port < 1 || port > 65535) {
    throw new Error("MYSQL_PORT must be a valid TCP port.");
  }
  return mysql.createPool({
    host: process.env.MYSQL_HOST || "127.0.0.1",
    port,
    user: process.env.MYSQL_USER || "root",
    password: process.env.MYSQL_PASSWORD || "",
    database: process.env.MYSQL_DATABASE || "sudoku_project",
    waitForConnections: true,
    connectionLimit: 10,
  });
}

function configuredTimeout() {
  const value = Number(process.env.SOLVER_TIMEOUT_SECONDS || "5");
  if (!Number.isFinite(value) || value < 0) {
    throw new Error("SOLVER_TIMEOUT_SECONDS must be a non-negative number.");
  }
  return value;
}

async function readJson(request) {
  let body = "";
  for await (const chunk of request) {
    body += chunk;
    if (body.length > 16_384) {
      throw new HttpError(413, "The request body is too large.");
    }
  }

  try {
    return JSON.parse(body);
  } catch {
    throw new HttpError(400, "Send the request as JSON.");
  }
}

async function serveFile(response, filePath) {
  try {
    const body = await readFile(filePath);
    response.writeHead(200, {
      "Content-Type": CONTENT_TYPES.get(path.extname(filePath)) || "application/octet-stream",
      "X-Content-Type-Options": "nosniff",
    });
    response.end(body);
  } catch (error) {
    if (error.code === "ENOENT") {
      throw new HttpError(404, "Page not found.");
    }
    throw error;
  }
}

async function queryDatabase(logger, action, errorMessage) {
  try {
    return await action();
  } catch (error) {
    logger.error(errorMessage, error);
    throw new HttpError(503, "The database is unavailable. Check the MySQL setup.");
  }
}

async function handleRandomPuzzle(pool, logger, response) {
  const [countRows] = await queryDatabase(
    logger,
    () => pool.execute("SELECT COUNT(*) AS puzzle_count FROM dataset_puzzles"),
    "Could not load a random dataset puzzle."
  );
  const puzzleCount = Number(countRows[0].puzzle_count);
  if (puzzleCount === 0) {
    throw new HttpError(404, "No demo puzzles are loaded yet.");
  }

  const offset = Math.floor(Math.random() * puzzleCount);
  const [rows] = await queryDatabase(
    logger,
    () => pool.execute(
      "SELECT id, puzzle, clues, difficulty FROM dataset_puzzles ORDER BY id LIMIT 1 OFFSET ?",
      [offset]
    ),
    "Could not load a random dataset puzzle."
  );
  const puzzle = rows[0];
  jsonResponse(response, 200, {
    id: puzzle.id,
    puzzle: puzzle.puzzle,
    clues: puzzle.clues,
    difficulty: Number(puzzle.difficulty),
  });
}

async function handleGetPuzzle(pool, logger, response, puzzleId) {
  const [rows] = await queryDatabase(
    logger,
    () => pool.execute(
      "SELECT id, puzzle, clues, difficulty FROM dataset_puzzles WHERE id = ?",
      [puzzleId]
    ),
    "Could not load a dataset puzzle."
  );
  const puzzle = rows[0];
  if (!puzzle) throw new HttpError(404, "No dataset puzzle has that ID.");

  jsonResponse(response, 200, {
    id: puzzle.id,
    puzzle: puzzle.puzzle,
    clues: puzzle.clues,
    difficulty: Number(puzzle.difficulty),
  });
}

async function handleSolve(pool, logger, timeoutSeconds, request, response) {
  const payload = await readJson(request);
  if (!payload || typeof payload !== "object" || Array.isArray(payload)) {
    throw new HttpError(400, "Send the puzzle as JSON.");
  }

  const { puzzle, dataset_puzzle_id: datasetPuzzleId } = payload;
  try {
    validatePuzzle(puzzle);
  } catch (error) {
    if (error instanceof PuzzleValidationError) {
      throw new HttpError(400, error.message);
    }
    throw error;
  }

  if (
    datasetPuzzleId !== undefined &&
    datasetPuzzleId !== null &&
    (!Number.isSafeInteger(datasetPuzzleId) || datasetPuzzleId < 1)
  ) {
    throw new HttpError(400, "The dataset puzzle ID must be a positive integer.");
  }

  if (datasetPuzzleId !== undefined && datasetPuzzleId !== null) {
    const [sourceRows] = await queryDatabase(
      logger,
      () => pool.execute("SELECT puzzle FROM dataset_puzzles WHERE id = ?", [datasetPuzzleId]),
      "Could not verify the selected dataset puzzle."
    );
    if (!sourceRows[0]) {
      throw new HttpError(404, "The selected dataset puzzle no longer exists.");
    }
    if (sourceRows[0].puzzle !== puzzle) {
      throw new HttpError(400, "The grid changed; load it again or clear the selected puzzle ID.");
    }
  }

  const result = solvePuzzle(puzzle, timeoutSeconds);
  let connection;
  let attemptId;
  try {
    connection = await pool.getConnection();
    await connection.beginTransaction();
    let customPuzzleId = null;
    if (datasetPuzzleId === undefined || datasetPuzzleId === null) {
      const [customResult] = await connection.execute(
        `INSERT INTO custom_puzzles (puzzle)
         VALUES (?)
         ON DUPLICATE KEY UPDATE
           custom_puzzle_id = LAST_INSERT_ID(custom_puzzle_id)`,
        [puzzle]
      );
      customPuzzleId = customResult.insertId;
    }

    const [attemptResult] = await connection.execute(
      `INSERT INTO solve_attempts (
         dataset_puzzle_id, custom_puzzle_id, solve_time_ms,
         backtracks, solved, timed_out, origin
       )
       VALUES (?, ?, ?, ?, ?, ?, 'website')`,
      [
        datasetPuzzleId ?? null,
        customPuzzleId,
        result.solve_time_ms,
        result.backtracks,
        Number(result.solved),
        Number(result.timed_out),
      ]
    );
    attemptId = attemptResult.insertId;
    await connection.commit();
  } catch (error) {
    if (connection) {
      try {
        await connection.rollback();
      } catch (rollbackError) {
        logger.error("Could not roll back a failed solve attempt.", rollbackError);
      }
    }
    logger.error("Could not save the solve attempt.", error);
    throw new HttpError(
      503,
      "The result could not be saved. Check the MySQL connection and retry."
    );
  } finally {
    if (connection) connection.release();
  }

  jsonResponse(response, 200, { attempt_id: attemptId, ...result });
}

async function handleAttempts(pool, logger, response, url) {
  const requestedLimit = url.searchParams.get("limit");
  const rawLimit = requestedLimit === null ? "50" : requestedLimit;
  if (!/^\d+$/.test(rawLimit)) {
    throw new HttpError(400, "Limit must be a whole number from 1 to 100.");
  }
  const limit = Number(rawLimit);
  if (!Number.isSafeInteger(limit) || limit < 1 || limit > 100) {
    throw new HttpError(400, "Limit must be a whole number from 1 to 100.");
  }

  const [rows] = await queryDatabase(
    logger,
    () => pool.execute(
      `SELECT a.attempt_id, a.dataset_puzzle_id,
              COALESCE(d.puzzle, c.puzzle) AS puzzle,
              a.solve_time_ms, a.backtracks, a.solved, a.timed_out,
              DATE_FORMAT(a.created_at, '%Y-%m-%d %H:%i:%s') AS created_at
       FROM solve_attempts AS a
       LEFT JOIN dataset_puzzles AS d ON d.id = a.dataset_puzzle_id
       LEFT JOIN custom_puzzles AS c ON c.custom_puzzle_id = a.custom_puzzle_id
       WHERE a.origin = 'website'
       ORDER BY a.created_at DESC, a.attempt_id DESC
       LIMIT ?`,
      [limit]
    ),
    "Could not load solve history."
  );
  jsonResponse(response, 200, {
    attempts: rows.map((attempt) => ({
      ...attempt,
      solved: Number(attempt.solved) !== 0,
      timed_out: Number(attempt.timed_out) !== 0,
    })),
  });
}

export function createAppServer({
  pool = databasePool(),
  timeoutSeconds = configuredTimeout(),
  logger = console,
} = {}) {
  const server = createHttpServer(async (request, response) => {
    try {
      const url = new URL(request.url, "http://localhost");
      if (request.method === "GET" && PAGE_FILES.has(url.pathname)) {
        await serveFile(response, PAGE_FILES.get(url.pathname));
        return;
      }
      if (request.method === "GET" && url.pathname === "/api/puzzles/random") {
        await handleRandomPuzzle(pool, logger, response);
        return;
      }
      const puzzleMatch = url.pathname.match(/^\/api\/puzzles\/(\d+)$/);
      if (request.method === "GET" && puzzleMatch) {
        const puzzleId = Number(puzzleMatch[1]);
        if (!Number.isSafeInteger(puzzleId) || puzzleId < 1) {
          throw new HttpError(404, "No dataset puzzle has that ID.");
        }
        await handleGetPuzzle(pool, logger, response, puzzleId);
        return;
      }
      if (request.method === "POST" && url.pathname === "/api/solve") {
        await handleSolve(pool, logger, timeoutSeconds, request, response);
        return;
      }
      if (request.method === "GET" && url.pathname === "/api/attempts") {
        await handleAttempts(pool, logger, response, url);
        return;
      }
      throw new HttpError(404, "Not found.");
    } catch (error) {
      if (error instanceof HttpError) {
        jsonResponse(response, error.status, { error: error.message });
        return;
      }
      logger.error("Unhandled request error.", error);
      jsonResponse(response, 500, { error: "An unexpected server error occurred." });
    }
  });
  server.on("close", () => {
    if (typeof pool.end === "function") {
      pool.end().catch((error) => logger.error("Could not close the MySQL pool.", error));
    }
  });
  return server;
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const server = createAppServer();
  const port = Number(process.env.PORT || "5000");
  if (!Number.isInteger(port) || port < 1 || port > 65535) {
    throw new Error("PORT must be a valid TCP port.");
  }
  server.listen(port, process.env.HOST || "127.0.0.1", () => {
    console.log(`Sudoku app listening at http://${process.env.HOST || "127.0.0.1"}:${port}`);
  });
}
