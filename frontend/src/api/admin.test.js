import assert from "node:assert/strict";
import { afterEach, test } from "node:test";
import { listAuditLog } from "./audit.js";
import { previewThresholds, updateThresholds } from "./settings.js";
import { createUser, listUsers, updateUser } from "./users.js";

const realFetch = globalThis.fetch;
afterEach(() => {
  globalThis.fetch = realFetch;
});

function capture(body = {}) {
  const calls = [];
  globalThis.fetch = async (url, init) => {
    calls.push({ url, init });
    return new Response(JSON.stringify(body), { status: 200, headers: { "Content-Type": "application/json" } });
  };
  return calls;
}

test("previewThresholds: без порогів — поточний стан, із порогами — у query", async () => {
  const calls = capture({});
  await previewThresholds("traffic", {});
  await previewThresholds("phishing", { low: 0.25, high: 0.7 });
  assert.equal(calls[0].url, "/api/v1/settings/thresholds/traffic/preview");
  assert.equal(calls[1].url, "/api/v1/settings/thresholds/phishing/preview?low=0.25&high=0.7");
});

test("updateThresholds: PUT з тілом", async () => {
  const calls = capture({});
  await updateThresholds("traffic", { low: 0.2, high: 0.4, comment: "причина" });
  assert.equal(calls[0].url, "/api/v1/settings/thresholds/traffic");
  assert.equal(calls[0].init.method, "PUT");
  assert.equal(calls[0].init.body, JSON.stringify({ low: 0.2, high: 0.4, comment: "причина" }));
});

test("listAuditLog: порожні фільтри пропускаються", async () => {
  const calls = capture({ total: 0, items: [] });
  await listAuditLog({ action: "", entity_type: "alert", limit: 25, offset: 50 });
  assert.equal(calls[0].url, "/api/v1/audit-log?entity_type=alert&limit=25&offset=50");
});

test("користувачі: список, створення, часткова зміна", async () => {
  const calls = capture({});
  await listUsers();
  await createUser({ email: "a@b.com", full_name: "A", password: "12345678", role: "user" });
  await updateUser(7, { is_active: false });
  assert.equal(calls[0].url, "/api/v1/users");
  assert.equal(calls[1].init.method, "POST");
  assert.equal(calls[2].url, "/api/v1/users/7");
  assert.equal(calls[2].init.method, "PATCH");
  assert.equal(calls[2].init.body, JSON.stringify({ is_active: false }));
});
