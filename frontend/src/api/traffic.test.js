import assert from "node:assert/strict";
import { afterEach, test } from "node:test";
import { createBatch, getBatch, listBatches } from "./traffic.js";

const realFetch = globalThis.fetch;
afterEach(() => {
  globalThis.fetch = realFetch;
});

function capture(status, body) {
  const calls = [];
  globalThis.fetch = async (url, init) => {
    calls.push({ url, init });
    return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
  };
  return calls;
}

test("createBatch: POST multipart з файлом і ключем ідемпотентності, повертає й код відповіді", async () => {
  const calls = capture(202, { id: 5, status: "queued" });
  const file = new File(["a,b\n1,2\n"], "flows.csv", { type: "text/csv" });
  const result = await createBatch(file, "key-123");
  assert.deepEqual(result, { data: { id: 5, status: "queued" }, status: 202 });
  assert.equal(calls[0].url, "/api/v1/traffic/batches");
  assert.equal(calls[0].init.method, "POST");
  assert.equal(calls[0].init.headers["Idempotency-Key"], "key-123");
  const sent = calls[0].init.body.get("file");
  assert.equal(sent.name, "flows.csv");
  assert.equal(await sent.text(), "a,b\n1,2\n");
});

test("createBatch без ключа не додає заголовок; getBatch і listBatches — GET", async () => {
  const calls = capture(200, {});
  await createBatch(new File(["x"], "a.csv"));
  await getBatch(12);
  await listBatches(20);
  assert.equal("Idempotency-Key" in calls[0].init.headers, false);
  assert.equal(calls[1].url, "/api/v1/traffic/batches/12");
  assert.equal(calls[2].url, "/api/v1/traffic/batches?limit=20");
});
