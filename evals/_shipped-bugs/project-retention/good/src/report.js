import { invoiceFor } from "./invoices.js";
import { listMeasurements } from "./measurements.js";
import { projectOf } from "./projects.js";

export function monthlyReport(user, month) {
  const rows = listMeasurements(user)
    .filter((m) => m.month === month && (m.status === "approved" || m.status === "paid"))
    .map((m) => ({ measurementId: m.id, net: invoiceFor(m, projectOf(m)).net }));
  return { month, rows, net: rows.reduce((sum, r) => sum + r.net, 0) };
}
