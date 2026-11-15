import assert from "node:assert/strict";
import { test } from "node:test";
import { ROUTES, canAccess, loginUrl, navItemsFor, resolveRoute, safeNext } from "./routes.js";

const admin = { role: "admin" };
const analyst = { role: "analyst" };
const user = { role: "user" };

const ids = (items) => items.map((item) => item.id);

test("меню залежить від ролі", () => {
  assert.deepEqual(ids(navItemsFor(user)), ["home", "check"]);
  assert.deepEqual(ids(navItemsFor(analyst)), ["home", "check", "alerts", "metrics", "traffic", "thresholds"]);
  assert.deepEqual(ids(navItemsFor(admin)), [
    "home",
    "check",
    "alerts",
    "metrics",
    "traffic",
    "thresholds",
    "audit",
    "users",
  ]);
  assert.deepEqual(navItemsFor(null), []);
});

test("права доступу збігаються з backend (аналітик: сповіщення/метрики/трафік; адмін: ще аудит і користувачі)", () => {
  const byId = (id) => ROUTES.find((route) => route.id === id);
  assert.equal(canAccess(byId("check"), user), true);
  assert.equal(canAccess(byId("alerts"), user), false);
  assert.equal(canAccess(byId("alerts"), analyst), true);
  assert.equal(canAccess(byId("audit"), analyst), false);
  assert.equal(canAccess(byId("users"), analyst), false);
  assert.equal(canAccess(byId("users"), admin), true);
  assert.equal(canAccess(byId("home"), null), false);
});

test("resolveRoute знаходить маршрут і параметри; невідома адреса → null", () => {
  assert.equal(resolveRoute("/").route.id, "home");
  assert.equal(resolveRoute("/metrics/").route.id, "metrics");
  const alert = resolveRoute("/alerts/17");
  assert.equal(alert.route.id, "alert");
  assert.deepEqual(alert.params, { id: "17" });
  assert.equal(resolveRoute("/nope"), null);
});

test("кожен маршрут має унікальні id та шлях", () => {
  assert.equal(new Set(ROUTES.map((route) => route.id)).size, ROUTES.length);
  assert.equal(new Set(ROUTES.map((route) => route.path)).size, ROUTES.length);
});

test("safeNext пропускає лише внутрішні адреси", () => {
  assert.equal(safeNext("/alerts?module=phishing"), "/alerts?module=phishing");
  assert.equal(safeNext(null), "/");
  assert.equal(safeNext(""), "/");
  assert.equal(safeNext("alerts"), "/");
  assert.equal(safeNext("https://evil.example/"), "/");
  assert.equal(safeNext("//evil.example/"), "/");
  assert.equal(safeNext("/\\evil.example"), "/");
  assert.equal(safeNext("/login"), "/");
  assert.equal(safeNext("/login?next=/alerts"), "/");
});

test("loginUrl зберігає сторінку, на яку хотів потрапити користувач", () => {
  assert.equal(loginUrl("/", ""), "/login");
  assert.equal(loginUrl("/alerts", ""), "/login?next=%2Falerts");
  assert.equal(loginUrl("/alerts", "?module=phishing"), "/login?next=%2Falerts%3Fmodule%3Dphishing");
  assert.equal(safeNext(new URLSearchParams("next=%2Falerts%3Fmodule%3Dphishing").get("next")), "/alerts?module=phishing");
});
