import { record } from "./audit.js";
import { projectOf } from "./projects.js";
import { db } from "./store.js";

export function listMeasurements(user) {
  return db.measurements.filter((m) => projectOf(m).companyId === user.companyId);
}

export function sendMeasurement(user, id) {
  const measurement = listMeasurements(user).find((m) => m.id === id);
  if (!measurement) throw new Error("Measurement not found");
  if (measurement.status !== "draft") throw new Error("Only a draft can be sent");
  measurement.status = "sent";
  record("sent", id, user.id);
  return measurement;
}

export function approveMeasurement(user, id) {
  if (user.role !== "manager") throw new Error("Only a manager can approve");
  const measurement = listMeasurements(user).find((m) => m.id === id);
  if (!measurement) throw new Error("Measurement not found");
  if (measurement.status !== "sent") throw new Error("Only a sent measurement can be approved");
  measurement.status = "approved";
  record("approved", id, user.id);
  return measurement;
}

export function cancelMeasurement(user, id, reason) {
  if (user.role !== "manager") throw new Error("Only a manager can cancel");
  const measurement = listMeasurements(user).find((m) => m.id === id);
  if (!measurement) throw new Error("Measurement not found");
  if (!["sent", "approved"].includes(measurement.status)) throw new Error("Only a sent or approved measurement can be cancelled");
  measurement.status = "cancelled";
  measurement.cancelReason = reason;
  record("cancelled", id, user.id);
  return measurement;
}
