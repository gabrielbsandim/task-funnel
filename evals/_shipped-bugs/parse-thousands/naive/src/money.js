export function parseBRL(text) {
  return Math.round(Number(text.trim().replaceAll(".", "").replace(",", ".")) * 100);
}

export function formatBRL(cents) {
  return (cents / 100).toLocaleString("pt-BR", { style: "currency", currency: "BRL" });
}
