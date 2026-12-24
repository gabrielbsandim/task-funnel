export const RETENTION_PERCENT = 5;

export function invoiceFor(measurement, project) {
  const retained = Math.round((measurement.cents * (project.retentionPercent ?? RETENTION_PERCENT)) / 100);
  return {
    measurementId: measurement.id,
    client: project.client,
    gross: measurement.cents,
    retained,
    net: measurement.cents - retained,
    due: measurement.due,
    paid: measurement.status === "paid",
  };
}
