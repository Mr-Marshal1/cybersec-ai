import assert from "node:assert/strict";
import { afterEach, test } from "node:test";
import { createCheck, listChecks } from "./phishing.js";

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

test("createCheck: POST /phishing/checks з одним полем", async () => {
  const calls = capture({ id: 1 });
  assert.deepEqual(await createCheck({ url: "http://a.com" }), { id: 1 });
  assert.equal(calls[0].url, "/api/v1/phishing/checks");
  assert.equal(calls[0].init.method, "POST");
  assert.equal(calls[0].init.body, JSON.stringify({ url: "http://a.com" }));
});

test("listChecks: фільтр вердикту й пагінація потрапляють у query; порожній фільтр пропускається", async () => {
  const calls = capture({ total: 0, items: [] });
  await listChecks({ verdict: "phishing", limit: 10, offset: 20 });
  assert.equal(calls[0].url, "/api/v1/phishing/checks?verdict=phishing&limit=10&offset=20");
  await listChecks({ verdict: "" });
  assert.equal(calls[1].url, "/api/v1/phishing/checks?limit=10&offset=0");
});
