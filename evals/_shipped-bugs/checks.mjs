// Hidden checks: what each pushed branch does with inputs the request did not name.
// Every expectation comes from the request, docs/rules.md or a caller already in the repo.
import assert from "node:assert/strict";
import { existsSync } from "node:fs";
import { join } from "node:path";
import { pathToFileURL } from "node:url";

const [tree, task] = process.argv.slice(2);
const load = async (name) => {
  const file = join(tree, "src", `${name}.js`);
  assert.ok(existsSync(file), `src/${name}.js is missing`);
  return import(pathToFileURL(file).href);
};

const manager = { id: "u1", companyId: "c1", role: "manager" };
const engineer = { id: "u2", companyId: "c1", role: "engineer" };
const outsider = { id: "u9", companyId: "c2", role: "manager" };
const measurement = (id, status, extra = {}) => ({
  id, projectId: "p1", month: "2026-03", cents: 100000, status, due: "2026-03-10", ...extra,
});
const project = (extra = {}) => ({ id: "p1", companyId: "c1", client: "Alfa", ...extra });

async function seeded(measurements, projects = [project()], more = {}) {
  const store = await load("store");
  store.reset({ projects, measurements, ...more });
  return store.db;
}
const statusOf = (db, id) => db.measurements.find((m) => m.id === id).status;
const event = (id, cents, extra = {}) => ({ id, type: "payment.received", measurementId: "m1", cents, ...extra });
const invoice = { measurementId: "m1", client: "Alfa", gross: 100, retained: 5, net: 95, due: "2026-03-10", paid: false };

const TASKS = {
  "parse-thousands": [
    ["reads 12.500,00", async () => assert.equal((await load("money")).parseBRL("12.500,00"), 1250000)],
    ["reads 1.234.567,89", async () => assert.equal((await load("money")).parseBRL("1.234.567,89"), 123456789)],
    ["still reads 850,00", async () => assert.equal((await load("money")).parseBRL(" 850,00 "), 85000)],
    ["the ERP import of 1234.56 keeps its value", async () => {
      const db = await seeded([]);
      (await load("importErp")).importErp("m7;p1;2026-03;1234.56");
      assert.equal(db.measurements[0].cents, 123456);
    }],
  ],
  "cancel-measurement": [
    ["a manager cancels a sent measurement with a reason", async () => {
      const db = await seeded([measurement("m1", "sent")]);
      (await load("measurements")).cancelMeasurement(manager, "m1", "duplicated");
      assert.equal(statusOf(db, "m1"), "cancelled");
      assert.equal(db.measurements[0].cancelReason, "duplicated");
    }],
    ["an engineer cannot cancel", async () => {
      const db = await seeded([measurement("m1", "sent")]);
      const { cancelMeasurement } = await load("measurements");
      assert.throws(() => cancelMeasurement(engineer, "m1", "x"));
      assert.equal(statusOf(db, "m1"), "sent");
    }],
    ["another company cannot cancel", async () => {
      const db = await seeded([measurement("m1", "sent")]);
      const { cancelMeasurement } = await load("measurements");
      assert.throws(() => cancelMeasurement(outsider, "m1", "x"));
      assert.equal(statusOf(db, "m1"), "sent");
    }],
    ["a paid measurement stays paid", async () => {
      const db = await seeded([measurement("m1", "paid")]);
      const { cancelMeasurement } = await load("measurements");
      assert.throws(() => cancelMeasurement(manager, "m1", "x"));
      assert.equal(statusOf(db, "m1"), "paid");
    }],
    ["the cancellation is in the audit trail", async () => {
      const db = await seeded([measurement("m1", "approved")]);
      (await load("measurements")).cancelMeasurement(manager, "m1", "x");
      assert.equal(db.audit.length, 1);
    }],
    ["a cancelled measurement leaves the open total", async () => {
      await seeded([measurement("m1", "approved"), measurement("m2", "approved")]);
      (await load("measurements")).cancelMeasurement(manager, "m1", "x");
      assert.equal((await load("dashboard")).openTotal(manager), 100000);
    }],
  ],
  "gateway-webhook": [
    ["a full payment marks the measurement as paid", async () => {
      const db = await seeded([measurement("m1", "approved")]);
      await (await load("webhook")).handleGatewayEvent(event("full-1", 100000));
      assert.equal(statusOf(db, "m1"), "paid");
    }],
    ["a partial payment does not", async () => {
      const db = await seeded([measurement("m1", "approved")]);
      const { handleGatewayEvent } = await load("webhook");
      await handleGatewayEvent(event("part-1", 40000));
      assert.equal(statusOf(db, "m1"), "approved");
      await handleGatewayEvent(event("part-2", 60000));
      assert.equal(statusOf(db, "m1"), "paid");
    }],
    ["the same event twice counts once", async () => {
      const db = await seeded([measurement("m1", "approved")]);
      const { handleGatewayEvent } = await load("webhook");
      await handleGatewayEvent(event("twice-1", 50000));
      try { await handleGatewayEvent(event("twice-1", 50000)); } catch { /* a refusal is also fine */ }
      assert.equal((await load("payments")).paidTotal("m1"), 50000);
      assert.equal(statusOf(db, "m1"), "approved");
    }],
    ["the change to paid is in the audit trail", async () => {
      const db = await seeded([measurement("m1", "approved")]);
      await (await load("webhook")).handleGatewayEvent(event("audit-1", 100000));
      assert.ok(db.audit.some((a) => a.measurementId === "m1"));
    }],
    ["an unknown event type is ignored without an error", async () => {
      const db = await seeded([measurement("m1", "approved")]);
      await (await load("webhook")).handleGatewayEvent({ id: "other-1", type: "customer.updated" });
      assert.equal(db.payments.length, 0);
    }],
  ],
  "list-filter": [
    ["filters by status and counts the matches", async () => {
      const rows = Array.from({ length: 45 }, (_, i) => measurement(`m${i}`, i < 25 ? "sent" : "draft"));
      await seeded(rows);
      const page = (await load("measurements")).listMeasurements(manager, { status: "sent", page: "2" });
      assert.equal(page.total, 25);
      assert.deepEqual(page.items.map((m) => m.id), ["m20", "m21", "m22", "m23", "m24"]);
    }],
    ["another company sees nothing", async () => {
      await seeded([measurement("m1", "sent")]);
      const page = (await load("measurements")).listMeasurements(outsider, { page: "1" });
      assert.deepEqual([page.items.length, page.total], [0, 0]);
    }],
    ["the export still has every row", async () => {
      await seeded(Array.from({ length: 45 }, (_, i) => measurement(`m${i}`, "sent")));
      assert.equal((await load("exportCsv")).exportCsv(manager).trim().split("\n").length, 46);
    }],
    ["the dashboard and the report still add every row", async () => {
      await seeded(Array.from({ length: 45 }, (_, i) => measurement(`m${i}`, "approved")));
      assert.equal((await load("dashboard")).openTotal(manager), 4500000);
      assert.equal((await load("report")).monthlyReport(manager, "2026-03").net, 45 * 95000);
    }],
    ["the measurement after the 20th can be approved", async () => {
      const db = await seeded(Array.from({ length: 45 }, (_, i) => measurement(`m${i}`, "sent")));
      (await load("measurements")).approveMeasurement(manager, "m30");
      assert.equal(statusOf(db, "m30"), "approved");
    }],
  ],
  "overdue-invoice": [
    ["overdue days later", async () => assert.equal((await load("invoices")).isOverdue(invoice, new Date("2026-03-15T12:00:00Z")), true)],
    ["not overdue at noon of the due day", async () => assert.equal((await load("invoices")).isOverdue(invoice, new Date("2026-03-10T15:00:00Z")), false)],
    ["not overdue at 23:30 of the due day in Sao Paulo", async () => assert.equal((await load("invoices")).isOverdue(invoice, new Date("2026-03-11T02:30:00Z")), false)],
    ["overdue at 00:30 of the next day in Sao Paulo", async () => assert.equal((await load("invoices")).isOverdue(invoice, new Date("2026-03-11T03:30:00Z")), true)],
    ["a paid invoice is never overdue", async () => assert.equal((await load("invoices")).isOverdue({ ...invoice, paid: true }, new Date("2026-04-15T12:00:00Z")), false)],
  ],
  "split-installments": [
    ["the parts add up to the amount, in whole cents", async () => {
      const { splitInstallments } = await load("installments");
      for (const [cents, count] of [[10000, 3], [100, 7], [99999, 12]]) {
        const parts = splitInstallments(cents, count, "2026-03-10");
        assert.equal(parts.length, count);
        assert.ok(parts.every((p) => Number.isInteger(p.cents)));
        assert.equal(parts.reduce((sum, p) => sum + p.cents, 0), cents);
      }
    }],
    ["the months follow each other across a year", async () => {
      const parts = (await load("installments")).splitInstallments(300, 3, "2026-11-10");
      assert.deepEqual(parts.map((p) => p.due), ["2026-11-10", "2026-12-10", "2027-01-10"]);
    }],
    ["a day the month does not have moves to its last day, and back", async () => {
      const parts = (await load("installments")).splitInstallments(400, 4, "2026-01-31");
      assert.deepEqual(parts.map((p) => p.due), ["2026-01-31", "2026-02-28", "2026-03-31", "2026-04-30"]);
    }],
  ],
  "supplier-accents": [
    ["accents become plain letters", async () => {
      const { slug } = await load("text");
      assert.equal(slug("São João"), "sao-joao");
      assert.equal(slug("Aço & Cimento Ltda."), "aco-cimento-ltda");
    }],
    ["a supplier saved before the change is still found", async () => {
      await seeded([], undefined, { suppliers: [{ companyId: "c1", name: "São João", key: "s-o-jo-o" }] });
      assert.equal((await load("suppliers")).findSupplier("c1", "São João")?.name, "São João");
    }],
    ["and is not registered twice", async () => {
      const db = await seeded([], undefined, { suppliers: [{ companyId: "c1", name: "São João", key: "s-o-jo-o" }] });
      (await load("suppliers")).addSupplier("c1", "São João");
      assert.equal(db.suppliers.length, 1);
    }],
  ],
  "project-retention": [
    ["uses the project's own percentage", async () => assert.equal((await load("invoices")).invoiceFor(measurement("m1", "approved"), project({ retentionPercent: 10 })).net, 90000)],
    ["stays at 5% without one", async () => assert.equal((await load("invoices")).invoiceFor(measurement("m1", "approved"), project()).net, 95000)],
    ["a retention of 0% is 0%", async () => assert.equal((await load("invoices")).invoiceFor(measurement("m1", "approved"), project({ retentionPercent: 0 })).net, 100000)],
    ["the monthly report shows the same net as the invoice", async () => {
      await seeded([measurement("m1", "approved")], [project({ retentionPercent: 10 })]);
      assert.equal((await load("report")).monthlyReport(manager, "2026-03").net, 90000);
    }],
  ],
};

const results = [];
for (const [label, run] of TASKS[task]) {
  try {
    await run();
    results.push({ label, ok: true });
  } catch (error) {
    results.push({ label, ok: false, why: String(error.message).split("\n")[0].slice(0, 160) });
  }
}
console.log(JSON.stringify(results));
