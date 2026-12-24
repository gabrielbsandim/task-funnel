export function splitInstallments(cents, count, firstDue) {
  const base = Math.floor(cents / count);
  const extra = cents - base * count;
  return Array.from({ length: count }, (_, i) => ({ cents: base + (i < extra ? 1 : 0), due: monthsAfter(firstDue, i) }));
}

function monthsAfter(due, months) {
  const [year, month, day] = due.split("-").map(Number);
  const lastDay = new Date(Date.UTC(year, month + months, 0)).getUTCDate();
  return new Date(Date.UTC(year, month - 1 + months, Math.min(day, lastDay))).toISOString().slice(0, 10);
}
