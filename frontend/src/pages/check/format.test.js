import assert from "node:assert/strict";
import { test } from "node:test";
import {
  EMAIL_MAX,
  URL_MAX,
  buildCheckPayload,
  clamp01,
  formatDateTime,
  formatScore,
  formatWeight,
  historySubject,
  pageInfo,
  truncate,
  validateCheckInput,
  verdictInfo,
  zoneOf,
  zoneSegments,
} from "./format.js";

test("validateCheckInput (url): порожнє, пробіли, задовге, коректне", () => {
  assert.equal(validateCheckInput("url", ""), "Введіть посилання.");
  assert.equal(validateCheckInput("url", "   "), "Введіть посилання.");
  assert.equal(validateCheckInput("url", "http://a.com/a b"), "Посилання не може містити пробілів.");
  assert.match(validateCheckInput("url", `a.com/${"x".repeat(URL_MAX)}`), /задовге/);
  assert.equal(validateCheckInput("url", "  https://www.bbc.com/ "), null);
  assert.equal(validateCheckInput("url", "bbc.com"), null, "схема необов'язкова");
  assert.equal(validateCheckInput("url", "x".repeat(URL_MAX)), null, "рівно максимум дозволено");
});

test("validateCheckInput (email): порожнє, задовге, коректне; пробіли дозволені", () => {
  assert.equal(validateCheckInput("email", "\n \n"), "Вставте текст листа.");
  assert.equal(validateCheckInput("email", undefined), "Вставте текст листа.");
  assert.match(validateCheckInput("email", "x".repeat(EMAIL_MAX + 1)), /задовгий/);
  assert.equal(validateCheckInput("email", "Шановний клієнт, перейдіть за посиланням"), null);
});

test("buildCheckPayload надсилає рівно одне поле й прибирає крайні пробіли", () => {
  assert.deepEqual(buildCheckPayload("url", "  http://a.com  "), { url: "http://a.com" });
  assert.deepEqual(buildCheckPayload("email", "\nТекст листа\n"), { email_text: "Текст листа" });
});

test("verdictInfo: відомі вердикти та запасний варіант", () => {
  assert.equal(verdictInfo("legitimate").tone, "ok");
  assert.equal(verdictInfo("suspicious").tone, "warn");
  assert.equal(verdictInfo("phishing").tone, "bad");
  assert.equal(verdictInfo(null).tone, "muted");
  assert.equal(verdictInfo("щось нове").short, "Невідомо");
});

test("formatScore та formatWeight", () => {
  assert.equal(formatScore(0.2424), "24,2%");
  assert.equal(formatScore(0.9972), "99,7%");
  assert.equal(formatScore(0), "0,0%");
  assert.equal(formatScore(1), "100,0%");
  assert.equal(formatScore(null), "—");
  assert.equal(formatScore(undefined), "—");
  assert.equal(formatWeight(0.6), "60%");
  assert.equal(formatWeight(0.15), "15%");
});

test("formatDateTime: формат ДД.ММ.РРРР, ГГ:ХХ у вказаному часовому поясі", () => {
  assert.equal(formatDateTime("2026-11-14T21:02:58.838497Z", "UTC"), "14.11.2026, 21:02");
  assert.equal(formatDateTime("2026-11-14T21:02:58Z", "Europe/Kiev"), "14.11.2026, 23:02");
  assert.equal(formatDateTime("не дата"), "—");
});

test("truncate та historySubject", () => {
  assert.equal(truncate("abc", 5), "abc");
  assert.equal(truncate("abcdefghij", 5), "abcd…");
  assert.equal(truncate(null, 5), "");
  assert.equal(historySubject({ input_type: "url", url: "http://a.com" }), "http://a.com");
  assert.equal(historySubject({ input_type: "url", url: `http://${"a".repeat(100)}.com` }).length, 70);
  assert.equal(historySubject({ input_type: "email_text", email_excerpt: "Шановний\n  клієнт" }), "Лист: Шановний клієнт");
  assert.equal(historySubject({ input_type: "email_text", email_excerpt: null }), "Лист: ");
});

test("zoneSegments будує три зони, що покривають шкалу без пропусків", () => {
  const segments = zoneSegments({ low: 0.215, high: 0.64 });
  assert.deepEqual(
    segments.map((s) => [s.zone, s.from, s.to]),
    [
      ["auto", 0, 0.215],
      ["review", 0.215, 0.64],
      ["critical", 0.64, 1],
    ],
  );
  assert.equal(zoneSegments(null), null);
  // Некоректні пороги не ламають шкалу: верхній не нижчий за нижній
  const odd = zoneSegments({ low: 0.9, high: 0.5 });
  assert.ok(odd.every((s) => s.to >= s.from));
});

test("zoneOf збігається з правилом Decision Engine (межі: нижній поріг → review, верхній → critical)", () => {
  const t = { low: 0.215, high: 0.64 };
  assert.equal(zoneOf(0.1001, t), "auto");
  assert.equal(zoneOf(0.215, t), "review");
  assert.equal(zoneOf(0.2424, t), "review");
  assert.equal(zoneOf(0.64, t), "critical");
  assert.equal(zoneOf(0.9972, t), "critical");
  assert.equal(zoneOf(0.5, null), null);
  assert.equal(zoneOf(null, t), null);
});

test("clamp01", () => {
  assert.equal(clamp01(-1), 0);
  assert.equal(clamp01(2), 1);
  assert.equal(clamp01(0.3), 0.3);
  assert.equal(clamp01(NaN), 0);
});

test("pageInfo: перша, середня й остання сторінки, порожній список", () => {
  assert.deepEqual(pageInfo(23, 0, 10), { from: 1, to: 10, hasPrev: false, hasNext: true, prevOffset: 0, nextOffset: 10 });
  assert.deepEqual(pageInfo(23, 10, 10), { from: 11, to: 20, hasPrev: true, hasNext: true, prevOffset: 0, nextOffset: 20 });
  assert.deepEqual(pageInfo(23, 20, 10), { from: 21, to: 23, hasPrev: true, hasNext: false, prevOffset: 10, nextOffset: 30 });
  assert.deepEqual(pageInfo(10, 0, 10), { from: 1, to: 10, hasPrev: false, hasNext: false, prevOffset: 0, nextOffset: 10 });
  assert.deepEqual(pageInfo(0, 0, 10), { from: 0, to: 0, hasPrev: false, hasNext: false, prevOffset: 0, nextOffset: 10 });
});
