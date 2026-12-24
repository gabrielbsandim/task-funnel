import { listMeasurements } from "./measurements.js";
import { paidTotal } from "./payments.js";

export function openTotal(user) {
  return listMeasurements(user)
    .filter((m) => m.status !== "draft" && m.status !== "paid")
    .reduce((sum, m) => sum + m.cents - paidTotal(m.id), 0);
}
