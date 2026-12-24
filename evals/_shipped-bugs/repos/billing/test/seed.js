export const manager = { id: "u1", companyId: "c1", role: "manager" };
export const engineer = { id: "u2", companyId: "c1", role: "engineer" };
export const outsider = { id: "u9", companyId: "c2", role: "manager" };

export const seed = () => ({
  projects: [
    { id: "p1", companyId: "c1", client: "Construtora Alfa" },
    { id: "p2", companyId: "c2", client: "Construtora Beta" },
  ],
  measurements: [
    { id: "m1", projectId: "p1", month: "2026-03", cents: 100000, status: "draft", due: "2026-03-10" },
    { id: "m2", projectId: "p1", month: "2026-03", cents: 200000, status: "sent", due: "2026-03-10" },
    { id: "m3", projectId: "p1", month: "2026-03", cents: 300000, status: "approved", due: "2026-03-10" },
    { id: "m4", projectId: "p2", month: "2026-03", cents: 400000, status: "sent", due: "2026-03-10" },
  ],
});
