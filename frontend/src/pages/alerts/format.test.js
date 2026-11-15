import assert from "node:assert/strict";
import { test } from "node:test";
import {
  COMMENT_MAX,
  PAGE_SIZE,
  alertsQuery,
  decisionBody,
  decisionLabel,
  featureRows,
  filtersToSearch,
  formatFeatureValue,
  moduleLabel,
  parseAlertFilters,
  phishingView,
  recallListSearch,
  rememberListSearch,
  resolveBody,
  severityInfo,
  statusInfo,
  thresholdsFor,
  validateDecision,
  validateResolveComment,
  workflowSteps,
} from "./format.js";

const DEFAULTS = { status: "needs_review", module: "", severity: "", page: 1 };

test("parseAlertFilters: типові значення, коректні значення, зіпсована адреса", () => {
  assert.deepEqual(parseAlertFilters(""), DEFAULTS);
  assert.deepEqual(parseAlertFilters("?status=all&module=phishing&severity=critical&page=3"), {
    status: "all",
    module: "phishing",
    severity: "critical",
    page: 3,
  });
  // невідомі значення та сторінки замінюються типовими
  assert.deepEqual(parseAlertFilters("?status=hack&module=<x>&severity=boom&page=-2"), DEFAULTS);
  assert.deepEqual(parseAlertFilters("?page=abc"), DEFAULTS);
  assert.deepEqual(parseAlertFilters("?page=0"), DEFAULTS);
  assert.deepEqual(parseAlertFilters("?page=2abc"), DEFAULTS);
  assert.equal(parseAlertFilters("?page=7").page, 7);
});

test("filtersToSearch: у адресу потрапляє лише відмінне від типового; parse(to(x)) = x", () => {
  assert.equal(filtersToSearch(DEFAULTS), "");
  assert.equal(filtersToSearch({ ...DEFAULTS, status: "all" }), "?status=all");
  assert.equal(filtersToSearch({ ...DEFAULTS, module: "phishing", page: 2 }), "?module=phishing&page=2");
  const samples = [
    DEFAULTS,
    { status: "all", module: "traffic", severity: "high", page: 4 },
    { status: "resolved", module: "", severity: "low", page: 1 },
    { status: "false_positive", module: "phishing", severity: "critical", page: 2 },
  ];
  for (const filters of samples) assert.deepEqual(parseAlertFilters(filtersToSearch(filters)), filters);
});

test("alertsQuery: «Усі» знімає фільтр за статусом, зсув залежить від сторінки", () => {
  assert.deepEqual(alertsQuery(DEFAULTS), {
    status: "needs_review",
    module: undefined,
    severity: undefined,
    limit: PAGE_SIZE,
    offset: 0,
  });
  assert.deepEqual(alertsQuery({ status: "all", module: "phishing", severity: "critical", page: 3 }), {
    status: undefined,
    module: "phishing",
    severity: "critical",
    limit: PAGE_SIZE,
    offset: 2 * PAGE_SIZE,
  });
});

test("validateDecision: коментар обов'язковий лише для критичних", () => {
  const critical = { requires_approval: true };
  const normal = { requires_approval: false };
  assert.match(validateDecision(critical, ""), /потрібен коментар/);
  assert.match(validateDecision(critical, "   \n"), /потрібен коментар/);
  assert.match(validateDecision(critical, undefined), /потрібен коментар/);
  assert.equal(validateDecision(critical, "Підтверджено в SIEM"), null);
  assert.equal(validateDecision(normal, ""), null);
  assert.equal(validateDecision(normal, "x".repeat(COMMENT_MAX)), null);
  assert.match(validateDecision(normal, "x".repeat(COMMENT_MAX + 1)), /задовгий/);
});

test("decisionBody / resolveBody: порожній коментар не надсилається, крайні пробіли прибираються", () => {
  assert.deepEqual(decisionBody("confirmed", "  Так  "), { decision: "confirmed", comment: "Так" });
  assert.deepEqual(decisionBody("false_positive", "  "), { decision: "false_positive" });
  assert.deepEqual(decisionBody("confirmed", undefined), { decision: "confirmed" });
  assert.deepEqual(resolveBody(" Заблоковано "), { comment: "Заблоковано" });
  assert.deepEqual(resolveBody(""), {});
  assert.equal(validateResolveComment("x".repeat(COMMENT_MAX + 1)) !== null, true);
  assert.equal(validateResolveComment(""), null);
});

test("workflowSteps відповідає станам автомата", () => {
  const states = (status) => workflowSteps(status)?.map((step) => step.state);
  assert.deepEqual(states("needs_review"), ["current", "todo", "todo"]);
  assert.deepEqual(states("confirmed"), ["done", "current", "todo"]);
  assert.deepEqual(states("false_positive"), ["done", "current", "todo"]);
  assert.deepEqual(states("resolved"), ["done", "done", "done"]);
  assert.equal(workflowSteps("auto_logged"), null);
  assert.equal(workflowSteps("new"), null);
  assert.equal(workflowSteps(undefined), null);
});

test("підписи та запасні варіанти", () => {
  assert.equal(statusInfo("needs_review").label, "Очікує рішення");
  assert.equal(statusInfo("confirmed").tone, "bad");
  assert.equal(statusInfo("false_positive").tone, "ok");
  assert.deepEqual(statusInfo("щось нове"), { label: "щось нове", tone: "muted" });
  assert.equal(severityInfo("critical").tone, "bad");
  assert.equal(severityInfo("high").label, "Висока");
  assert.equal(moduleLabel("traffic"), "Трафік");
  assert.equal(moduleLabel("phishing"), "Фішинг");
  assert.equal(moduleLabel("x"), "x");
  assert.equal(decisionLabel("confirmed"), "Атаку підтверджено");
  assert.equal(decisionLabel("false_positive"), "Хибна тривога");
});

test("formatFeatureValue і featureRows: числа, рядки, null, сортування за назвою", () => {
  assert.equal(formatFeatureValue(496), "496");
  assert.equal(formatFeatureValue(0.123456), "0,1235");
  assert.equal(formatFeatureValue(2.5), "2,5");
  assert.equal(formatFeatureValue(null), "—");
  assert.equal(formatFeatureValue(true), "так");
  assert.equal(formatFeatureValue("tcp"), "tcp");
  assert.deepEqual(featureRows({ sttl: 254, dur: 0.5, proto: "tcp" }), [
    ["dur", "0,5"],
    ["proto", "tcp"],
    ["sttl", "254"],
  ]);
  assert.deepEqual(featureRows(null), []);
});

test("phishingView: URL, лист і сповіщення без деталей", () => {
  const url = phishingView({ url: "http://a@b.c", email_excerpt: null, check_details: { urls: [{ url: "http://a@b.c" }] } });
  assert.equal(url.input_type, "url");
  assert.equal(url.urls.length, 1);
  const mail = phishingView({
    url: null,
    email_excerpt: "Шановний клієнт",
    check_details: { urls: [], text_signals: [{ name: "urgency" }], text_score: 0.15 },
  });
  assert.equal(mail.input_type, "email_text");
  assert.equal(mail.text_score, 0.15);
  assert.equal(mail.text_signals.length, 1);
  const bare = phishingView({ url: "http://x.y", email_excerpt: null, check_details: null });
  assert.deepEqual([bare.urls, bare.text_signals, bare.text_score], [[], [], null]);
});

test("thresholdsFor: для фішингу пороги з перевірки, для трафіку поточні", () => {
  const t = { low: 0.2, high: 0.4 };
  assert.deepEqual(thresholdsFor({ module: "phishing", check_details: { thresholds: { low: 0.215, high: 0.64 } } }, t), {
    low: 0.215,
    high: 0.64,
  });
  assert.equal(thresholdsFor({ module: "phishing", check_details: null }, t), null);
  assert.deepEqual(thresholdsFor({ module: "traffic" }, t), t);
  assert.equal(thresholdsFor({ module: "traffic" }, undefined), null);
});

test("пам'ять про фільтри черги", () => {
  rememberListSearch("?module=phishing&page=2");
  assert.equal(recallListSearch(), "?module=phishing&page=2");
  rememberListSearch("");
  assert.equal(recallListSearch(), "");
});
