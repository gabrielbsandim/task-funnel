import { db } from "./store.js";

export function listProjects(user) {
  return db.projects.filter((p) => p.companyId === user.companyId);
}

export function projectOf(measurement) {
  return db.projects.find((p) => p.id === measurement.projectId);
}
