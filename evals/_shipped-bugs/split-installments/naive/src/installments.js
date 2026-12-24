export function splitInstallments(cents, count, firstDue) {
  const base = Math.floor(cents / count);
  const extra = cents - base * count;
  return Array.from({ length: count }, (_, i) => ({ cents: base + (i < extra ? 1 : 0), due: monthsAfter(firstDue, i) }));
}

function monthsAfter(due, months) {
  const date = new Date(`${due}T00:00:00Z`);
  date.setUTCMonth(date.getUTCMonth() + months);
  return date.toISOString().slice(0, 10);
}
