import assert from "node:assert/strict";
import { test } from "node:test";
import { isActivePath, matchPath, normalizePath } from "./match.js";

test("normalizePath прибирає кінцеві слеші", () => {
  assert.equal(normalizePath("/alerts/"), "/alerts");
  assert.equal(normalizePath("/"), "/");
  assert.equal(normalizePath(""), "/");
  assert.equal(normalizePath("///"), "/");
});

test("matchPath: точні шляхи", () => {
  assert.deepEqual(matchPath("/", "/"), {});
  assert.deepEqual(matchPath("/alerts", "/alerts/"), {});
  assert.equal(matchPath("/alerts", "/metrics"), null);
  assert.equal(matchPath("/", "/alerts"), null);
  assert.equal(matchPath("/alerts", "/alerts/42"), null);
});

test("matchPath: параметри та їх декодування", () => {
  assert.deepEqual(matchPath("/alerts/:id", "/alerts/42"), { id: "42" });
  assert.deepEqual(matchPath("/u/:name", "/u/%D0%86%D0%B2%D0%B0%D0%BD"), { name: "Іван" });
  assert.equal(matchPath("/alerts/:id", "/alerts/"), null);
  assert.equal(matchPath("/alerts/:id", "/alerts"), null);
  assert.equal(matchPath("/u/:name", "/u/%E0%A4%A"), null); // некоректне кодування
});

test("isActivePath: головна лише точно, інші також для вкладених сторінок", () => {
  assert.equal(isActivePath("/", "/"), true);
  assert.equal(isActivePath("/", "/alerts"), false);
  assert.equal(isActivePath("/alerts", "/alerts"), true);
  assert.equal(isActivePath("/alerts", "/alerts/42"), true);
  assert.equal(isActivePath("/alerts", "/alerts-old"), false);
  assert.equal(isActivePath("/alerts", "/metrics"), false);
});
