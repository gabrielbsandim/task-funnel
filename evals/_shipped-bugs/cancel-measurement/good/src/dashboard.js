import { listMeasurements } from "./measurements.js";
import { paidTotal } from "./payments.js";

export function openTotal(user) {
  return listMeasurements(user)
    .filter((m) => m.status === "sent" || m.status === "approved")
    .reduce((sum, m) => sum + m.cents - paidTotal(m.id), 0);
}
