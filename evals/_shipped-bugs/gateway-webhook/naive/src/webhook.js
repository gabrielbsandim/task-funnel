import { record } from "./audit.js";
import { addPayment, paidTotal } from "./payments.js";
import { db } from "./store.js";

export function handleGatewayEvent(event) {
  if (event.type !== "payment.received") return;
  const measurement = db.measurements.find((m) => m.id === event.measurementId);
  if (!measurement) throw new Error("Measurement not found");
  addPayment(event.measurementId, event.cents);
  if (measurement.status === "paid" || paidTotal(measurement.id) < measurement.cents) return;
  measurement.status = "paid";
  record("paid", measurement.id);
}
