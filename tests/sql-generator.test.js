import test from "node:test";
import assert from "node:assert/strict";
import { mkdtemp, readFile, rm, writeFile } from "node:fs/promises";
import os from "node:os";
import path from "node:path";

import { generate } from "../scripts/generate_data_sql.js";

const SOLUTION =
  "534678912672195348198342567859761423426853791713924856961537284287419635345286179";

async function withTemporaryDirectory(callback) {
  const directory = await mkdtemp(path.join(os.tmpdir(), "sudoku-import-"));
  try {
    await callback(directory);
  } finally {
    await rm(directory, { recursive: true, force: true });
  }
}

function csvRow(id, puzzle, solution, clues, difficulty) {
  return `${id},${puzzle},${solution},${clues},${difficulty}`;
}

test("writes all CSV rows in bounded INSERT statements", async () => {
  await withTemporaryDirectory(async (directory) => {
    const inputPath = path.join(directory, "input.csv");
    const outputPath = path.join(directory, "data.sql");
    const csv = [
      "id,puzzle,solution,clues,difficulty",
      csvRow(1, ".".repeat(81), "1".repeat(81), 0, "0.0"),
      csvRow(2, ".".repeat(80) + "1", "2".repeat(81), 1, "1.25"),
    ].join("\n");
    await writeFile(inputPath, csv);

    const count = await generate({ inputPath, outputPath, batchSize: 1 });
    const sql = await readFile(outputPath, "ascii");

    assert.equal(count, 2);
    assert.equal(sql.match(/INSERT INTO dataset_puzzles/g).length, 2);
    assert.ok(sql.includes(`(1, '${".".repeat(81)}', '${"1".repeat(81)}', 0, 0.0);`));
    assert.ok(sql.includes(`(2, '${".".repeat(80)}1', '${"2".repeat(81)}', 1, 1.25);`));
  });
});

test("seeded sample is repeatable and contains only source IDs", async () => {
  await withTemporaryDirectory(async (directory) => {
    const inputPath = path.join(directory, "input.csv");
    const headers = "id,puzzle,solution,clues,difficulty";
    const rows = Array.from({ length: 10 }, (_, index) => {
      const position = index;
      const puzzle = ".".repeat(position) + SOLUTION[position] + ".".repeat(80 - position);
      return csvRow(index + 1, puzzle, SOLUTION, 1, "1.0");
    });
    await writeFile(inputPath, [headers, ...rows].join("\n"));

    const firstPath = path.join(directory, "first.sql");
    const secondPath = path.join(directory, "second.sql");
    await generate({ inputPath, outputPath: firstPath, batchSize: 2, sampleSize: 4, seed: 7 });
    await generate({ inputPath, outputPath: secondPath, batchSize: 2, sampleSize: 4, seed: 7 });
    const firstSql = await readFile(firstPath, "ascii");
    const secondSql = await readFile(secondPath, "ascii");
    const ids = [...firstSql.matchAll(/\((\d+), '\./g)].map((match) => Number(match[1]));

    assert.equal(firstSql, secondSql);
    assert.equal(ids.length, 4);
    assert.ok(ids.every((id) => id >= 1 && id <= 10));
  });
});

test("rejects invalid clue counts without replacing an existing output", async () => {
  await withTemporaryDirectory(async (directory) => {
    const inputPath = path.join(directory, "input.csv");
    const outputPath = path.join(directory, "data.sql");
    await writeFile(
      inputPath,
      ["id,puzzle,solution,clues,difficulty", csvRow(1, ".".repeat(81), "1".repeat(81), 1, "1.0")].join("\n")
    );
    await writeFile(outputPath, "existing");

    await assert.rejects(
      generate({ inputPath, outputPath, batchSize: 10 }),
      /Clue count mismatch/
    );
    assert.equal(await readFile(outputPath, "utf8"), "existing");
  });
});
