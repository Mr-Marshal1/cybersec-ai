import assert from "node:assert/strict";
import { afterEach, beforeEach, test } from "node:test";
import { clearToken, saveToken } from "../auth/storage.js";
import { ApiError, apiRequest, apiRequestFull, buildUrl, setUnauthorizedHandler } from "./client.js";

const realFetch = globalThis.fetch;
let calls;

function mockFetch(handler) {
  calls = [];
  globalThis.fetch = async (url, init) => {
    calls.push({ url, init });
    return handler(url, init);
  };
}

function json(status, body) {
  return new Response(body === undefined ? null : JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

beforeEach(() => {
  clearToken();
  setUnauthorizedHandler(null);
});

afterEach(() => {
  globalThis.fetch = realFetch;
});

test("buildUrl: пропускає порожні значення, підтримує масиви й кодує символи", () => {
  assert.equal(buildUrl("/alerts"), "/api/v1/alerts");
  assert.equal(
    buildUrl("/alerts", { module: "phishing", status: "", limit: 0, offset: undefined, q: null }),
    "/api/v1/alerts?module=phishing&limit=0",
  );
  assert.equal(buildUrl("/x", { tag: ["a", "b"] }), "/api/v1/x?tag=a&tag=b");
  assert.equal(buildUrl("/x", { q: "a b&c" }), "/api/v1/x?q=a+b%26c");
});

test("додає Bearer-токен, якщо він є, і не додає, якщо його немає", async () => {
  mockFetch(() => json(200, { ok: true }));
  await apiRequest("/auth/me");
  assert.equal(calls[0].init.headers.Authorization, undefined);

  saveToken("abc");
  await apiRequest("/auth/me");
  assert.equal(calls[1].init.headers.Authorization, "Bearer abc");

  await apiRequest("/health", { auth: false });
  assert.equal(calls[2].init.headers.Authorization, undefined);
});

test("надсилає JSON-тіло для body і форму для form", async () => {
  mockFetch(() => json(201, { id: 1 }));
  await apiRequest("/phishing/checks", { method: "POST", body: { url: "https://a.com" } });
  assert.equal(calls[0].init.method, "POST");
  assert.equal(calls[0].init.headers["Content-Type"], "application/json");
  assert.equal(calls[0].init.body, JSON.stringify({ url: "https://a.com" }));

  await apiRequest("/auth/login", { method: "POST", form: { username: "a@b.c", password: "p w" }, auth: false });
  assert.equal(calls[1].init.headers["Content-Type"], "application/x-www-form-urlencoded");
  assert.equal(calls[1].init.body, "username=a%40b.c&password=p+w");
});

test("порожня успішна відповідь дає null", async () => {
  mockFetch(() => new Response(null, { status: 204 }));
  assert.equal(await apiRequest("/x", { method: "DELETE" }), null);
});

test("помилка у форматі backend перетворюється на ApiError", async () => {
  const body = { code: "conflict", message: "Рішення вже ухвалено", details: { id: 5 } };
  mockFetch(() => json(409, body));
  await assert.rejects(apiRequest("/alerts/5/decision", { method: "POST", body: {} }), (error) => {
    assert.ok(error instanceof ApiError);
    assert.equal(error.status, 409);
    assert.equal(error.code, "conflict");
    assert.equal(error.message, "Рішення вже ухвалено");
    assert.deepEqual(error.details, { id: 5 });
    return true;
  });
});

test("відповідь не у форматі backend: зрозуміле повідомлення за статусом", async () => {
  mockFetch(() => new Response("<html>Bad gateway</html>", { status: 502 }));
  await assert.rejects(apiRequest("/x"), (error) => {
    assert.equal(error.status, 502);
    assert.equal(error.code, "http_502");
    assert.match(error.message, /тимчасово недоступний/);
    return true;
  });

  mockFetch(() => new Response("oops", { status: 500 }));
  await assert.rejects(apiRequest("/x"), (error) => {
    assert.equal(error.code, "http_500");
    assert.match(error.message, /HTTP 500/);
    return true;
  });
});

test("збій мережі дає ApiError зі статусом 0", async () => {
  mockFetch(() => {
    throw new TypeError("Failed to fetch");
  });
  await assert.rejects(apiRequest("/x"), (error) => {
    assert.ok(error instanceof ApiError);
    assert.equal(error.status, 0);
    assert.equal(error.code, "network_error");
    return true;
  });
});

test("скасований запит (AbortError) не маскується під помилку мережі", async () => {
  mockFetch(() => {
    throw new DOMException("aborted", "AbortError");
  });
  await assert.rejects(apiRequest("/x"), (error) => error.name === "AbortError");
});

test("401 викликає обробник завершення сесії лише для захищених запитів", async () => {
  const seen = [];
  setUnauthorizedHandler((error) => seen.push(error.code));
  mockFetch(() => json(401, { code: "unauthorized", message: "Токен прострочений", details: null }));

  await assert.rejects(apiRequest("/alerts"));
  assert.deepEqual(seen, ["unauthorized"]);

  // Невдалий вхід (auth: false) не має скидати сесію
  await assert.rejects(apiRequest("/auth/login", { method: "POST", form: { username: "a", password: "b" }, auth: false }));
  assert.equal(seen.length, 1);
});

test("403 не завершує сесію", async () => {
  let called = false;
  setUnauthorizedHandler(() => {
    called = true;
  });
  mockFetch(() => json(403, { code: "forbidden", message: "Недостатньо прав", details: null }));
  await assert.rejects(apiRequest("/audit-log"), (error) => error.status === 403);
  assert.equal(called, false);
});

test("multipart: FormData надсилається як є, без ручного Content-Type (межу частин виставляє браузер); додаткові заголовки передаються", async () => {
  mockFetch(() => json(202, { id: 7 }));
  const form = new FormData();
  form.append("file", new Blob(["a,b\n1,2\n"], { type: "text/csv" }), "flows.csv");
  const data = await apiRequest("/traffic/batches", { method: "POST", multipart: form, headers: { "Idempotency-Key": "key-1" } });
  assert.deepEqual(data, { id: 7 });
  const { init } = calls[0];
  assert.equal(init.body, form);
  assert.equal(init.headers["Idempotency-Key"], "key-1");
  assert.equal("Content-Type" in init.headers, false);
  assert.equal(init.headers.Accept, "application/json");
});

test("apiRequestFull повертає разом із даними код успішної відповіді (202 нове завдання, 200 наявне)", async () => {
  mockFetch(() => json(202, { id: 1 }));
  assert.deepEqual(await apiRequestFull("/x", { method: "POST" }), { data: { id: 1 }, status: 202 });
  mockFetch(() => json(200, { id: 1 }));
  assert.equal((await apiRequestFull("/x", { method: "POST" })).status, 200);
});
