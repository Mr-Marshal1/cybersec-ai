import assert from "node:assert/strict";
import { test } from "node:test";
import {
  compareZones,
  describeUpdated,
  formatDelta,
  formatPair,
  parseThreshold,
  thresholdsBody,
  toInputValue,
  validateComment,
  validateThresholds,
} from "./format.js";

test("parseThreshold: кома й крапка, порожнє та сміття — NaN", () => {
  assert.equal(parseThreshold("0,215"), 0.215);
  assert.equal(parseThreshold(" 0.3 "), 0.3);
  assert.equal(parseThreshold("1"), 1);
  assert.equal(parseThreshold(".5"), 0.5);
  for (const bad of ["", "   ", "abc", "1e-3", "0,2,3", "-0,1", "0,2 %", null, undefined]) {
    assert.ok(Number.isNaN(parseThreshold(bad)), String(bad));
  }
});

test("toInputValue: українська кома; не число — порожній рядок", () => {
  assert.equal(toInputValue(0.215), "0,215");
  assert.equal(toInputValue(1), "1");
  assert.equal(toInputValue(null), "");
});

const current = { low: 0.215, high: 0.64 };

test("validateThresholds: коректні значення, ознака зміни", () => {
  assert.deepEqual(validateThresholds("0,215", "0,64", current), { low: 0.215, high: 0.64, changed: false, error: null });
  assert.deepEqual(validateThresholds("0,25", "0.7", current), { low: 0.25, high: 0.7, changed: true, error: null });
  assert.equal(validateThresholds("0", "1", current).error, null);
});

test("validateThresholds: усі помилки з текстом, що пояснює що виправити", () => {
  assert.equal(validateThresholds("", "0,5", current).error, "Вкажіть обидва пороги.");
  assert.match(validateThresholds("abc", "0,5", current).error, /числами від 0 до 1/);
  assert.match(validateThresholds("0,2", "1,5", current).error, /від 0 до 1/);
  assert.match(validateThresholds("0,12345", "0,5", current).error, /Не більше 4 знаків/);
  assert.match(validateThresholds("0,5", "0,5", current).error, /меншим за верхній/);
  assert.match(validateThresholds("0,7", "0,3", current).error, /меншим за верхній/);
  assert.equal(validateThresholds("0,7", "0,3", current).changed, false);
});

test("validateComment і thresholdsBody: порожня причина не надсилається, пробіли прибираються", () => {
  assert.equal(validateComment("x".repeat(500)), null);
  assert.match(validateComment("x".repeat(501)), /максимум 500/);
  assert.deepEqual(thresholdsBody(0.2, 0.4, "   "), { low: 0.2, high: 0.4 });
  assert.deepEqual(thresholdsBody(0.2, 0.4, undefined), { low: 0.2, high: 0.4 });
  assert.deepEqual(thresholdsBody(0.2, 0.4, "  причина  "), { low: 0.2, high: 0.4, comment: "причина" });
});

test("describeUpdated: ніколи не змінювалися, змінено користувачем, лише дата", () => {
  assert.equal(describeUpdated({ updated_at: null, updated_by: null }), "Не змінювалися вручну");
  assert.match(describeUpdated({ updated_at: "2026-11-14T21:09:45Z", updated_by: 1 }), /^\d{2}\.\d{2}\.\d{4}, \d{2}:\d{2}, користувач №1$/);
  assert.doesNotMatch(describeUpdated({ updated_at: "2026-11-14T21:09:45Z", updated_by: null }), /користувач/);
});

test("formatDelta і formatPair", () => {
  assert.equal(formatDelta(12), "+12");
  assert.equal(formatDelta(-5), "−5");
  assert.equal(formatDelta(0), "0");
  assert.equal(formatDelta(null), "—");
  assert.equal(formatPair(0.193, 0.386), "19,3% / 38,6%");
});

test("compareZones: різниця, частки й автоматизація; без «після» — лише «зараз»", () => {
  const now = { scored: 100, auto: 10, review: 30, critical: 60, automation_rate: 0.1 };
  const after = { scored: 100, auto: 40, review: 40, critical: 20, automation_rate: 0.4 };
  const full = compareZones(now, after);
  assert.deepEqual(
    full.rows.map((row) => [row.zone, row.now, row.after, row.delta, row.nowShare, row.afterShare]),
    [
      ["auto", 10, 40, 30, 0.1, 0.4],
      ["review", 30, 40, 10, 0.3, 0.4],
      ["critical", 60, 20, -40, 0.6, 0.2],
    ],
  );
  assert.deepEqual(full.rows.map((row) => row.label), ["Автоматично", "На перевірку аналітика", "Критично"]);
  assert.deepEqual(full.automation, { now: 0.1, after: 0.4 });
  assert.equal(full.scored, 100);

  const only = compareZones(now, null);
  assert.equal(only.rows[0].after, null);
  assert.equal(only.rows[0].delta, null);
  assert.equal(compareZones({ scored: 0, auto: 0, review: 0, critical: 0, automation_rate: null }, null).rows[0].nowShare, null);
});
