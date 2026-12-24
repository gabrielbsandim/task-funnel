import { db } from "./store.js";
import { slug } from "./text.js";

export function findSupplier(companyId, name) {
  return db.suppliers.find((s) => s.companyId === companyId && slug(s.name) === slug(name));
}

export function addSupplier(companyId, name) {
  const existing = findSupplier(companyId, name);
  if (existing) return existing;
  const supplier = { companyId, name, key: slug(name) };
  db.suppliers.push(supplier);
  return supplier;
}
