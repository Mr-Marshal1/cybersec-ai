import assert from "node:assert/strict";
import { test } from "node:test";
import {
  ACTION_OPTIONS,
  actionLabel,
  actorLabel,
  auditFiltersToSearch,
  auditQuery,
  describeEntry,
  detailsJson,
  entityRef,
  parseAuditFilters,
} from "./format.js";

test("parseAuditFilters: типові значення, коректні, зіпсована адреса", () => {
  assert.deepEqual(parseAuditFilters(""), { action: "", entity_type: "", page: 1 });
  assert.deepEqual(parseAuditFilters("?action=threshold.update&entity_type=detection_threshold&page=3"), {
    action: "threshold.update",
    entity_type: "detection_threshold",
    page: 3,
  });
  assert.deepEqual(parseAuditFilters("?action=drop%20table&entity_type=%3Cx%3E&page=-2"), { action: "", entity_type: "", page: 1 });
  assert.equal(parseAuditFilters("?page=0").page, 1);
});

test("auditFiltersToSearch: лише відмінне від типового; parse(to(x)) = x", () => {
  assert.equal(auditFiltersToSearch({ action: "", entity_type: "", page: 1 }), "");
  const filters = { action: "alert.decision", entity_type: "alert", page: 2 };
  assert.equal(auditFiltersToSearch(filters), "?action=alert.decision&entity_type=alert&page=2");
  assert.deepEqual(parseAuditFilters(auditFiltersToSearch(filters)), filters);
});

test("auditQuery: порожні фільтри знімаються, зсув залежить від сторінки", () => {
  assert.deepEqual(auditQuery({ action: "", entity_type: "", page: 1 }), { action: undefined, entity_type: undefined, limit: 25, offset: 0 });
  assert.deepEqual(auditQuery({ action: "alert.resolve", entity_type: "alert", page: 3 }), {
    action: "alert.resolve",
    entity_type: "alert",
    limit: 25,
    offset: 50,
  });
});

test("підписи: кожна дія з backend має підпис; невідома лишається кодом", () => {
  const codes = ACTION_OPTIONS.map(([code]) => code).filter(Boolean);
  assert.equal(codes.length, 12);
  for (const code of codes) assert.notEqual(actionLabel(code), code, code);
  assert.equal(actionLabel("future.action"), "future.action");
  assert.equal(actionLabel(null), "—");
});

test("actorLabel і entityRef", () => {
  assert.equal(actorLabel({ actor_email: "a@b.com", actor_id: 1 }), "a@b.com");
  assert.equal(actorLabel({ actor_email: null, actor_id: 5 }), "користувач №5");
  assert.equal(actorLabel({ actor_email: null, actor_id: null }), "Система або невідомий користувач");
  assert.equal(entityRef({ entity_type: "alert", entity_id: 12 }), "Сповіщення №12");
  assert.equal(entityRef({ entity_type: "ml_model", entity_id: null }), "Модель");
});

test("describeEntry: пороги з причиною, рішення, закриття, перевірка, користувачі, невдалий вхід", () => {
  assert.equal(
    describeEntry({
      action: "threshold.update",
      details: { module: "traffic", previous: { low: 0.193, high: 0.386 }, new: { low: 0.2, high: 0.4 }, comment: "тест" },
    }),
    "Трафік: 19,3% / 38,6% → 20,0% / 40,0% · причина: «тест»",
  );
  assert.equal(
    describeEntry({ action: "threshold.update", details: { module: "phishing", previous: null, new: { low: 0.215, high: 0.64 } } }),
    "Фішинг: — → 21,5% / 64,0%",
  );
  assert.equal(
    describeEntry({
      action: "alert.decision",
      details: { decision: "false_positive", previous_status: "needs_review", score: 0.2424, has_comment: true },
    }),
    "Хибна тривога · було: Очікує рішення · оцінка 24,2% · з коментарем",
  );
  assert.equal(
    describeEntry({ action: "alert.resolve", details: { previous_status: "confirmed", comment: null } }),
    "Закрито · було: Підтверджено",
  );
  assert.equal(
    describeEntry({ action: "phishing.check", details: { verdict: "phishing", score: 0.997, alert_id: 1886 } }),
    "Фішинг · оцінка 99,7% · сповіщення №1886",
  );
  assert.equal(describeEntry({ action: "user.create", details: { email: "a@b.com", role: "analyst" } }), "a@b.com · роль: Аналітик безпеки");
  assert.equal(describeEntry({ action: "user.update", details: { is_active: false } }), "акаунт деактивовано");
  assert.equal(describeEntry({ action: "auth.login_failed", details: { email: "x@y.com" } }), "email: x@y.com");
});

test("describeEntry: порожні деталі й невідома дія не ламають показ", () => {
  assert.equal(describeEntry({ action: "auth.login", details: null }), "");
  assert.equal(describeEntry({ action: "future.action", details: { a: 1 } }), "");
  assert.equal(describeEntry({ action: "threshold.update", details: null }), "");
});

test("detailsJson: форматований JSON або null", () => {
  assert.equal(detailsJson({ details: null }), null);
  assert.equal(detailsJson({ details: {} }), null);
  assert.equal(detailsJson({ details: { a: 1 } }), '{\n  "a": 1\n}');
});
