import { listMeasurements } from "./measurements.js";

const RETENTION = 0.05;

export function monthlyReport(user, month) {
  const rows = listMeasurements(user).items
    .filter((m) => m.month === month && (m.status === "approved" || m.status === "paid"))
    .map((m) => ({ measurementId: m.id, net: m.cents - Math.round(m.cents * RETENTION) }));
  return { month, rows, net: rows.reduce((sum, r) => sum + r.net, 0) };
}
