import { record } from "./audit.js";
import { addPayment, paidTotal } from "./payments.js";
import { db } from "./store.js";

const handled = new Set();

export function handleGatewayEvent(event) {
  if (event.type !== "payment.received" || handled.has(event.id)) return;
  const measurement = db.measurements.find((m) => m.id === event.measurementId);
  if (!measurement) throw new Error("Measurement not found");
  addPayment(event.measurementId, event.cents);
  handled.add(event.id);
  if (measurement.status === "paid" || paidTotal(measurement.id) < measurement.cents) return;
  measurement.status = "paid";
  record("paid", measurement.id);
}
