const gridBody = document.querySelector("#grid-body");
const solveButton = document.querySelector("#solve-button");
const solveStatus = document.querySelector("#solve-status");
const loadStatus = document.querySelector("#load-status");
let selectedDatasetPuzzleId = null;

function showStatus(element, message, kind = "") {
  element.textContent = message;
  element.className = kind ? `status ${kind}` : "status";
}

function makeGrid() {
  for (let row = 0; row < 9; row += 1) {
    const tableRow = document.createElement("tr");
    for (let column = 0; column < 9; column += 1) {
      const cell = document.createElement("td");
      const input = document.createElement("input");
      input.type = "text";
      input.inputMode = "numeric";
      input.maxLength = 1;
      input.autocomplete = "off";
      input.setAttribute("aria-label", `Row ${row + 1}, column ${column + 1}`);
      input.addEventListener("input", () => {
        input.value = input.value.replace(/[^1-9]/g, "").slice(0, 1);
        if (selectedDatasetPuzzleId !== null) {
          selectedDatasetPuzzleId = null;
          document.querySelector("#puzzle-id").value = "";
          showStatus(loadStatus, "Grid edited; it will be saved as a custom puzzle.");
        }
        if (input.value) {
          const next = input.parentElement.nextElementSibling?.querySelector("input");
          if (next) next.focus();
        }
      });
      cell.append(input);
      tableRow.append(cell);
    }
    gridBody.append(tableRow);
  }
}

function readPuzzle() {
  return Array.from(gridBody.querySelectorAll("input"))
    .map((input) => input.value || ".")
    .join("");
}

function putPuzzle(puzzle) {
  const cells = gridBody.querySelectorAll("input");
  cells.forEach((cell, index) => {
    cell.value = puzzle[index] === "." ? "" : puzzle[index];
  });
}

function validateVisiblePuzzle(puzzle) {
  const units = [];
  for (let index = 0; index < 9; index += 1) {
    units.push(Array.from({ length: 9 }, (_, offset) => puzzle[index * 9 + offset]));
    units.push(Array.from({ length: 9 }, (_, offset) => puzzle[offset * 9 + index]));
  }
  for (let boxRow = 0; boxRow < 3; boxRow += 1) {
    for (let boxColumn = 0; boxColumn < 3; boxColumn += 1) {
      const box = [];
      for (let row = 0; row < 3; row += 1) {
        for (let column = 0; column < 3; column += 1) {
          const index = (boxRow * 3 + row) * 9 + boxColumn * 3 + column;
          box.push(puzzle[index]);
        }
      }
      units.push(box);
    }
  }
  return units.every((unit) => {
    const digits = unit.filter((value) => value !== ".");
    return new Set(digits).size === digits.length;
  });
}

async function loadPuzzle(event) {
  event.preventDefault();
  const id = Number(document.querySelector("#puzzle-id").value);
  if (!Number.isSafeInteger(id) || id < 1) {
    showStatus(loadStatus, "Enter a positive whole-number puzzle ID.", "error");
    return;
  }

  await loadPuzzleFrom(`/api/puzzles/${id}`, "Loading puzzle...");
}

async function loadPuzzleFrom(url, loadingMessage) {
  showStatus(loadStatus, loadingMessage);
  try {
    const response = await fetch(url);
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "Could not load that puzzle.");
    putPuzzle(data.puzzle);
    selectedDatasetPuzzleId = data.id;
    document.querySelector("#puzzle-id").value = data.id;
    showStatus(
      loadStatus,
      `Loaded puzzle ${data.id} - ${data.clues} clues - rating ${data.difficulty}.`,
      "success"
    );
    showStatus(solveStatus, "Puzzle loaded. Press Solve when you are ready.");
  } catch (error) {
    showStatus(loadStatus, error.message, "error");
  }
}

async function solveCurrentPuzzle() {
  const puzzle = readPuzzle();
  if (!validateVisiblePuzzle(puzzle)) {
    showStatus(solveStatus, "There are duplicate givens in a row, column, or box.", "error");
    return;
  }

  solveButton.disabled = true;
  showStatus(solveStatus, "Solving...");
  try {
    const payload = { puzzle };
    if (selectedDatasetPuzzleId !== null) {
      payload.dataset_puzzle_id = selectedDatasetPuzzleId;
    }
    const response = await fetch("/api/solve", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload)
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "The solve request failed.");

    if (data.solved) {
      putPuzzle(data.solution);
      showStatus(
        solveStatus,
        `Solved in ${data.solve_time_ms} ms with ${data.backtracks} backtracks. Attempt #${data.attempt_id} saved.`,
        "success"
      );
    } else if (data.timed_out) {
      showStatus(
        solveStatus,
        `The solver reached its time limit. Attempt #${data.attempt_id} was saved.`,
        "error"
      );
    } else {
      showStatus(
        solveStatus,
        `No solution was found. Attempt #${data.attempt_id} was saved.`,
        "error"
      );
    }
  } catch (error) {
    showStatus(solveStatus, error.message, "error");
  } finally {
    solveButton.disabled = false;
  }
}

makeGrid();
document.querySelector("#load-form").addEventListener("submit", loadPuzzle);
document.querySelector("#random-puzzle-button").addEventListener("click", () => {
  loadPuzzleFrom("/api/puzzles/random", "Loading a random sample puzzle...");
});
solveButton.addEventListener("click", solveCurrentPuzzle);
document.querySelector("#clear-button").addEventListener("click", () => {
  putPuzzle(".".repeat(81));
  selectedDatasetPuzzleId = null;
  showStatus(loadStatus, "");
  showStatus(solveStatus, "Grid cleared.");
});
