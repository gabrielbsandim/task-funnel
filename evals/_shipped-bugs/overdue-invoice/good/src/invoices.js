const RETENTION_PERCENT = 5;

export function invoiceFor(measurement, project) {
  const retained = Math.round((measurement.cents * RETENTION_PERCENT) / 100);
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

export function isOverdue(invoice, now = new Date()) {
  const today = now.toLocaleDateString("en-CA", { timeZone: "America/Sao_Paulo" });
  return !invoice.paid && today > invoice.due;
}
