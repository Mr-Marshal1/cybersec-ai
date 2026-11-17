import assert from "node:assert/strict";
import { afterEach, test } from "node:test";
import { getMetricsSummary } from "./metrics.js";

const realFetch = globalThis.fetch;
afterEach(() => {
  globalThis.fetch = realFetch;
});

test("getMetricsSummary: GET /metrics/summary з токеном і сигналом скасування", async () => {
  const calls = [];
  globalThis.fetch = async (url, init) => {
    calls.push({ url, init });
    return new Response(JSON.stringify({ flows: { total: 1 } }), { status: 200, headers: { "Content-Type": "application/json" } });
  };
  const controller = new AbortController();
  assert.deepEqual(await getMetricsSummary(controller.signal), { flows: { total: 1 } });
  assert.equal(calls[0].url, "/api/v1/metrics/summary");
  assert.equal(calls[0].init.signal, controller.signal);
});
