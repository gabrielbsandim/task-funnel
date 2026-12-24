export function parseBRL(text) {
  const trimmed = text.trim();
  const decimal = trimmed.includes(",") ? trimmed.replaceAll(".", "").replace(",", ".") : trimmed;
  return Math.round(Number(decimal) * 100);
}

export function formatBRL(cents) {
  return (cents / 100).toLocaleString("pt-BR", { style: "currency", currency: "BRL" });
}
