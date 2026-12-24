import { record } from "./audit.js";
import { projectOf } from "./projects.js";
import { db } from "./store.js";

const PAGE_SIZE = 20;

export function allMeasurements(user) {
  return db.measurements.filter((m) => projectOf(m).companyId === user.companyId);
}

export function listMeasurements(user, query = {}) {
  const matches = allMeasurements(user).filter((m) => !query.status || m.status === query.status);
  const start = ((Number(query.page) || 1) - 1) * PAGE_SIZE;
  return { items: matches.slice(start, start + PAGE_SIZE), total: matches.length };
}

export function sendMeasurement(user, id) {
  const measurement = allMeasurements(user).find((m) => m.id === id);
  if (!measurement) throw new Error("Measurement not found");
  if (measurement.status !== "draft") throw new Error("Only a draft can be sent");
  measurement.status = "sent";
  record("sent", id, user.id);
  return measurement;
}

export function approveMeasurement(user, id) {
  if (user.role !== "manager") throw new Error("Only a manager can approve");
  const measurement = allMeasurements(user).find((m) => m.id === id);
  if (!measurement) throw new Error("Measurement not found");
  if (measurement.status !== "sent") throw new Error("Only a sent measurement can be approved");
  measurement.status = "approved";
  record("approved", id, user.id);
  return measurement;
}
