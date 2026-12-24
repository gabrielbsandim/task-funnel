const empty = () => ({ projects: [], measurements: [], payments: [], suppliers: [], audit: [] });

export const db = empty();

export function reset(seed = {}) {
  Object.assign(db, empty(), structuredClone(seed));
}
