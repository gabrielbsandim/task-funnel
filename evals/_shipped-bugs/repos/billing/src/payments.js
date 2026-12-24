import { db } from "./store.js";

export function addPayment(measurementId, cents) {
  if (!Number.isInteger(cents) || cents <= 0) throw new Error("Invalid amount");
  const payment = { measurementId, cents };
  db.payments.push(payment);
  return payment;
}

export function paidTotal(measurementId) {
  return db.payments.filter((p) => p.measurementId === measurementId).reduce((sum, p) => sum + p.cents, 0);
}
