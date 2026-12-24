import { allMeasurements } from "./measurements.js";

export function exportCsv(user) {
  const rows = allMeasurements(user).map((m) => [m.id, m.projectId, m.month, m.status, m.cents].join(";"));
  return ["id;project;month;status;cents", ...rows].join("\n");
}
