// Завантаження файлу з мережевими потоками та стан завдань обробки (аналітик і адміністратор)
import { apiRequest, apiRequestFull } from "./client.js";

/**
 * Завантажує CSV. Idempotency-Key захищає від дубля при повторному надсиланні того самого файлу:
 * сервер поверне наявне завдання зі статусом 200 замість нового (202).
 * Повертає { data: BatchOut, status }.
 */
export function createBatch(file, idempotencyKey) {
  const form = new FormData();
  form.append("file", file, file.name);
  return apiRequestFull("/traffic/batches", {
    method: "POST",
    multipart: form,
    headers: idempotencyKey ? { "Idempotency-Key": idempotencyKey } : undefined,
  });
}

export function getBatch(id, signal) {
  return apiRequest(`/traffic/batches/${id}`, { signal });
}

export function listBatches(limit, signal) {
  return apiRequest("/traffic/batches", { query: { limit }, signal });
}
