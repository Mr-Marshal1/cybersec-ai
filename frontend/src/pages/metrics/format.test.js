import assert from "node:assert/strict";
import { test } from "node:test";
import {
  barRows,
  formatCount,
  formatDuration,
  isEmptySummary,
  kpiTiles,
  segmentWidths,
  severityRows,
  shareOf,
} from "./format.js";

const NBSP = " ";

test("formatCount: розряди нерозривним пробілом, некоректні значення — тире", () => {
  assert.equal(formatCount(0), "0");
  assert.equal(formatCount(999), "999");
  assert.equal(formatCount(2000), `2${NBSP}000`);
  assert.equal(formatCount(1234567), `1${NBSP}234${NBSP}567`);
  assert.equal(formatCount(null), "—");
  assert.equal(formatCount(undefined), "—");
  assert.equal(formatCount(Number.NaN), "—");
});

test("formatDuration: розряди без нульових хвостів, межі одиниць, відсутність значення", () => {
  assert.equal(formatDuration(null), "—");
  assert.equal(formatDuration(-1), "—");
  assert.equal(formatDuration(0), "0 с");
  assert.equal(formatDuration(42.4), "42 с");
  assert.equal(formatDuration(59.6), "1 хв");
  assert.equal(formatDuration(60), "1 хв");
  assert.equal(formatDuration(125.4), "2 хв 5 с");
  assert.equal(formatDuration(3600), "1 год");
  assert.equal(formatDuration(7500), "2 год 5 хв");
  assert.equal(formatDuration(86400), "1 д");
  assert.equal(formatDuration(90000), "1 д 1 год");
});

test("shareOf: частка або null, якщо цілого немає", () => {
  assert.equal(shareOf(1, 4), 0.25);
  assert.equal(shareOf(0, 0), null);
});

test("barRows: природний порядок, частка від суми, довжина відносно найбільшого, пропущені ключі — нулі", () => {
  const rows = barRows({ legitimate: 2, phishing: 6 }, ["legitimate", "suspicious", "phishing"], (key) => key.toUpperCase());
  assert.deepEqual(
    rows.map((row) => [row.key, row.label, row.value, row.share, row.width]),
    [
      ["legitimate", "LEGITIMATE", 2, 0.25, 2 / 6],
      ["suspicious", "SUSPICIOUS", 0, 0, 0],
      ["phishing", "PHISHING", 6, 0.75, 1],
    ],
  );
});

test("barRows: усі нулі або відсутні дані — без ділення на нуль", () => {
  const rows = barRows(undefined, ["a", "b"], String);
  assert.deepEqual(
    rows.map((row) => [row.value, row.share, row.width]),
    [[0, null, 0], [0, null, 0]],
  );
});

test("segmentWidths: відсотки сумуються до 100, нульові частини відкидаються", () => {
  const parts = segmentWidths([
    { key: "auto", value: 1500 },
    { key: "manual", value: 500 },
    { key: "none", value: 0 },
  ]);
  assert.deepEqual(parts.map((part) => [part.key, part.percent]), [["auto", 75], ["manual", 25]]);
  assert.deepEqual(segmentWidths([{ key: "a", value: 0 }]), []);
});

function summary(overrides = {}) {
  return {
    flows: { total: 2000, auto_completed: 1500, flagged: 500, automation_rate: 0.75, manual_intervention_rate: 0.25 },
    checks: { total: 6, auto_completed: 2, flagged: 4, by_verdict: {}, automation_rate: 0.3333, manual_intervention_rate: 0.6667 },
    alerts: { total: 10, by_status: {}, by_severity: {} },
    review: {
      pending: 3,
      decided: 4,
      confirmed: 3,
      false_positive: 1,
      override_rate: 0.25,
      confirmation_rate: 0.75,
      mean_time_to_decision_seconds: 7500,
    },
    override_by_severity: [],
    batches: {},
    ...overrides,
  };
}

test("kpiTiles: п'ять плиток із форматованими значеннями й поясненнями", () => {
  const tiles = kpiTiles(summary());
  assert.deepEqual(
    tiles.map((tile) => [tile.id, tile.value]),
    [
      ["flows", "75,0%"],
      ["checks", "33,3%"],
      ["pending", "3"],
      ["override", "25,0%"],
      ["mttd", "2 год 5 хв"],
    ],
  );
  assert.equal(tiles[0].hint, `1${NBSP}500 із 2${NBSP}000 потоків завершено без людини`);
  assert.equal(tiles[3].hint, "1 хибних із 4 рішень");
});

test("kpiTiles: без даних показники — тире з поясненням, а не нулі й не «NaN%»", () => {
  const empty = summary({
    flows: { total: 0, auto_completed: 0, flagged: 0, automation_rate: null, manual_intervention_rate: null },
    checks: { total: 0, auto_completed: 0, flagged: 0, by_verdict: {}, automation_rate: null, manual_intervention_rate: null },
    review: {
      pending: 0,
      decided: 0,
      confirmed: 0,
      false_positive: 0,
      override_rate: null,
      confirmation_rate: null,
      mean_time_to_decision_seconds: null,
    },
  });
  const tiles = kpiTiles(empty);
  assert.deepEqual(tiles.map((tile) => tile.value), ["—", "—", "0", "—", "—"]);
  assert.equal(tiles[0].hint, "Потоків ще не оцінено");
  assert.equal(tiles[1].hint, "Перевірок ще не було");
  assert.equal(tiles[3].hint, "Рішень ще немає");
  assert.equal(tiles[4].hint, "Рішень ще немає");
});

test("severityRows: фіксований порядок від критичної; відсутні рівні — нулі й null", () => {
  const rows = severityRows([{ severity: "high", decided: 4, false_positive: 1, override_rate: 0.25 }], (key) => key);
  assert.deepEqual(
    rows.map((row) => [row.key, row.decided, row.falsePositive, row.overrideRate]),
    [
      ["critical", 0, 0, null],
      ["high", 4, 1, 0.25],
      ["medium", 0, 0, null],
      ["low", 0, 0, null],
    ],
  );
});

test("isEmptySummary: порожня система й система з будь-якими даними", () => {
  const empty = summary({
    flows: { total: 0 },
    checks: { total: 0 },
    alerts: { total: 0 },
  });
  assert.equal(isEmptySummary(empty), true);
  assert.equal(isEmptySummary(summary()), false);
  assert.equal(isEmptySummary(summary({ flows: { total: 0 }, checks: { total: 0 }, alerts: { total: 1 } })), false);
});
