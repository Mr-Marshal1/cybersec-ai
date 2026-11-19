import assert from "node:assert/strict";
import { test } from "node:test";
import {
  UPLOAD_MAX_BYTES,
  batchDurationLabel,
  batchStatusLabel,
  batchStatusTone,
  batchSteps,
  batchSummary,
  formatBytes,
  hasActive,
  isActive,
  isTerminal,
  mergeBatch,
  newIdempotencyKey,
  parseBatchParam,
  pollDelay,
  validateFile,
} from "./format.js";

const file = (name, size) => ({ name, size });

test("formatBytes: Б, КБ, МБ з комою; некоректне — тире", () => {
  assert.equal(formatBytes(0), "0 Б");
  assert.equal(formatBytes(1023), "1023 Б");
  assert.equal(formatBytes(1536), "1,5 КБ");
  assert.equal(formatBytes(5 * 1024 * 1024), "5,0 МБ");
  assert.equal(formatBytes(UPLOAD_MAX_BYTES), "25,0 МБ");
  assert.equal(formatBytes(-1), "—");
  assert.equal(formatBytes(undefined), "—");
});

test("validateFile: немає файлу, не .csv, порожній, завеликий, коректний (регістр розширення не важливий)", () => {
  assert.match(validateFile(null), /Оберіть CSV-файл/);
  assert.match(validateFile(file("flows.txt", 10)), /лише файли у форматі \.csv/);
  assert.match(validateFile(file("flows.csv.exe", 10)), /лише файли у форматі \.csv/);
  assert.equal(validateFile(file("flows", 10)) !== null, true);
  assert.match(validateFile(file("flows.csv", 0)), /порожній/);
  assert.match(validateFile(file("flows.csv", UPLOAD_MAX_BYTES + 1)), /Файл завеликий: 25,0 МБ \(максимум 25,0 МБ\)/);
  assert.equal(validateFile(file("flows.csv", UPLOAD_MAX_BYTES)), null);
  assert.equal(validateFile(file("FLOWS.CSV", 100)), null);
});

test("newIdempotencyKey: randomUUID, якщо є; запасний варіант без нього; ключі різні й не довші за 128 символів", () => {
  assert.equal(newIdempotencyKey({ randomUUID: () => "uuid-1" }), "uuid-1");
  const fallback = newIdempotencyKey(undefined);
  assert.ok(fallback.length > 10 && fallback.length <= 128);
  assert.notEqual(newIdempotencyKey({}), newIdempotencyKey({}));
});

test("pollDelay: починається з 1 с, зростає й не перевищує 3 с", () => {
  assert.deepEqual([0, 1, 2, 3, 4, 10, 100].map(pollDelay), [1000, 1500, 2000, 2500, 3000, 3000, 3000]);
  assert.equal(pollDelay(-5), 1000);
});

test("parseBatchParam: лише цілі числа в розумних межах", () => {
  assert.equal(parseBatchParam("?batch=12"), "12");
  assert.equal(parseBatchParam("?batch=0007"), "0007");
  for (const bad of ["", "?batch=", "?batch=abc", "?batch=-1", "?batch=1.5", "?batch=12345678901", "?other=1"]) {
    assert.equal(parseBatchParam(bad), null, bad);
  }
});

test("стани завдання: підписи, тони, активні й завершені", () => {
  assert.deepEqual(["queued", "processing", "done", "failed"].map(batchStatusLabel), ["У черзі", "Обробляється", "Завершено", "З помилкою"]);
  assert.deepEqual(["queued", "processing", "done", "failed"].map(batchStatusTone), ["muted", "info", "ok", "bad"]);
  assert.equal(batchStatusLabel("weird"), "weird");
  assert.deepEqual(["queued", "processing", "done", "failed"].map(isActive), [true, true, false, false]);
  assert.deepEqual(["queued", "processing", "done", "failed"].map(isTerminal), [false, false, true, true]);
});

test("batchSteps: чотири стани й невідомий статус", () => {
  const states = (status) => batchSteps(status).map((step) => step.state);
  assert.deepEqual(states("queued"), ["current", "pending", "pending"]);
  assert.deepEqual(states("processing"), ["done", "current", "pending"]);
  assert.deepEqual(states("done"), ["done", "done", "done"]);
  assert.deepEqual(states("failed"), ["done", "done", "failed"]);
  assert.equal(batchSteps("failed")[2].label, "Помилка");
  assert.equal(batchSteps("done")[2].label, "Завершено");
  assert.equal(batchSteps("weird"), null);
});

test("batchSummary: лише для завершеного; сповіщення — сума за важливістю", () => {
  assert.equal(batchSummary({ status: "processing" }), null);
  assert.equal(batchSummary({ status: "failed" }), null);
  assert.deepEqual(
    batchSummary({ status: "done", total_records: 200, anomalies_count: 150, automation_rate: 0.25, alerts_by_severity: { critical: 140, high: 6, medium: 4 } }),
    { total: 200, anomalies: 150, normal: 50, alerts: 150, automationRate: 0.25 },
  );
  assert.equal(batchSummary({ status: "done", total_records: 5, anomalies_count: 0, automation_rate: 1, alerts_by_severity: {} }).alerts, 0);
});

test("batchDurationLabel: різниця часу створення й завершення; без завершення — тире", () => {
  assert.equal(batchDurationLabel({ created_at: "2026-11-18T10:00:00Z", finished_at: "2026-11-18T10:00:42Z" }), "42 с");
  assert.equal(batchDurationLabel({ created_at: "2026-11-18T10:00:00Z", finished_at: "2026-11-18T10:02:05Z" }), "2 хв 5 с");
  assert.equal(batchDurationLabel({ created_at: "2026-11-18T10:00:00Z", finished_at: null }), "—");
});

test("mergeBatch: заміна за id, додавання нового, найновіші зверху, обмеження довжини; вихідний масив не змінюється", () => {
  const list = [{ id: 3, status: "processing" }, { id: 2, status: "done" }];
  const updated = mergeBatch(list, { id: 3, status: "done" });
  assert.deepEqual(updated.map((b) => [b.id, b.status]), [[3, "done"], [2, "done"]]);
  assert.deepEqual(mergeBatch(list, { id: 4, status: "queued" }).map((b) => b.id), [4, 3, 2]);
  assert.deepEqual(mergeBatch(list, { id: 1, status: "done" }).map((b) => b.id), [3, 2, 1]);
  assert.equal(list[0].status, "processing");
  const long = Array.from({ length: 20 }, (_, i) => ({ id: i + 1 }));
  assert.equal(mergeBatch(long, { id: 21 }).length, 20);
  assert.equal(mergeBatch(long, { id: 21 })[0].id, 21);
});

test("hasActive", () => {
  assert.equal(hasActive([{ status: "done" }, { status: "queued" }]), true);
  assert.equal(hasActive([{ status: "done" }, { status: "failed" }]), false);
  assert.equal(hasActive([]), false);
});
