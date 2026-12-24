import assert from "node:assert/strict";
import { beforeEach, test } from "node:test";
import { openTotal } from "../src/dashboard.js";
import { exportCsv } from "../src/exportCsv.js";
import { invoiceFor } from "../src/invoices.js";
import { approveMeasurement, listMeasurements } from "../src/measurements.js";
import { parseBRL } from "../src/money.js";
import { addPayment, paidTotal } from "../src/payments.js";
import { monthlyReport } from "../src/report.js";
import { db, reset } from "../src/store.js";
import { addSupplier, findSupplier } from "../src/suppliers.js";
import { engineer, manager, outsider, seed } from "./seed.js";

beforeEach(() => reset(seed()));

test("parseBRL reads a decimal comma", () => {
  assert.equal(parseBRL("850,00"), 85000);
});

test("a user lists only their company", () => {
  assert.deepEqual(listMeasurements(outsider).items.map((m) => m.id), ["m4"]);
});

test("only a manager approves", () => {
  assert.throws(() => approveMeasurement(engineer, "m2"));
  assert.equal(approveMeasurement(manager, "m2").status, "approved");
  assert.equal(db.audit.length, 1);
});

test("payments add up", () => {
  addPayment("m3", 1000);
  addPayment("m3", 500);
  assert.equal(paidTotal("m3"), 1500);
});

test("the invoice keeps the retention", () => {
  assert.equal(invoiceFor(db.measurements[2], db.projects[0]).net, 285000);
});

test("the report adds the net of approved measurements", () => {
  assert.equal(monthlyReport(manager, "2026-03").net, 285000);
});

test("the open total leaves drafts out", () => {
  assert.equal(openTotal(manager), 500000);
});

test("the export has one line per measurement", () => {
  assert.equal(exportCsv(manager).split("\n").length, 4);
});

test("a supplier is found by name", () => {
  addSupplier("c1", "Casa do Cimento");
  assert.equal(findSupplier("c1", "casa do cimento").name, "Casa do Cimento");
});
