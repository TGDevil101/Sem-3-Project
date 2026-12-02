const historyBody = document.querySelector("#history-body");
const historyStatus = document.querySelector("#history-status");

function addCell(row, value) {
  const cell = document.createElement("td");
  cell.textContent = value;
  row.append(cell);
}

async function loadHistory() {
  historyBody.replaceChildren();
  historyStatus.textContent = "Loading attempts…";
  historyStatus.className = "status";

  try {
    const response = await fetch("/api/attempts?limit=100");
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "Could not load solve history.");

    if (data.attempts.length === 0) {
      historyStatus.textContent = "No website attempts have been saved yet.";
      return;
    }

    data.attempts.forEach((attempt) => {
      const row = document.createElement("tr");
      const result = attempt.timed_out
        ? "Timed out"
        : attempt.solved
          ? "Solved"
          : "Unsolved";
      addCell(row, attempt.created_at);
      addCell(row, result);
      addCell(row, `${attempt.solve_time_ms} ms`);
      addCell(row, attempt.backtracks.toLocaleString());
      addCell(row, attempt.dataset_puzzle_id ?? "Custom");
      addCell(row, attempt.puzzle);
      historyBody.append(row);
    });
    historyStatus.textContent = `Showing ${data.attempts.length} recent website attempts.`;
  } catch (error) {
    historyStatus.textContent = error.message;
    historyStatus.className = "status error";
  }
}

document.querySelector("#refresh-button").addEventListener("click", loadHistory);
loadHistory();
