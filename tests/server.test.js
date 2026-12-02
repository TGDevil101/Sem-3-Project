import test from "node:test";
import assert from "node:assert/strict";

import { createAppServer } from "../server.js";

const PUZZLE =
  "53..7....6..195....98....6.8...6...34..8.3..17...2...6.6....28....419..5....8..79";
const SOLUTION =
  "534678912672195348198342567859761423426853791713924856961537284287419635345286179";
const UNSOLVABLE = (() => {
  const cells = [...SOLUTION];
  cells[0] = "1";
  cells[7] = ".";
  cells[18] = ".";
  return cells.join("");
})();

function mockLogger() {
  return { error() {} };
}

async function withServer(pool, callback) {
  const server = createAppServer({ pool, timeoutSeconds: 5, logger: mockLogger() });
  await new Promise((resolve) => server.listen(0, "127.0.0.1", resolve));
  const address = server.address();
  try {
    await callback(`http://127.0.0.1:${address.port}`);
  } finally {
    await new Promise((resolve) => server.close(resolve));
  }
}

test("serves website pages without querying MySQL", async () => {
  const pool = {
    execute() {
      assert.fail("Page requests should not query MySQL.");
    },
  };

  await withServer(pool, async (baseUrl) => {
    const response = await fetch(baseUrl);
    const html = await response.text();
    assert.equal(response.status, 200);
    assert.match(html, /Load a random sample/);

    const historyResponse = await fetch(`${baseUrl}/history`);
    assert.equal(historyResponse.status, 200);
    assert.match(await historyResponse.text(), /Website solve history/);
  });
});

test("rejects malformed solve requests before connecting to MySQL", async () => {
  const pool = {
    async getConnection() {
      assert.fail("Malformed requests should not connect to MySQL.");
    },
  };

  await withServer(pool, async (baseUrl) => {
    const response = await fetch(`${baseUrl}/api/solve`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ puzzle: "bad" }),
    });
    assert.equal(response.status, 400);
    assert.match((await response.json()).error, /81 cells/);
  });
});

test("solves and saves a custom attempt in one database transaction", async () => {
  const statements = [];
  let committed = false;
  const connection = {
    async beginTransaction() {},
    async execute(query) {
      statements.push(query);
      if (query.includes("INSERT INTO custom_puzzles")) {
        return [{ insertId: 12 }];
      }
      if (query.includes("INSERT INTO solve_attempts")) {
        return [{ insertId: 34 }];
      }
      assert.fail("Unexpected SQL statement.");
    },
    async commit() {
      committed = true;
    },
    async rollback() {},
    release() {},
  };
  const pool = { async getConnection() { return connection; } };

  await withServer(pool, async (baseUrl) => {
    const response = await fetch(`${baseUrl}/api/solve`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ puzzle: PUZZLE }),
    });
    const body = await response.json();

    assert.equal(response.status, 200);
    assert.equal(body.attempt_id, 34);
    assert.equal(body.solved, true);
    assert.equal(body.solution, SOLUTION);
    assert.equal(committed, true);
    assert.ok(statements.some((query) => query.includes("INSERT INTO custom_puzzles")));
    assert.ok(statements.some((query) => query.includes("INSERT INTO solve_attempts")));
  });
});

test("reports a database save failure as service unavailable", async () => {
  const pool = {
    async getConnection() {
      throw new Error("database down");
    },
  };

  await withServer(pool, async (baseUrl) => {
    const response = await fetch(`${baseUrl}/api/solve`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ puzzle: PUZZLE }),
    });
    assert.equal(response.status, 503);
    assert.match((await response.json()).error, /could not be saved/i);
  });
});

test("saves a valid puzzle that has no solution", async () => {
  let savedOutcome;
  const connection = {
    async beginTransaction() {},
    async execute(query, parameters) {
      if (query.includes("INSERT INTO custom_puzzles")) return [{ insertId: 12 }];
      if (query.includes("INSERT INTO solve_attempts")) {
        savedOutcome = parameters.slice(4, 6);
        return [{ insertId: 35 }];
      }
      assert.fail("Unexpected SQL statement.");
    },
    async commit() {},
    async rollback() {},
    release() {},
  };
  const pool = { async getConnection() { return connection; } };

  await withServer(pool, async (baseUrl) => {
    const response = await fetch(`${baseUrl}/api/solve`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ puzzle: UNSOLVABLE }),
    });
    const body = await response.json();

    assert.equal(response.status, 200);
    assert.equal(body.solved, false);
    assert.equal(body.timed_out, false);
    assert.deepEqual(savedOutcome, [0, 0]);
  });
});

test("loads a dataset puzzle by ID and at random", async () => {
  const datasetPuzzle = { id: 8, puzzle: PUZZLE, clues: 30, difficulty: "1.25" };
  const pool = {
    async execute(query) {
      if (query.includes("COUNT(*)")) return [[{ puzzle_count: 1 }]];
      if (query.includes("OFFSET")) return [[datasetPuzzle]];
      if (query.includes("WHERE id = ?")) return [[datasetPuzzle]];
      assert.fail("Unexpected SQL query.");
    },
  };

  await withServer(pool, async (baseUrl) => {
    const byId = await fetch(`${baseUrl}/api/puzzles/8`);
    assert.deepEqual(await byId.json(), {
      id: 8,
      puzzle: PUZZLE,
      clues: 30,
      difficulty: 1.25,
    });

    const random = await fetch(`${baseUrl}/api/puzzles/random`);
    assert.equal(random.status, 200);
    assert.equal((await random.json()).puzzle, PUZZLE);
  });
});

test("links dataset attempts to their source and rejects changed grids", async () => {
  let insertedAttempt = false;
  const connection = {
    async beginTransaction() {},
    async execute(query, parameters) {
      if (query.includes("INSERT INTO solve_attempts")) {
        insertedAttempt = true;
        assert.deepEqual(parameters.slice(0, 2), [8, null]);
        return [{ insertId: 44 }];
      }
      assert.fail("A dataset attempt must not create a custom puzzle.");
    },
    async commit() {},
    async rollback() {},
    release() {},
  };
  const pool = {
    async execute() {
      return [[{ puzzle: PUZZLE }]];
    },
    async getConnection() {
      return connection;
    },
  };

  await withServer(pool, async (baseUrl) => {
    const response = await fetch(`${baseUrl}/api/solve`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ puzzle: PUZZLE, dataset_puzzle_id: 8 }),
    });
    assert.equal(response.status, 200);
    assert.equal((await response.json()).attempt_id, 44);
    assert.equal(insertedAttempt, true);

    const changedGrid = await fetch(`${baseUrl}/api/solve`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ puzzle: "." + PUZZLE.slice(1), dataset_puzzle_id: 8 }),
    });
    assert.equal(changedGrid.status, 400);
    assert.equal((await changedGrid.json()).error, "The grid changed; load it again or clear the selected puzzle ID.");
  });
});

test("shows only persisted website attempts and validates history limits", async () => {
  let query = "";
  const pool = {
    async execute(statement, parameters) {
      query = statement;
      assert.deepEqual(parameters, [100]);
      return [[{
        attempt_id: 34,
        dataset_puzzle_id: null,
        puzzle: PUZZLE,
        solve_time_ms: 2,
        backtracks: 0,
        solved: 1,
        timed_out: 0,
        created_at: "2026-12-02 10:00:00",
      }]];
    },
  };

  await withServer(pool, async (baseUrl) => {
    const invalid = await fetch(`${baseUrl}/api/attempts?limit=101`);
    assert.equal(invalid.status, 400);

    const response = await fetch(`${baseUrl}/api/attempts?limit=100`);
    const body = await response.json();
    assert.equal(response.status, 200);
    assert.match(query, /a\.origin = 'website'/);
    assert.equal(body.attempts[0].solved, true);
    assert.equal(body.attempts[0].timed_out, false);
  });
});
