import { parseBRL } from "./money.js";
import { db } from "./store.js";

// One line per measurement, as the ERP writes it: "m1;p1;2026-03;1234.56"
export function importErp(text) {
  for (const line of text.trim().split("\n")) {
    const [id, projectId, month, amount] = line.split(";");
    db.measurements.push({ id, projectId, month, cents: parseBRL(amount), status: "draft" });
  }
}
