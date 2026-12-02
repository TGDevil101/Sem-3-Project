import { createReadStream } from "node:fs";
import { mkdir, open, rename, rm } from "node:fs/promises";
import path from "node:path";
import { randomUUID } from "node:crypto";
import { fileURLToPath } from "node:url";
import { parse } from "csv-parse";

const EXPECTED_COLUMNS = ["id", "puzzle", "solution", "clues", "difficulty"];

function makeRandom(seed) {
  let state = seed >>> 0;
  return () => {
    state = (state + 0x6d2b79f5) >>> 0;
    let value = state;
    value = Math.imul(value ^ (value >>> 15), value | 1);
    value ^= value + Math.imul(value ^ (value >>> 7), value | 61);
    return ((value ^ (value >>> 14)) >>> 0) / 4_294_967_296;
  };
}

async function* readRows(inputPath) {
  const parser = createReadStream(inputPath).pipe(
    parse({ bom: true, skip_empty_lines: true })
  );
  let headers = null;
  let rowNumber = 0;

  for await (const record of parser) {
    if (headers === null) {
      headers = record;
      if (
        headers.length !== EXPECTED_COLUMNS.length ||
        new Set(headers).size !== EXPECTED_COLUMNS.length ||
        EXPECTED_COLUMNS.some((column) => !headers.includes(column))
      ) {
        throw new Error(
          "CSV must have exactly these columns: id, puzzle, solution, clues, difficulty."
        );
      }
      continue;
    }

    rowNumber += 1;
    yield {
      values: Object.fromEntries(headers.map((header, index) => [header, record[index]])),
      rowNumber,
    };
  }

  if (headers === null) {
    throw new Error("CSV must have exactly these columns: id, puzzle, solution, clues, difficulty.");
  }
}

function sqlText(value) {
  return "'" + value.replaceAll("\\", "\\\\").replaceAll("'", "''") + "'";
}

function parseInteger(value, label, location) {
  const normalized = value.trim();
  if (!/^[+-]?\d+$/.test(normalized)) {
    throw new Error(`Invalid numeric value on ${location}.`);
  }
  const number = Number(normalized);
  if (!Number.isSafeInteger(number)) {
    throw new Error(`Invalid numeric value on ${location}.`);
  }
  if (label === "Puzzle ID" && number < 1) {
    throw new Error(`Puzzle ID must be positive on ${location}.`);
  }
  if (label === "Clue count" && (number < 0 || number > 81)) {
    throw new Error(`Clue count is out of range on ${location}.`);
  }
  return number;
}

function parseDifficulty(value, location) {
  const normalized = value.trim();
  if (!/^\+?\d+(?:\.\d+)?$/.test(normalized)) {
    throw new Error(`Out-of-range value on ${location}.`);
  }
  const [whole, fraction = ""] = normalized.replace(/^\+/, "").split(".");
  if (fraction.replace(/0+$/, "").length > 4 || !Number.isFinite(Number(normalized))) {
    throw new Error(`Out-of-range value on ${location}.`);
  }
  return `${BigInt(whole)}${fraction ? `.${fraction}` : ""}`;
}

function formatRow(values, location) {
  const puzzle = values.puzzle;
  const solution = values.solution;
  if (!/^[1-9.]{81}$/.test(puzzle)) {
    throw new Error(`Invalid puzzle string on ${location}.`);
  }
  if (!/^[1-9]{81}$/.test(solution)) {
    throw new Error(`Invalid solution string on ${location}.`);
  }

  const puzzleId = parseInteger(values.id, "Puzzle ID", location);
  const clues = parseInteger(values.clues, "Clue count", location);
  if (clues !== [...puzzle].filter((cell) => cell !== ".").length) {
    throw new Error(`Clue count mismatch on ${location}.`);
  }
  const difficulty = parseDifficulty(values.difficulty, location);
  return `(${puzzleId}, ${sqlText(puzzle)}, ${sqlText(solution)}, ${clues}, ${difficulty})`;
}

async function writeBatches(output, rows, batchSize) {
  for (let offset = 0; offset < rows.length; offset += batchSize) {
    const batch = rows.slice(offset, offset + batchSize);
    await output.writeFile(
      "INSERT INTO dataset_puzzles (id, puzzle, solution, clues, difficulty) VALUES\n" +
        batch.join(",\n") +
        ";\n"
    );
  }
}

export async function generate({
  inputPath,
  outputPath,
  batchSize,
  sampleSize = null,
  seed = 42,
}) {
  if (!Number.isInteger(batchSize) || batchSize < 1) {
    throw new Error("batch_size must be at least 1.");
  }
  if (sampleSize !== null && (!Number.isInteger(sampleSize) || sampleSize < 1)) {
    throw new Error("sample_size must be at least 1.");
  }
  if (!Number.isInteger(seed)) {
    throw new Error("seed must be a whole number.");
  }

  const resolvedOutput = path.resolve(outputPath);
  const directory = path.dirname(resolvedOutput);
  const temporaryPath = path.join(
    directory,
    `${path.basename(resolvedOutput)}.${process.pid}.${randomUUID()}.tmp`
  );
  let output;
  let rowCount = 0;
  let sourceRowCount = 0;
  let writeRows = [];
  const random = makeRandom(seed);

  try {
    await mkdir(directory, { recursive: true });
    output = await open(temporaryPath, "w");
    await output.writeFile("USE sudoku_project;\n");

    if (sampleSize === null) {
      for await (const { values, rowNumber } of readRows(inputPath)) {
        const sqlRow = formatRow(values, `CSV line ${rowNumber + 1}`);
        writeRows.push(sqlRow);
        rowCount += 1;
        if (writeRows.length === batchSize) {
          await writeBatches(output, writeRows, batchSize);
          writeRows = [];
        }
      }
      if (writeRows.length > 0) {
        await writeBatches(output, writeRows, batchSize);
      }
    } else {
      const sample = [];
      for await (const row of readRows(inputPath)) {
        sourceRowCount += 1;
        if (sourceRowCount <= sampleSize) {
          sample.push(row);
          continue;
        }
        const selected = Math.floor(random() * sourceRowCount);
        if (selected < sampleSize) sample[selected] = row;
      }
      if (sourceRowCount < sampleSize) {
        throw new Error(
          `Requested ${sampleSize.toLocaleString()} rows, but the CSV contains only ${sourceRowCount.toLocaleString()}.`
        );
      }
      for (let index = 0; index < sample.length; index += 1) {
        const { values } = sample[index];
        writeRows.push(formatRow(values, `sample row ${index + 1}`));
        rowCount += 1;
        if (writeRows.length === batchSize) {
          await writeBatches(output, writeRows, batchSize);
          writeRows = [];
        }
      }
      if (writeRows.length > 0) {
        await writeBatches(output, writeRows, batchSize);
      }
    }

    await output.sync();
    await output.close();
    output = null;
    await rename(temporaryPath, resolvedOutput);
    return rowCount;
  } finally {
    if (output) await output.close();
    await rm(temporaryPath, { force: true });
  }
}

function parseArguments(argumentsList) {
  const options = {
    inputPath: "sudoku dataset.csv",
    outputPath: "data.sql",
    batchSize: 500,
    sampleSize: null,
    seed: 42,
  };
  const names = new Map([
    ["--input", "inputPath"],
    ["--output", "outputPath"],
    ["--batch-size", "batchSize"],
    ["--sample-size", "sampleSize"],
    ["--seed", "seed"],
  ]);
  for (let index = 0; index < argumentsList.length; index += 1) {
    const key = argumentsList[index];
    const option = names.get(key);
    const value = argumentsList[index + 1];
    if (!option || value === undefined || value.startsWith("--")) {
      throw new Error(`Invalid or incomplete command-line option: ${key}`);
    }
    options[option] = option === "inputPath" || option === "outputPath" ? value : Number(value);
    index += 1;
  }
  return options;
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  try {
    const options = parseArguments(process.argv.slice(2));
    const count = await generate(options);
    const exportType = options.sampleSize === null ? "" : "sampled ";
    console.log(`Wrote ${count.toLocaleString()} ${exportType}puzzle rows to ${options.outputPath}.`);
  } catch (error) {
    console.error(error.message);
    process.exitCode = 1;
  }
}
