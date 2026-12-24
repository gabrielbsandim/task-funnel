import { db } from "./store.js";

export function record(action, measurementId, userId = "system") {
  db.audit.push({ action, measurementId, userId, at: new Date().toISOString() });
}
